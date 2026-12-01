import { useState } from "react";
import { open } from "@tauri-apps/plugin-dialog";
import { FolderOpen, HardDrive } from "lucide-react";
import CloudSync from "../components/CloudSync";
import { librarySelect, type LibraryStatus } from "../lib/tauri";

/**
 * First launch: pick where the library lives, then download the published
 * collection. If the chosen folder already contains a library, the app opens
 * straight into it and nothing is downloaded.
 */
export default function Setup({
  status,
  onReady,
}: {
  status: LibraryStatus;
  onReady: () => void;
}) {
  const [folder, setFolder] = useState(status.configured ? status.root : "");
  const [choosing, setChoosing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const choose = async () => {
    setChoosing(true);
    setError(null);
    try {
      const picked = await open({
        directory: true,
        multiple: false,
        title: "Choose where the wallpaper library should live",
      });
      if (!picked || Array.isArray(picked)) return;
      const result = await librarySelect(picked);
      setFolder(result.root);
      onReady();
    } catch (e) {
      setError(String(e));
    } finally {
      setChoosing(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-neutral-100 p-6 text-neutral-900 dark:bg-[#0d0d10] dark:text-neutral-100">
      <div className="w-full max-w-xl space-y-4">
        <div>
          <div className="text-lg font-semibold tracking-tight">Wallpaper Collection Manager</div>
          <p className="mt-1 text-xs text-neutral-500 dark:text-neutral-400">
            One-time setup. Choose where the library should live, then download it.
          </p>
        </div>

        {error && (
          <div className="rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
            {error}
          </div>
        )}

        <section className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-[#26262e] dark:bg-[#16161b]">
          <h2 className="mb-1 flex items-center gap-1.5 text-[13px] font-semibold">
            <HardDrive size={14} /> 1 · Library location
          </h2>
          <p className="mb-3 text-[11px] text-neutral-500 dark:text-neutral-400">
            The wallpapers are stored in a <code>Wallpapers</code> folder inside this location.
            Nothing outside it is touched — the app never edits the existing collection.
          </p>
          <div className="flex items-center gap-2">
            <code className="min-w-0 flex-1 truncate rounded-lg border border-neutral-200 bg-neutral-50 px-2.5 py-1.5 text-[12px] dark:border-[#26262e] dark:bg-[#0f0f13]">
              {folder || "no folder chosen yet"}
            </code>
            <button
              onClick={choose}
              disabled={choosing}
              className="flex shrink-0 items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500 disabled:opacity-40"
            >
              <FolderOpen size={13} /> {choosing ? "Opening…" : "Choose folder…"}
            </button>
          </div>
        </section>

        <section className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-[#26262e] dark:bg-[#16161b]">
          <h2 className="mb-2 flex items-center gap-1.5 text-[13px] font-semibold">
            <span className="text-amber-600 dark:text-amber-400">2</span> · Download the collection
          </h2>
          <CloudSync onReady={onReady} actionLabel="Download library" />
        </section>
      </div>
    </div>
  );
}
