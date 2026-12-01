import { useCallback, useEffect, useState } from "react";
import { open } from "@tauri-apps/plugin-dialog";
import { FolderOpen } from "lucide-react";
import AppUpdater from "../components/AppUpdater";
import CloudSync from "../components/CloudSync";
import {
  callWorker,
  librarySelect,
  libraryStatus,
  projectRoot,
  workerStart,
  workerStop,
  workerStatus,
  type LibraryStatus,
  type MigrationReport,
  type WorkerStatus,
} from "../lib/tauri";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-neutral-100 py-2.5 text-[13px] dark:border-[#1f1f26]">
      <span className="text-neutral-500 dark:text-neutral-400">{label}</span>
      <span className="break-all text-right">{children}</span>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-[#26262e] dark:bg-[#16161b]">
      <h2 className="mb-2 text-[13px] font-semibold">{title}</h2>
      {children}
    </section>
  );
}

export default function Settings({
  onWorkerChange,
  onLibraryChange,
}: {
  onWorkerChange: () => void;
  onLibraryChange?: () => void;
}) {
  const [root, setRoot] = useState("");
  const [status, setStatus] = useState<WorkerStatus | null>(null);
  const [lib, setLib] = useState<LibraryStatus | null>(null);
  const [report, setReport] = useState<MigrationReport | null>(null);
  const [migrating, setMigrating] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const refresh = useCallback(() => {
    workerStatus().then(setStatus).catch(() => setStatus(null));
    libraryStatus().then(setLib).catch(() => setLib(null));
    callWorker<MigrationReport>("migration_report")
      .then((r) => setReport("ok" in r ? r : null))
      .catch(() => setReport(null));
  }, []);

  useEffect(() => {
    projectRoot().then(setRoot).catch(() => {});
    refresh();
  }, [refresh]);

  const runMigration = async () => {
    if (!confirm("Rebuild the application database (data/app.db) from the existing catalog? The library files themselves are only read, never written.")) return;
    setMigrating(true);
    setMessage(null);
    try {
      const r = await callWorker<MigrationReport>("migrate_library");
      setReport(r);
      setMessage(r.ok ? "Migration completed successfully." : "Migration finished with problems — see the report.");
    } catch (e) {
      setMessage(String(e));
    } finally {
      setMigrating(false);
    }
  };

  const chooseLibrary = async () => {
    setMessage(null);
    try {
      const picked = await open({
        directory: true,
        multiple: false,
        title: "Choose the library folder",
      });
      if (!picked || Array.isArray(picked)) return;
      const r = await librarySelect(picked);
      setRoot(r.root);
      setMessage(`Library folder set to ${r.root}`);
      onWorkerChange();
      refresh();
      onLibraryChange?.();
    } catch (e) {
      setMessage(String(e));
    }
  };

  return (
    <div className="max-w-3xl space-y-6 p-6">
      <Section title="Library">
        <Row label="Folder">{lib?.root || root || "—"}</Row>
        <Row label="Wallpapers">
          {lib?.catalog_count != null ? lib.catalog_count.toLocaleString() : "—"}
        </Row>
        <Row label="Database">
          {lib?.has_database ? "present" : "not rebuilt yet"}
        </Row>
        <div className="mt-3">
          <button
            onClick={chooseLibrary}
            className="flex items-center gap-1.5 rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-100 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
          >
            <FolderOpen size={13} /> Change library folder…
          </button>
        </div>
        <p className="mt-2 text-[11px] text-neutral-500 dark:text-neutral-400">
          Pointing the app at another folder restarts the engine against it. Existing
          files are never modified; missing ones are downloaded and verified.
        </p>
        <div className="mt-4 border-t border-neutral-100 pt-3 dark:border-[#1f1f26]">
          <CloudSync compact actionLabel="Download updates" />
        </div>
      </Section>

      <Section title="Application updates">
        <AppUpdater version={lib?.app_version ?? "—"} />
        <p className="mt-2 text-[11px] text-neutral-500 dark:text-neutral-400">
          Updates are delivered as signed installers from GitHub Releases; the app checks
          them for a matching signature before installing.
        </p>
      </Section>

      <Section title="Worker engine">
        <Row label="Status">
          <span className={status?.running ? "text-emerald-600 dark:text-emerald-400" : "text-neutral-500"}>
            {status?.running ? "running" : status?.last_error ?? "offline"}
          </span>
        </Row>
        <Row label="Python">
          {root ? `${root}\\.venv\\Scripts\\python.exe` : "—"}
        </Row>
        <Row label="Engine script">
          {root ? `${root}\\worker\\server.py` : "—"}
        </Row>
        <div className="mt-3 flex gap-2">
          <button
            onClick={async () => {
              try { setMessage(`Worker started — ${await workerStart()}`); } catch (e) { setMessage(String(e)); }
              onWorkerChange(); refresh();
            }}
            className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500"
          >
            Start worker
          </button>
          <button
            onClick={async () => {
              try { setMessage(await workerStop()); } catch (e) { setMessage(String(e)); }
              onWorkerChange(); refresh();
            }}
            className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-100 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
          >
            Stop worker
          </button>
        </div>
        {message && <p className="mt-2 text-xs text-neutral-500 dark:text-neutral-400">{message}</p>}
      </Section>

      <Section title="Library database">
        {report && (
          <>
            <Row label="Registered">
              {report.registered} / {report.catalog_rows} catalog rows
            </Row>
            <Row label="Original ↔ derivative links">{report.relationships} of {report.converted_rows}</Row>
            <Row label="Manual categories">{report.overrides_applied}</Row>
            <Row label="Duplicate groups">{report.duplicate_groups}</Row>
            <Row label="Problems">{report.problem_count}</Row>
            <Row label="Last run">{report.duration_s}s · {report.ok ? "OK" : "PROBLEMS"}</Row>
          </>
        )}
        <div className="mt-3">
          <button
            onClick={runMigration}
            disabled={migrating}
            className="rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-100 disabled:opacity-50 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
          >
            {migrating ? "Rebuilding… (~10s)" : "Rebuild database"}
          </button>
        </div>
        <p className="mt-2 text-[11px] text-neutral-500 dark:text-neutral-400">
          Reads Wallpapers/ and the catalog, computes content-MD5 identity, derives
          original↔derivative relationships and writes data/app.db. Library files are
          never modified.
        </p>
      </Section>
    </div>
  );
}
