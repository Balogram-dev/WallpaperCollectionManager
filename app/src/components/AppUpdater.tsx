import { useState } from "react";
import { check } from "@tauri-apps/plugin-updater";
import { relaunch } from "@tauri-apps/plugin-process";
import { Download, RefreshCw } from "lucide-react";

type Phase = "idle" | "checking" | "none" | "available" | "downloading" | "ready" | "error";

/**
 * Application updates come from GitHub Releases. The installer is signed and the
 * app verifies the signature with the public key baked into the build, so an
 * update cannot be swapped for foreign code.
 */
export default function AppUpdater({ version }: { version: string }) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [version2, setVersion2] = useState<string | null>(null);
  const [notes, setNotes] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const checkNow = async () => {
    setPhase("checking");
    setError(null);
    try {
      const update = await check();
      if (!update) {
        setPhase("none");
        return;
      }
      setVersion2(update.version);
      setNotes(update.body ?? null);
      setPhase("available");
    } catch (e) {
      setError(String(e));
      setPhase("error");
    }
  };

  const install = async () => {
    setPhase("downloading");
    setError(null);
    setProgress(0);
    try {
      const update = await check();
      if (!update) {
        setPhase("none");
        return;
      }
      let total = 0;
      let got = 0;
      await update.downloadAndInstall((event) => {
        if (event.event === "Started") {
          total = event.data.contentLength ?? 0;
        } else if (event.event === "Progress") {
          got += event.data.chunkLength;
          setProgress(total ? got / total : 0);
        } else if (event.event === "Finished") {
          setProgress(1);
        }
      });
      setPhase("ready");
      await relaunch();
    } catch (e) {
      setError(String(e));
      setPhase("error");
    }
  };

  return (
    <div className="space-y-2 text-[13px]">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-neutral-500 dark:text-neutral-400">Version</span>
        <span className="font-medium">{version}</span>
        <button
          onClick={checkNow}
          disabled={phase === "checking" || phase === "downloading"}
          className="ml-auto flex items-center gap-1.5 rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-100 disabled:opacity-40 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
        >
          <RefreshCw size={13} className={phase === "checking" ? "animate-spin" : ""} />
          {phase === "checking" ? "Checking…" : "Check for updates"}
        </button>
      </div>

      {phase === "none" && (
        <p className="text-xs text-emerald-600 dark:text-emerald-400">
          This is the latest version.
        </p>
      )}

      {phase === "available" && version2 && (
        <div className="rounded-lg border border-amber-300/60 bg-amber-50 px-3 py-2 text-xs dark:border-amber-500/30 dark:bg-amber-500/10">
          <div className="font-medium">Version {version2} is available.</div>
          {notes && <pre className="mt-1 whitespace-pre-wrap text-[11px] text-neutral-600 dark:text-neutral-300">{notes}</pre>}
          <button
            onClick={install}
            className="mt-2 flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500"
          >
            <Download size={13} /> Install and restart
          </button>
        </div>
      )}

      {phase === "downloading" && (
        <div className="space-y-1">
          <p className="text-xs text-neutral-500 dark:text-neutral-400">
            Downloading the update… {Math.round(progress * 100)}%
          </p>
          <div className="h-1.5 overflow-hidden rounded-full bg-neutral-100 dark:bg-[#0a0a0c]">
            <div className="h-full bg-amber-500" style={{ width: `${Math.round(progress * 100)}%` }} />
          </div>
        </div>
      )}

      {phase === "ready" && (
        <p className="text-xs text-neutral-500 dark:text-neutral-400">
          Installed. The app restarts to finish — if it did not, close and reopen it.
        </p>
      )}

      {error && (
        <p className="text-xs text-red-600 dark:text-red-400">{error}</p>
      )}
    </div>
  );
}
