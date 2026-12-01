import { useCallback, useEffect, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { Ban, CheckCircle2, Loader2, Play, RotateCcw, UserRound } from "lucide-react";
import {
  callWorker,
  editCancel,
  editJobs,
  editPortraits,
  editPresetCreate,
  editPresets,
  editResume,
  editStart,
  editStatus,
  projectRoot,
  type EditJob,
  type EditOp,
  type EditPreset,
  type EditStatus,
  type LibraryResult,
  type WallpaperRow,
} from "../lib/tauri";
import OpBuilder from "../components/OpBuilder";

export default function Batch() {
  const [root, setRoot] = useState("");
  const [rows, setRows] = useState<WallpaperRow[]>([]);
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [ops, setOps] = useState<EditOp[]>([]);
  const [presets, setPresets] = useState<EditPreset[]>([]);
  const [job, setJob] = useState<EditStatus | null>(null);
  const [jobs, setJobs] = useState<EditJob[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { projectRoot().then(setRoot).catch(() => {}); }, []);

  const loadPresets = useCallback(async () => {
    try { setPresets((await editPresets()).presets); } catch { /* noop */ }
  }, []);
  const loadJobs = useCallback(async () => {
    try { setJobs((await editJobs()).jobs); } catch { /* noop */ }
  }, []);

  useEffect(() => { loadPresets(); loadJobs(); }, [loadPresets, loadJobs]);

  useEffect(() => {
    const t = setTimeout(async () => {
      try {
        const out = await callWorker<LibraryResult>("library_query", { q: q || undefined, limit: 200 });
        setRows(out.items);
      } catch (e) { setError(String(e)); }
    }, q ? 250 : 0);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    if (!job || ["done", "cancelled", "interrupted", "failed"].includes(job.job.status)) return;
    const t = setInterval(async () => {
      try {
        const s = await editStatus(job.job.id);
        setJob(s);
        if (["done", "cancelled"].includes(s.job.status)) loadJobs();
      } catch { /* noop */ }
    }, 800);
    return () => clearInterval(t);
  }, [job?.job.id, job?.job.status, loadJobs]);

  const toggle = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const selectPortraits = async () => {
    try {
      const out = await editPortraits(200);
      const ids = out.items.filter((p) => p.recommended).map((p) => p.id);
      setSelected((prev) => new Set([...prev, ...ids]));
    } catch (e) { setError(String(e)); }
  };

  const start = async () => {
    if (selected.size === 0 || ops.length === 0) return;
    try { setJob(await editStatus((await editStart([...selected], ops)).job_id)); loadJobs(); }
    catch (e) { setError(String(e)); }
  };

  const cancel = async () => {
    if (!job) return;
    try { await editCancel(job.job.id); setJob(await editStatus(job.job.id)); } catch (e) { setError(String(e)); }
  };

  const resume = async (id: number) => {
    try { setJob(await editStatus((await editResume(id)).job_id)); loadJobs(); } catch (e) { setError(String(e)); }
  };

  const savePreset = async (name: string) => {
    try { await editPresetCreate(name, ops); await loadPresets(); } catch (e) { setError(String(e)); }
  };

  return (
    <div className="flex h-full min-h-0">
      <div className="flex w-72 shrink-0 flex-col border-r border-neutral-200 dark:border-[#26262e]">
        <div className="border-b border-neutral-200 p-3 dark:border-[#26262e]">
          <h2 className="text-sm font-semibold">Batch Processing</h2>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search library…"
            className="mt-2 w-full rounded-lg border border-neutral-200 bg-white px-2 py-1.5 text-xs dark:border-[#26262e] dark:bg-[#16161b]" />
          <div className="mt-2 flex items-center gap-2 text-[11px]">
            <span className="text-neutral-500 dark:text-neutral-400">{selected.size} selected</span>
            <button onClick={selectPortraits} className="ml-auto flex items-center gap-1 text-amber-600 dark:text-[#e3bd4d]">
              <UserRound size={11} /> add portraits
            </button>
            <button onClick={() => setSelected(new Set())} className="text-neutral-500">clear</button>
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-1.5">
          {rows.map((r) => (
            <button key={r.id} onClick={() => toggle(r.id)}
              className={"flex w-full items-center gap-2 rounded-lg px-1.5 py-1.5 text-left " +
                (selected.has(r.id) ? "bg-amber-500/10" : "hover:bg-neutral-50 dark:hover:bg-[#1c1c23]")}>
              <input type="checkbox" checked={selected.has(r.id)} readOnly className="accent-amber-500" />
              <img src={convertFileSrc(root ? `${root}/${r.thumb}` : r.thumb)} alt="" className="h-8 w-12 rounded object-cover" />
              <span className="min-w-0 flex-1 truncate text-[11px]">{r.name}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
        {error && <div className="rounded-lg bg-red-50 px-2 py-1 text-[11px] text-red-700 dark:bg-red-500/10 dark:text-red-300">{error}</div>}
        <OpBuilder ops={ops} setOps={setOps} presets={presets}
          onApplyPreset={(p) => setOps(p.ops)} onSavePreset={savePreset} />
        <div className="flex items-center gap-2">
          <button onClick={start} disabled={selected.size === 0 || ops.length === 0}
            className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-2 text-xs font-medium text-black disabled:opacity-40 dark:bg-[#c9a227]">
            <Play size={13} /> Start batch ({selected.size})
          </button>
          {job && ["running", "cancel_requested"].includes(job.job.status) && (
            <button onClick={cancel} className="flex items-center gap-1 rounded-lg border border-red-300 px-2 py-1.5 text-[11px] text-red-600 dark:border-red-500/40">
              <Ban size={12} /> Cancel
            </button>
          )}
        </div>

        {job && (
          <div className="rounded-xl border border-neutral-200 p-3 dark:border-[#26262e]">
            <div className="flex items-center gap-2 text-xs">
              {job.job.status === "running" ? <Loader2 size={14} className="animate-spin text-amber-500" /> : <CheckCircle2 size={14} className="text-emerald-500" />}
              <span className="font-medium">Job #{job.job.id} · {job.job.status}</span>
              <span className="ml-auto">{job.job.done}/{job.job.total} done{job.job.failed ? ` · ${job.job.failed} failed` : ""}</span>
            </div>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-neutral-100 dark:bg-[#0a0a0c]">
              <div className="h-full rounded-full bg-amber-500 transition-all"
                style={{ width: `${job.job.total ? (100 * job.job.done) / job.job.total : 0}%` }} />
            </div>
            {job.outputs.length > 0 && (
              <div className="mt-2 max-h-32 overflow-y-auto text-[11px] text-neutral-500 dark:text-neutral-400">
                {job.outputs.map((o) => (
                  <div key={o.id}>{o.source_id} → {o.output_id ?? "failed"}{o.error ? ` (${o.error})` : ""}</div>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="overflow-hidden rounded-xl border border-neutral-200 dark:border-[#26262e]">
          <div className="border-b border-neutral-200 px-3 py-2 text-xs font-semibold dark:border-[#26262e]">Job history</div>
          {jobs.map((j) => (
            <div key={j.id} className="flex items-center gap-2 border-b border-neutral-100 px-3 py-2 text-[11px] dark:border-[#1f1f26]">
              <span className="w-10 text-neutral-400">#{j.id}</span>
              <span className={"w-20 " + (j.status === "done" ? "text-emerald-600" : j.status === "failed" ? "text-red-600" : "")}>{j.status}</span>
              <span className="text-neutral-500 dark:text-neutral-400">{j.done}/{j.total}{j.failed ? ` · ${j.failed} failed` : ""}{j.preset ? ` · ${j.preset}` : ""}</span>
              <span className="ml-auto flex gap-1">
                <button onClick={async () => setJob(await editStatus(j.id))} className="rounded border border-neutral-200 px-1.5 py-0.5 dark:border-[#26262e]">view</button>
                {["interrupted", "cancelled"].includes(j.status) && (
                  <button onClick={() => resume(j.id)} className="flex items-center gap-1 rounded border border-amber-500/40 px-1.5 py-0.5 text-amber-700 dark:text-[#e3bd4d]">
                    <RotateCcw size={10} /> resume
                  </button>
                )}
              </span>
            </div>
          ))}
          {jobs.length === 0 && <div className="px-3 py-6 text-center text-[11px] text-neutral-500">No batch jobs yet.</div>}
        </div>
      </div>
    </div>
  );
}
