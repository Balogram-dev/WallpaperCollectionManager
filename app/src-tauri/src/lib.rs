//! Wallpaper Collection Manager — Tauri 2 shell.
//!
//! Owns the Python processing worker: spawn on demand, newline-delimited JSON
//! request/response over stdio with id matching, and clean shutdown. All library
//! intelligence lives in the worker; this shell stays a thin, dumb bridge.
use std::collections::HashMap;
use std::fs::OpenOptions;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{channel, Sender};
use std::sync::{Arc, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use serde_json::Value;

struct Worker {
    child: Child,
    stdin: ChildStdin,
}

#[derive(Default)]
struct State {
    worker: Option<Worker>,
    pending: HashMap<i64, Sender<Value>>,
    next_id: i64,
    last_error: Option<String>,
}

type Shared = Arc<Mutex<State>>;

struct ProjectRoot(PathBuf);

fn find_root() -> Option<PathBuf> {
    // dev exe:  <root>/app/src-tauri/target/debug/…   built exe: also inside target/
    // walk up until we see the project markers
    let mut dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    for _ in 0..8 {
        if dir.join("worker").join("server.py").exists()
            && dir.join("Wallpapers").exists()
        {
            return Some(dir);
        }
        dir = dir.parent()?.to_path_buf();
    }
    None
}

fn app_log(root: &Path, line: &str) {
    let _ = std::fs::create_dir_all(root.join("data"));
    if let Ok(mut f) = OpenOptions::new()
        .create(true)
        .append(true)
        .open(root.join("data").join("app.log"))
    {
        let secs = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        let _ = writeln!(f, "[{secs}s] {line}");
    }
}

fn ensure_spawned(state: &Shared, root: &Path) -> Result<(), String> {
    {
        let st = state.lock().unwrap();
        if st.worker.is_some() {
            return Ok(());
        }
    }
    let py = root.join(".venv").join("Scripts").join("python.exe");
    let py = if py.exists() { py } else { PathBuf::from("python") };
    let script = root.join("worker").join("server.py");
    let mut child = Command::new(&py)
        .arg(&script)
        .current_dir(root)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| {
            format!(
                "failed to start python worker ({} {}): {e}",
                py.display(),
                script.display()
            )
        })?;
    let stdout = child.stdout.take().ok_or("worker stdout unavailable")?;
    let stderr = child.stderr.take().ok_or("worker stderr unavailable")?;
    let stdin = child.stdin.take().ok_or("worker stdin unavailable")?;

    let root_err = root.to_path_buf();
    std::thread::spawn(move || {
        for line in BufReader::new(stderr).lines().map_while(Result::ok) {
            app_log(&root_err, &format!("worker: {line}"));
        }
    });

    let state2 = state.clone();
    let root_rd = root.to_path_buf();
    std::thread::spawn(move || {
        let dead = serde_json::json!({"__dead": true});
        for line in BufReader::new(stdout).lines().map_while(Result::ok) {
            match serde_json::from_str::<Value>(&line) {
                Ok(val) if val.get("id").and_then(Value::as_i64).is_some() => {
                    let id = val["id"].as_i64().unwrap();
                    let mut st = state2.lock().unwrap();
                    if let Some(tx) = st.pending.remove(&id) {
                        let _ = tx.send(val);
                    }
                }
                Ok(_) => app_log(&root_rd, &format!("worker (no id): {line}")),
                Err(e) => app_log(&root_rd, &format!("worker (bad json): {e} — {line}")),
            }
        }
        // EOF: the worker died — fail every in-flight request
        let mut st = state2.lock().unwrap();
        for (_, tx) in st.pending.drain() {
            let _ = tx.send(dead.clone());
        }
        st.worker = None;
        st.last_error = Some("worker process exited unexpectedly".into());
        app_log(&root_rd, "worker exited (stdout EOF)");
    });

    let mut st = state.lock().unwrap();
    st.worker = Some(Worker { child, stdin });
    st.last_error = None;
    app_log(root, "worker spawned");
    Ok(())
}

fn request(
    state: &Shared,
    root: &Path,
    method: &str,
    params: Value,
    timeout: Duration,
) -> Result<Value, String> {
    ensure_spawned(state, root)?;
    let (tx, rx) = channel();
    let id = {
        let mut st = state.lock().unwrap();
        st.next_id += 1;
        let id = st.next_id;
        st.pending.insert(id, tx);
        let req = serde_json::json!({"id": id, "method": method, "params": params});
        let worker = st.worker.as_mut().ok_or("worker not running")?;
        if let Err(e) = writeln!(worker.stdin, "{req}") {
            st.pending.remove(&id);
            st.worker = None;
            st.last_error = Some(format!("worker stdin write failed: {e}"));
            return Err("worker is not responding (it may have exited); try restarting it".into());
        }
        worker.stdin.flush().map_err(|e| e.to_string())?;
        id
    };
    match rx.recv_timeout(timeout) {
        Ok(v) => {
            if v.get("__dead").is_some() {
                Err("worker process exited while handling the request".into())
            } else if v.get("ok").and_then(Value::as_bool) == Some(true) {
                Ok(v.get("result").cloned().unwrap_or(Value::Null))
            } else {
                let msg = v["error"]["message"]
                    .as_str()
                    .unwrap_or("worker error")
                    .to_string();
                Err(msg)
            }
        }
        Err(_) => {
            state.lock().unwrap().pending.remove(&id);
            Err(format!(
                "worker request '{method}' timed out after {}s",
                timeout.as_secs()
            ))
        }
    }
}

#[tauri::command]
fn project_root(root: tauri::State<ProjectRoot>) -> String {
    root.0.display().to_string()
}

#[tauri::command]
fn worker_request(
    state: tauri::State<Shared>,
    root: tauri::State<ProjectRoot>,
    method: String,
    params: Value,
) -> Result<Value, String> {
    request(&state, &root.0, &method, params, Duration::from_secs(180))
}

#[tauri::command]
fn worker_start(state: tauri::State<Shared>, root: tauri::State<ProjectRoot>) -> Result<String, String> {
    ensure_spawned(&state, &root.0)?;
    let v = request(&state, &root.0, "version", Value::Null, Duration::from_secs(30))?;
    Ok(v["version"].as_str().unwrap_or("unknown").to_string())
}

#[tauri::command]
fn worker_status(state: tauri::State<Shared>) -> Value {
    let st = state.lock().unwrap();
    serde_json::json!({
        "running": st.worker.is_some(),
        "last_error": st.last_error,
        "pending": st.pending.len(),
    })
}

#[tauri::command]
fn worker_stop(state: tauri::State<Shared>, root: tauri::State<ProjectRoot>) -> Result<String, String> {
    let _ = request(&state, &root.0, "shutdown", Value::Null, Duration::from_secs(5));
    let mut st = state.lock().unwrap();
    if let Some(mut w) = st.worker.take() {
        let _ = w.child.kill();
        let _ = w.child.wait();
    }
    app_log(&root.0, "worker stopped by user");
    Ok("stopped".into())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let root = find_root().unwrap_or_else(|| {
        std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
    });
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .manage(Arc::new(Mutex::new(State::default())))
        .manage(ProjectRoot(root))
        .invoke_handler(tauri::generate_handler![
            project_root,
            worker_request,
            worker_start,
            worker_status,
            worker_stop
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
