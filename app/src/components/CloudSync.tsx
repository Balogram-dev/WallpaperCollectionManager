import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  CloudDownload,
  Pause,
  Play,
  RefreshCw,
  X,
} from "lucide-react";
import {
  cloudCancel,
  cloudCatalog,
  cloudPause,
  cloudResume,
  cloudStart,
  cloudStatus,
  type CloudCatalog,
  type CloudStatus,
} from "../lib/tauri";

export function humanBytes(n: number): string {
  if (!n) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = n;
  let u = 0;
  while (v >= 1000 && u < units.length - 1) {
    v /= 1000;
    u += 1;
  }
  return `${v < 10 && u > 0 ? v.toFixed(1) : Math.round(v)} ${units[u]}`;
}

export function humanDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return "—";
  const s = Math.round(seconds);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min ${s % 60}s`;
  return `${Math.floor(m / 60)} h ${m % 60} min`;
}

function Bar({ value, className = "" }: { value: number; className?: string }) {
  return (
    <div className={`h-1.5 overflow-hidden rounded-full bg-neutral-100 dark:bg-[#0a0a0c] ${className}`}>
      <div
        className="h-full bg-amber-500 transition-[width] duration-300"
        style={{ width: `${Math.max(0, Math.min(100, value * 100))}%` }}
      />
    </div>
  );
}

/**
 * The online library download: fetch the catalog, show the plan, run the job and
 * follow its progress. Used by Setup (first launch) and Settings (library updates).
 */
