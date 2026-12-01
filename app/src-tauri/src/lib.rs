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
    /// a deliberate worker restart (library switch): do not report it as a crash
    restarting: bool,
}

type Shared = Arc<Mutex<State>>;

/// The library root can change at runtime (Setup page), so it lives behind a lock.
struct RootState(Mutex<PathBuf>);

fn config_dir() -> PathBuf {
    std::env::var("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(|_| std::env::current_dir().unwrap_or_else(|_| PathBuf::from(".")))
        .join("WallpaperCollectionManager")
}

fn config_file() -> PathBuf {
    config_dir().join("config.json")
}

fn saved_root() -> Option<PathBuf> {
    let text = std::fs::read_to_string(config_file()).ok()?;
    let value: Value = serde_json::from_str(&text).ok()?;
    let path = PathBuf::from(value.get("libraryRoot")?.as_str()?);
    if path.is_dir() { Some(path) } else { None }
}

fn save_root(path: &Path) -> Result<(), String> {
    let dir = config_dir();
    std::fs::create_dir_all(&dir).map_err(|e| format!("cannot create {}: {e}", dir.display()))?;
    let body = serde_json::json!({"libraryRoot": path.display().to_string()}).to_string();
    std::fs::write(config_file(), body).map_err(|e| format!("cannot write config: {e}"))
}

/// No library chosen yet: a scratch root for app state only. Nothing is downloaded
/// into it - the Setup page asks the user where the library should live.
fn placeholder_root() -> PathBuf {
    let p = config_dir().join("app");
    let _ = std::fs::create_dir_all(p.join("data"));
    p
}

fn resolve_root() -> PathBuf {
    if let Ok(env) = std::env::var("WCM_LIBRARY_ROOT") {
        if !env.trim().is_empty() {
            return PathBuf::from(env);
        }
    }
    if let Some(saved) = saved_root() {
        return saved;
    }
    if let Some(dev) = find_root() {
        return dev; // a checkout of this project: use its library
    }
    placeholder_root()
}

fn find_root() -> Option<PathBuf> {
    // dev exe:  <root>/app/src-tauri/target/debug/…   built exe: also inside target/
    // walk up until we see the project markers
    let mut dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    for _ in 0..8 {
        if is_project_root(&dir) {
            return Some(dir);
        }
        match dir.parent() {
            Some(parent) => dir = parent.to_path_buf(),
            None => break, // filesystem root: keep going to the fallbacks below
        }
    }
    // installed build: the library usually lives in the user's Documents folder
    if let Ok(home) = std::env::var("USERPROFILE") {
        let lib = PathBuf::from(home)
            .join("Documents")
            .join("Projects")
            .join("WallpaperCollectionManager");
        if is_project_root(&lib) {
            return Some(lib);
        }
    }
    None
}

fn is_project_root(dir: &Path) -> bool {
    dir.join("worker").join("server.py").exists() && dir.join("Wallpapers").exists()
}

/// Installed builds ship the frozen worker as a bundle resource in `binaries/`
/// next to the exe; prefer the msvc build when both variants are staged.
fn bundled_worker() -> Option<PathBuf> {
    let dir = std::env::current_exe().ok()?.parent()?.join("binaries");
    let mut fallback: Option<PathBuf> = None;
    for entry in std::fs::read_dir(dir).ok()? {
        let p = entry.ok()?.path();
        let name = p.file_name()?.to_string_lossy().to_lowercase();
        if name.starts_with("wallpaper-worker") && name.ends_with(".exe") && p.is_file() {
            if name.contains("msvc") {
                return Some(p);
            }
            fallback = Some(p);
        }
    }
    fallback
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
    let script = root.join("worker").join("server.py");
    let mut cmd = if script.exists() {
        // dev checkout: run the worker with the project's venv python
        let py = root.join(".venv").join("Scripts").join("python.exe");
        let py = if py.exists() { py } else { PathBuf::from("python") };
        let mut c = Command::new(py);
        c.arg(&script);
        c
    } else {
        // installed build: frozen worker shipped as a bundle resource
        let worker = bundled_worker().ok_or_else(|| {
            format!(
                "worker not found: no {} (dev script) and no bundled worker next to the exe",
                script.display()
            )
        })?;
        Command::new(worker)
    };
    let mut child = cmd
        .env("WALLPAPER_ROOT", root)
        .current_dir(root)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("failed to start worker for {}: {e}", root.display()))?;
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
        if !st.restarting {
            st.last_error = Some("worker process exited unexpectedly".into());
        }
        st.restarting = false;
        app_log(&root_rd, "worker exited (stdout EOF)");
    });

    let mut st = state.lock().unwrap();
    st.worker = Some(Worker { child, stdin });
    st.last_error = None;
    st.restarting = false;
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

