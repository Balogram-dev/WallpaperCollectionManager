import { useCallback, useEffect, useState } from "react";
import { ExternalLink, FolderHeart, Plus, Trash2 } from "lucide-react";
import {
  collectionsCreate,
  collectionsDelete,
  collectionsList,
  type CollectionSummary,
} from "../lib/tauri";

export default function Collections({ onOpen }: { onOpen: (id: number) => void }) {
  const [items, setItems] = useState<CollectionSummary[]>([]);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmId, setConfirmId] = useState<number | null>(null);

  const refresh = useCallback(async () => {
    try {
      const out = await collectionsList();
      setItems(out.collections ?? []);
    } catch (e) {
      setError(String(e));
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await collectionsCreate(name.trim());
      setName("");
      await refresh();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: number) => {
    if (confirmId !== id) {
      setConfirmId(id);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await collectionsDelete(id);
      setConfirmId(null);
      await refresh();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5 p-6">
      <div>
        <h2 className="text-sm font-semibold">Collections</h2>
        <p className="mt-1 text-xs text-neutral-500 dark:text-neutral-400">
          Group wallpapers across categories, folders and devices. Collections are stored in the
          app database and never modify the library files.
        </p>
      </div>

      <form onSubmit={create} className="flex gap-2">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="New collection name"
          className="min-w-0 flex-1 rounded-lg border border-neutral-200 bg-white px-3 py-2 text-[13px] outline-none focus:border-amber-500/60 dark:border-[#26262e] dark:bg-[#16161b]"
        />
        <button
          type="submit"
          disabled={!name.trim() || busy}
          className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-2 text-[13px] font-medium text-black hover:bg-amber-400 disabled:opacity-40 dark:bg-[#c9a227]"
        >
          <Plus size={14} /> Create
        </button>
      </form>

      {error && (
        <div className="rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          {error}
        </div>
      )}

      {items.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-neutral-300 py-16 text-sm text-neutral-500 dark:border-[#26262e] dark:text-neutral-400">
          <FolderHeart size={28} />
          No collections yet — create one above.
        </div>
      ) : (
        <ul className="divide-y divide-neutral-200 overflow-hidden rounded-xl border border-neutral-200 bg-white dark:divide-[#26262e] dark:border-[#26262e] dark:bg-[#16161b]">
          {items.map((c) => (
            <li key={c.id} className="flex items-center gap-3 px-4 py-3">
              <FolderHeart size={17} className="shrink-0 text-amber-500" />
              <div className="min-w-0 flex-1">
                <div className="truncate text-[13px] font-medium">{c.name}</div>
                <div className="text-xs text-neutral-500 dark:text-neutral-400">
                  {c.count} wallpaper{c.count === 1 ? "" : "s"} · created {c.created_at.slice(0, 10)}
                </div>
              </div>
              <button
                onClick={() => onOpen(c.id)}
                className="flex items-center gap-1 rounded-lg border border-neutral-200 px-2.5 py-1.5 text-xs hover:bg-neutral-100 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
              >
                Open <ExternalLink size={12} />
              </button>
              <button
                onClick={() => remove(c.id)}
                onBlur={() => setConfirmId((v) => (v === c.id ? null : v))}
                className={
                  "flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs " +
                  (confirmId === c.id
                    ? "border-red-400 bg-red-50 text-red-700 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-300"
                    : "border-neutral-200 text-neutral-500 hover:bg-neutral-100 dark:border-[#26262e] dark:hover:bg-[#1c1c23]")
                }
              >
                {confirmId === c.id ? "Confirm" : <Trash2 size={12} />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
