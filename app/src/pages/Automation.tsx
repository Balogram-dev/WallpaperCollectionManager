import { useCallback, useEffect, useState } from "react";
import { DatabaseZap, ImageOff, Inbox, RefreshCw } from "lucide-react";
import {
  catalogStatus,
  maintenanceErrors,
  maintenanceJobs,
  maintenanceRun,
  type CatalogStatus,
  type JobError,
  type MaintJob,
} from "../lib/tauri";

export default function Automation() {
  const [catalog, setCatalog] = useState<CatalogStatus | null>(null);
  const [jobs, setJobs] = useState<MaintJob[]>([]);
  const [errors, setErrors] = useState<JobError[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [c, j, e] = await Promise.all([catalogStatus(), maintenanceJobs(), maintenanceErrors()]);
      setCatalog(c); setJobs(j.jobs); setErrors(e.errors);
    } catch (err) { setError(String(err)); }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  useEffect(() => {
    if (!jobs.some((j) => j.status === "running")) return;
    const t = setInterval(refresh, 1200);
    return () => clearInterval(t);
  }, [jobs, refresh]);

  const run = async (kind: string) => {
    setBusy(true); setError(null);
    try { await maintenanceRun(kind); await refresh(); }
    catch (err) { setError(String(err)); }
    finally { setBusy(false); }
  };

  const actions = [
    { kind: "inbox", label: "Validate inbox", desc: "Measure, score and classify pending downloads", icon: Inbox },
    { kind: "thumbs", label: "Repair thumbnails", desc: "Generate any missing preview thumbnails", icon: ImageOff },
    { kind: "catalog", label: "Sync catalog", desc: "Rewrite catalog.csv/json from the database", icon: DatabaseZap },
  ];

  return (
    <div className="mx-auto max-w-5xl space-y-4 p-6">
      <div>
        <h2 className="text-sm font-semibold">Automation &amp; maintenance</h2>
        <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
          Incremental jobs with progress, error logging and recovery. Interrupted jobs are marked
          on startup; catalog writes keep a backup.
        </p>
      </div>
      {error && <div className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700 dark:bg-red-500/10 dark:text-red-300">{error}</div>}

      <div className="grid gap-3 md:grid-cols-3">
        {actions.map((a) => (
          <div key={a.kind} className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-[#26262e] dark:bg-[#16161b]">
            <a.icon size={18} className="text-amber-500" />
            <div className="mt-2 text-[13px] font-medium">{a.label}</div>
            <div className="mt-0.5 text-[11px] text-neutral-500 dark:text-neutral-400">{a.desc}</div>
            <button onClick={() => run(a.kind)} disabled={busy}
              className="mt-3 w-full rounded-lg border border-amber-500/50 px-2 py-1.5 text-[11px] text-amber-700 disabled:opacity-40 dark:text-[#e3bd4d]">
              Run now
            </button>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-neutral-200 bg-white p-4 text-xs dark:border-[#26262e] dark:bg-[#16161b]">
        <div className="flex items-center gap-2">
          <span className="font-medium">Catalog sync</span>
          {catalog?.synced ? (
            <span className="rounded-full border border-emerald-500/40 px-2 py-0.5 text-[10px] text-emerald-600 dark:text-emerald-400">in sync</span>
          ) : (
            <span className="rounded-full border border-amber-500/40 px-2 py-0.5 text-[10px] text-amber-700 dark:text-[#e3bd4d]">out of sync</span>
          )}
          <span className="ml-auto text-neutral-500 dark:text-neutral-400">
            {catalog?.catalog_count ?? 0} catalog rows · {catalog?.db_count ?? 0} in database
          </span>
        </div>
        <div className="mt-1 text-[11px] text-neutral-500 dark:text-neutral-400">
          Generated {catalog?.generated ?? "never"}{catalog?.backup ? " · backup available" : ""}
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-neutral-200 dark:border-[#26262e]">
        <div className="flex items-center gap-2 border-b border-neutral-200 px-3 py-2 text-xs font-semibold dark:border-[#26262e]">
          <RefreshCw size={12} /> Job history
        </div>
        {jobs.map((j) => (
          <div key={j.id} className="flex items-center gap-2 border-b border-neutral-100 px-3 py-2 text-[11px] dark:border-[#1f1f26]">
            <span className="w-8 text-neutral-400">#{j.id}</span>
            <span className="w-24">{j.kind}</span>
            <span className={"w-20 " + (j.status === "done" ? "text-emerald-600" : j.status === "failed" ? "text-red-600" : "")}>{j.status}</span>
            <span className="text-neutral-500 dark:text-neutral-400">{j.done}/{j.total}{j.failed ? ` · ${j.failed} failed` : ""}</span>
            <span className="ml-auto text-neutral-400">{j.finished_at ?? j.created_at}</span>
          </div>
        ))}
        {jobs.length === 0 && <div className="px-3 py-6 text-center text-[11px] text-neutral-500">No maintenance jobs yet.</div>}
      </div>

      {errors.length > 0 && (
        <div className="rounded-xl border border-red-300/50 p-3 dark:border-red-500/30">
          <div className="mb-1 text-xs font-semibold text-red-700 dark:text-red-300">Error log</div>
          {errors.map((e) => (
            <div key={e.id} className="text-[11px] text-red-600 dark:text-red-300">
              #{e.job_id} · item {e.item}: {e.error}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