export default function CloudSync({
  onReady,
  actionLabel = "Download library",
  compact = false,
}: {
  onReady?: () => void;
  actionLabel?: string;
  compact?: boolean;
}) {
  const [info, setInfo] = useState<CloudCatalog | null>(null);
  const [job, setJob] = useState<CloudStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [speed, setSpeed] = useState(0);
  const last = useRef<{ bytes: number; at: number } | null>(null);

  const loadInfo = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setInfo(await cloudCatalog());
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadInfo();
  }, [loadInfo]);

  const running = job?.job?.status === "running";
  const jobId = job?.job?.id;

  useEffect(() => {
    if (!running || !jobId) return;
    const t = setInterval(async () => {
      try {
        const s = await cloudStatus(jobId);
        const done = s.job?.bytes_done ?? 0;
        const now = Date.now();
        if (last.current && now > last.current.at) {
          setSpeed(((done - last.current.bytes) * 1000) / (now - last.current.at));
        }
        last.current = { bytes: done, at: now };
        setJob(s);
        if (s.job && s.job.status !== "running") {
          setSpeed(0);
          last.current = null;
          loadInfo();
          if (s.job.status === "done") onReady?.();
        }
      } catch {
        /* transient worker hiccup: keep polling */
      }
    }, 700);
    return () => clearInterval(t);
  }, [running, jobId, loadInfo, onReady]);

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await cloudStart();
      setJob(await cloudStatus(r.job_id));
      last.current = { bytes: 0, at: Date.now() };
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const control = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(String(e));
    }
  };

  const j = job?.job;
  const fraction = j && j.bytes_total ? j.bytes_done / Math.max(j.bytes_total, 1) : 0;
  const eta = speed > 0 && j ? (j.bytes_total - j.bytes_done) / speed : 0;
  const finished = j && ["done", "done-with-errors"].includes(j.status);
  const errors = job?.errors_total ?? 0;
  const paused = j && ["paused", "cancelled", "interrupted"].includes(j.status);

  return (
    <div className={compact ? "space-y-3" : "space-y-4"}>
      {!compact && (
        <div>
          <h2 className="text-sm font-semibold">The online library</h2>
          <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
            The app ships without wallpapers and downloads the published collection on first
            use. Every file is verified by SHA-256 before it is added.
          </p>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          {error}
        </div>
      )}

      {loading && !info && (
        <p className="text-xs text-neutral-500 dark:text-neutral-400">Checking the online catalog…</p>
      )}

      {info && (
        <div className="rounded-xl border border-neutral-200 bg-white p-3 text-[13px] dark:border-[#26262e] dark:bg-[#16161b]">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <span className="font-medium">Catalog v{info.version}</span>
            <span className="text-neutral-500 dark:text-neutral-400">
              {info.count.toLocaleString()} wallpapers · {humanBytes(info.bytes)}
            </span>
            <span className="ml-auto text-xs text-neutral-500 dark:text-neutral-400">
              {humanBytes(info.free_bytes)} free on this drive
            </span>
          </div>

          {!j && (
            <div className="mt-2 space-y-2">
              {info.to_download > 0 ? (
                <p className="text-xs text-neutral-500 dark:text-neutral-400">
                  {info.to_download.toLocaleString()} files ({humanBytes(info.bytes_to_download)})
                  are not on this PC yet. Needs about {humanBytes(info.required_bytes)} including
                  temporary space.
                </p>
              ) : (
                <p className="flex items-center gap-1.5 text-xs text-emerald-600 dark:text-emerald-400">
                  <CheckCircle2 size={13} /> The library here is up to date.
                </p>
              )}
              {!info.enough_space && (
                <p className="flex items-center gap-1.5 text-xs text-red-600 dark:text-red-400">
                  <AlertTriangle size={13} /> Not enough free disk space for this download.
                </p>
              )}
              <div className="flex gap-2">
                <button
                  onClick={start}
                  disabled={busy || !info.enough_space || info.to_download === 0}
                  className="flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500 disabled:opacity-40"
                >
                  <CloudDownload size={13} /> {actionLabel}
                </button>
                <button
                  onClick={loadInfo}
                  className="flex items-center gap-1.5 rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-100 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
                >
                  <RefreshCw size={13} /> Recheck
                </button>
                {info.to_download === 0 && onReady && (
                  <button onClick={onReady} className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-100 dark:border-[#26262e] dark:hover:bg-[#1c1c23]">
                    Open the library
                  </button>
                )}
              </div>
            </div>
          )}

          {j && (
            <div className="mt-2 space-y-2">
              <div className="flex items-center gap-2 text-xs">
                <span className="font-medium">
                  {running ? "Downloading" : finished ? "Finished" : paused ? "Paused" : j.status}
                </span>
                <span className="text-neutral-500 dark:text-neutral-400">
                  {j.done.toLocaleString()}/{j.total.toLocaleString()} files ·{" "}
                  {humanBytes(j.bytes_done)} of {humanBytes(j.bytes_total)}
                </span>
                {running && (
                  <span className="ml-auto text-neutral-500 dark:text-neutral-400">
                    {humanBytes(speed)}/s · {humanDuration(eta)} left
                  </span>
                )}
              </div>
              <Bar value={fraction} />
              {running && job && job.active.length > 0 && (
                <ul className="max-h-24 space-y-0.5 overflow-y-auto text-[11px] text-neutral-500 dark:text-neutral-400">
                  {job.active.map((a) => (
                    <li key={a.path} className="truncate">{a.path}</li>
                  ))}
                </ul>
              )}
              {errors > 0 && (
                <div className="rounded-lg border border-amber-300/60 bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
                  <div className="flex items-center gap-1.5 font-medium">
                    <AlertTriangle size={12} /> {errors} files could not be downloaded
                  </div>
                  <ul className="mt-1 max-h-20 space-y-0.5 overflow-y-auto">
                    {(job?.failed_items ?? []).map((f) => (
                      <li key={f.path} className="truncate">{f.path} — {f.error}</li>
                    ))}
                  </ul>
                </div>
              )}
              {finished && !errors && (
                <p className="flex items-center gap-1.5 text-xs text-emerald-600 dark:text-emerald-400">
                  <CheckCircle2 size={13} /> {j.registered.toLocaleString()} wallpapers registered
                  and verified.
                </p>
              )}
              <div className="flex gap-2">
                {running && (
                  <>
                    <button
                      onClick={() => control(() => cloudPause(j.id))}
                      className="flex items-center gap-1.5 rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-100 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
                    >
                      <Pause size={13} /> Pause
                    </button>
                    <button
                      onClick={() => control(() => cloudCancel(j.id))}
                      className="flex items-center gap-1.5 rounded-lg border border-neutral-200 px-3 py-1.5 text-xs text-red-600 hover:bg-red-50 dark:border-[#26262e] dark:hover:bg-red-500/10"
                    >
                      <X size={13} /> Cancel
                    </button>
                  </>
                )}
                {(paused || (finished && errors > 0)) && (
                  <button
                    onClick={() => control(async () => { await cloudResume(j.id); setJob(await cloudStatus(j.id)); })}
                    className="flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500"
                  >
                    <Play size={13} /> {paused ? "Resume" : "Retry failed"}
                  </button>
                )}
                {!running && (
                  <button
                    onClick={() => { setJob(null); loadInfo(); }}
                    className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-100 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
                  >
                    Done
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
