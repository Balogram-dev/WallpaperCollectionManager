import { useCallback, useEffect, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { Ban, Check, Download, FolderInput, RotateCcw, Search, ShieldAlert, X } from "lucide-react";
import {
  downloadsCancel,
  downloadsEnqueue,
  downloadsJobs,
  downloadsResume,
  downloadsSearch,
  downloadsSources,
  downloadsStatus,
  settingsSet,
  inboxApprove,
  inboxImport,
  inboxList,
  inboxReject,
  type DownloadCandidate,
  type DownloadJob,
  type DownloadStatus,
  type InboxItem,
  type SourceInfo,
} from "../lib/tauri";

const field =
  "rounded-lg border border-neutral-200 bg-white px-2.5 py-1.5 text-xs dark:border-[#26262e] dark:bg-[#16161b]";

export default function Discover() {
  const [sources, setSources] = useState<SourceInfo[]>([]);
  const [source, setSource] = useState("wallhaven");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<DownloadCandidate[]>([]);
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<DownloadStatus | null>(null);
  const [jobs, setJobs] = useState<DownloadJob[]>([]);
  const [inbox, setInbox] = useState<InboxItem[]>([]);
  const [manual, setManual] = useState("");
  const [error, setError] = useState<string | null>(null);

  const current = sources.find((s) => s.id === source);
  const selectable = sources.filter((s) => s.enabled);

  const loadSources = useCallback(() => {
    downloadsSources()
      .then((r) => {
        setSources(r.sources);
        const enabled = r.sources.filter((s) => s.enabled);
        if (enabled.length && !enabled.some((s) => s.id === source)) setSource(enabled[0].id);
      })
      .catch((e) => setError(String(e)));
  }, [source]);

  const toggleSource = async (id: string, on: boolean) => {
    setError(null);
    const next = Object.fromEntries(sources.map((s) => [s.id, s.id === id ? on : s.enabled]));
    try {
      await settingsSet({ downloadSources: next });
      loadSources();
    } catch (e) {
      setError(String(e));
    }
  };

  const refresh = useCallback(async () => {
    try {
      const [i, j] = await Promise.all([inboxList(), downloadsJobs()]);
      setInbox(i.items);
      setJobs(j.jobs);
    } catch (e) { setError(String(e)); }
  }, []);

  useEffect(() => {
    loadSources();
    refresh();
  }, [loadSources, refresh]);

  useEffect(() => {
    if (!job || ["done", "cancelled", "failed"].includes(job.job.status)) return;
    const t = setInterval(async () => {
      try {
        const s = await downloadsStatus(job.job.id);
        setJob(s);
        if (["done", "cancelled"].includes(s.job.status)) refresh();
      } catch { /* noop */ }
    }, 800);
    return () => clearInterval(t);
  }, [job?.job.id, job?.job.status, refresh]);


  const search = async () => {
    setBusy(true); setError(null);
    try {
      const out = await downloadsSearch(source, query, 12);
      setResults(out.items);
    } catch (e) { setError(String(e)); setResults([]); }
    finally { setBusy(false); }
  };

  const enqueue = async () => {
    setBusy(true); setError(null);
    try {
      const out = await downloadsEnqueue(source, query, 6);
      setJob(await downloadsStatus(out.job_id));
      refresh();
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  };

  const manualImport = async () => {
    if (!manual.trim()) return;
    setError(null);
    try { await inboxImport(manual.trim()); setManual(""); await refresh(); }
    catch (e) { setError(String(e)); }
  };

  const approve = async (id: number) => {
    try { await inboxApprove(id); await refresh(); } catch (e) { setError(String(e)); }
  };
  const reject = async (id: number) => {
    try { await inboxReject(id); await refresh(); } catch (e) { setError(String(e)); }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-4 p-6">
      <div>
        <h2 className="text-sm font-semibold">Discovery &amp; inbox</h2>
        <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
          Search permitted sources, queue downloads, then review everything in the inbox before it
          enters the library. Duplicates are checked by MD5 before import.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">{error}</div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-3 rounded-xl border border-neutral-200 bg-white p-3 dark:border-[#26262e] dark:bg-[#16161b]">
          <div className="flex flex-wrap items-center gap-2">
            <select value={source} onChange={(e) => { setSource(e.target.value); setResults([]); }} className={field}>
              {selectable.map((s) => <option key={s.id} value={s.id}>{s.id}</option>)}
            </select>
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search…" className={field + " min-w-0 flex-1"} />
            <button onClick={search} disabled={busy || !query.trim() || !current?.enabled}
              className="flex items-center gap-1 rounded-lg bg-amber-500 px-2 py-1.5 text-xs font-medium text-black disabled:opacity-40 dark:bg-[#c9a227]">
              <Search size={12} /> Search
            </button>
          </div>
          {current && (
            <p className="flex items-start gap-1 text-[11px] text-neutral-500 dark:text-neutral-400">
              {current.restricted ? <ShieldAlert size={12} className="mt-0.5 shrink-0 text-amber-500" /> : null}
              {current.license}{current.restricted ? " · automated access is blocked; use manual import." : ""}
              {current.needs_key ? " · needs an API key in Settings." : ""}
            </p>
          )}
          <details className="rounded-lg border border-neutral-100 px-2 py-1.5 text-[11px] dark:border-[#1f1f26]">
            <summary className="cursor-pointer text-neutral-500 dark:text-neutral-400">
              Sources ({selectable.length} of {sources.length} enabled)
            </summary>
            <div className="mt-1.5 space-y-1">
              {sources.map((s) => (
                <label key={s.id} className="flex items-start gap-2">
                  <input
                    type="checkbox"
                    checked={s.enabled}
                    onChange={(e) => toggleSource(s.id, e.target.checked)}
                    aria-label={`enable ${s.id}`}
                    className="mt-0.5"
                  />
                  <span className="min-w-0">
                    <span className={s.enabled ? "font-medium" : "text-neutral-400"}>{s.id}</span>
                    <span className="block truncate text-neutral-400">
                      {s.reason ?? s.license}
                    </span>
                  </span>
                </label>
              ))}
            </div>
            <p className="mt-1.5 text-neutral-400">
              Disabled sources never activate on their own and nothing is scraped.
            </p>
          </details>
          {results.length > 0 && (
            <>
              <div className="grid grid-cols-4 gap-2">
                {results.slice(0, 12).map((r) => (
                  <div key={r.url} className="overflow-hidden rounded-lg border border-neutral-200 dark:border-[#26262e]">
                    <img src={r.url} alt="" loading="lazy" className="aspect-[4/3] w-full object-cover" onError={(e) => { (e.target as HTMLImageElement).style.opacity = "0.15"; }} />
                    <div className="truncate px-1 py-0.5 text-[9px]">{r.title || r.w + "×" + r.h}</div>
                  </div>
                ))}
              </div>
              <button onClick={enqueue} disabled={busy}
                className="flex w-full items-center justify-center gap-1 rounded-lg border border-amber-500/50 px-2 py-1.5 text-xs text-amber-700 disabled:opacity-40 dark:text-[#e3bd4d]">
                <Download size={12} /> Download top 6 to inbox
              </button>
            </>
          )}
          <div className="flex gap-1 border-t border-neutral-100 pt-2 dark:border-[#1f1f26]">
            <input value={manual} onChange={(e) => setManual(e.target.value)} placeholder="Manual import: full file path" className={field + " min-w-0 flex-1"} />
            <button onClick={manualImport} disabled={!manual.trim()} className="flex items-center gap-1 rounded-lg border border-neutral-200 px-2 py-1.5 text-xs disabled:opacity-40 dark:border-[#26262e]">
              <FolderInput size={12} /> Import
            </button>
          </div>
          {job && (
            <div className="rounded-lg border border-neutral-200 p-2 text-[11px] dark:border-[#26262e]">
              <div className="flex items-center gap-2">
                <span className="font-medium">Job #{job.job.id} · {job.job.status}</span>
                <span className="ml-auto">{job.job.done}/{job.job.total}{job.job.failed ? ` · ${job.job.failed} failed` : ""}</span>
                {job.job.status === "running" && (
                  <button onClick={async () => { await downloadsCancel(job.job.id); setJob(await downloadsStatus(job.job.id)); }} className="text-red-600"><Ban size={12} /></button>
                )}
                {["done", "cancelled"].includes(job.job.status) && job.job.failed > 0 && (
                  <button onClick={async () => { const r = await downloadsResume(job.job.id); setJob(await downloadsStatus(r.job_id)); }} className="text-amber-600"><RotateCcw size={12} /></button>
                )}
              </div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-neutral-100 dark:bg-[#0a0a0c]">
                <div className="h-full bg-amber-500" style={{ width: `${job.job.total ? (100 * job.job.done) / job.job.total : 0}%` }} />
              </div>
            </div>
          )}
        </div>

        <div className="space-y-2 rounded-xl border border-neutral-200 bg-white p-3 dark:border-[#26262e] dark:bg-[#16161b]">
          <div className="flex items-center justify-between text-xs font-semibold">
            <span>Inbox ({inbox.filter((i) => i.status === "pending").length} pending)</span>
          </div>
          <div className="max-h-[420px] space-y-2 overflow-y-auto">
            {inbox.map((i) => (
              <div key={i.id} className="flex items-center gap-2 rounded-lg border border-neutral-100 p-1.5 text-[11px] dark:border-[#1f1f26]">
                <img src={convertFileSrc(i.path)} alt="" className="h-10 w-16 rounded object-cover" />
                <div className="min-w-0 flex-1">
                  <div className="truncate">{i.name}</div>
                  <div className="text-[10px] text-neutral-500 dark:text-neutral-400">
                    {i.w}×{i.h} · {i.status}{i.duplicate_of ? ` of ${i.duplicate_of}` : ""}
                  </div>
                </div>
                {i.status === "pending" && (
                  <>
                    <button onClick={() => approve(i.id)} aria-label="Approve import" className="rounded bg-emerald-500/10 p-1 text-emerald-600 dark:text-emerald-400"><Check size={13} /></button>
                    <button onClick={() => reject(i.id)} aria-label="Reject import" className="rounded bg-red-500/10 p-1 text-red-600 dark:text-red-400"><X size={13} /></button>
                  </>
                )}
                {i.status === "duplicate" && (
                  <button onClick={() => reject(i.id)} className="text-[10px] text-red-600">discard</button>
                )}
              </div>
            ))}
            {inbox.length === 0 && <div className="py-8 text-center text-[11px] text-neutral-500">Inbox is empty.</div>}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-neutral-200 dark:border-[#26262e]">
        <div className="border-b border-neutral-200 px-3 py-2 text-xs font-semibold dark:border-[#26262e]">Download jobs</div>
        {jobs.map((j) => (
          <div key={j.id} className="flex items-center gap-2 border-b border-neutral-100 px-3 py-1.5 text-[11px] dark:border-[#1f1f26]">
            <span className="w-8 text-neutral-400">#{j.id}</span>
            <span className="w-20">{j.source}</span>
            <span className="w-20">{j.status}</span>
            <span className="text-neutral-500">{j.done}/{j.total}{j.failed ? ` · ${j.failed} failed` : ""}</span>
            <span className="ml-auto truncate text-neutral-400">{j.query}</span>
          </div>
        ))}
        {jobs.length === 0 && <div className="px-3 py-6 text-center text-[11px] text-neutral-500">No downloads yet.</div>}
      </div>
    </div>
  );
}