fn current_root(root: &RootState) -> PathBuf {
    root.0.lock().unwrap().clone()
}

#[tauri::command]
fn project_root(root: tauri::State<RootState>) -> String {
    current_root(&root).display().to_string()
}

#[tauri::command]
fn app_version() -> String {
    env!("CARGO_PKG_VERSION").to_string()
}

/// What the shell knows about the library without starting the worker: enough for
/// the app to decide between Setup and the main UI.
#[tauri::command]
fn library_status(root: tauri::State<RootState>) -> Value {
    let root = current_root(&root);
    let catalog = root.join("Wallpapers").join("Wallpaper-Catalog").join("catalog.json");
    let catalog_count = std::fs::read_to_string(&catalog)
        .ok()
        .and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .and_then(|v| v.get("count").and_then(Value::as_u64));
    serde_json::json!({
        "root": root.display().to_string(),
        "configured": saved_root().is_some(),
        "has_library": catalog.exists(),
        "has_database": root.join("data").join("app.db").exists(),
        "catalog_count": catalog_count,
        "app_version": env!("CARGO_PKG_VERSION"),
    })
}

/// Point the app (and the worker) at a library folder the user picked.
#[tauri::command]
fn library_select(
    state: tauri::State<Shared>,
    root: tauri::State<RootState>,
    path: String,
) -> Result<Value, String> {
    let chosen = PathBuf::from(path.trim());
    if !chosen.is_dir() {
        return Err(format!("not a folder: {}", chosen.display()));
    }
    let chosen = chosen.canonicalize().unwrap_or(chosen);
    {
        let mut st = state.lock().unwrap();
        st.restarting = true; // this exit is intentional
        if let Some(mut w) = st.worker.take() {
            let _ = w.child.kill();
            let _ = w.child.wait();
        }
        for (_, tx) in st.pending.drain() {
            let _ = tx.send(serde_json::json!({"__dead": true}));
        }
        st.last_error = None;
    }
    save_root(&chosen)?;
    *root.0.lock().unwrap() = chosen.clone();
    app_log(&chosen, "library root selected by the user");
    Ok(serde_json::json!({"root": chosen.display().to_string(), "ok": true}))
}

#[tauri::command]
fn worker_request(
    state: tauri::State<Shared>,
    root: tauri::State<RootState>,
    method: String,
    params: Value,
) -> Result<Value, String> {
    request(&state, &current_root(&root), &method, params, Duration::from_secs(180))
}

#[tauri::command]
fn worker_start(state: tauri::State<Shared>, root: tauri::State<RootState>) -> Result<String, String> {
    let path = current_root(&root);
    ensure_spawned(&state, &path)?;
    let v = request(&state, &path, "version", Value::Null, Duration::from_secs(30))?;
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
fn worker_stop(state: tauri::State<Shared>, root: tauri::State<RootState>) -> Result<String, String> {
    let path = current_root(&root);
    let _ = request(&state, &path, "shutdown", Value::Null, Duration::from_secs(5));
    let mut st = state.lock().unwrap();
    if let Some(mut w) = st.worker.take() {
        let _ = w.child.kill();
        let _ = w.child.wait();
    }
    app_log(&path, "worker stopped by user");
    Ok("stopped".into())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let root = resolve_root();
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_process::init())
        .manage(Arc::new(Mutex::new(State::default())))
        .manage(RootState(Mutex::new(root)))
        .invoke_handler(tauri::generate_handler![
            project_root,
            app_version,
            library_status,
            library_select,
            worker_request,
            worker_start,
            worker_status,
            worker_stop
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
