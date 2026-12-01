import { useCallback, useEffect, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { FolderTree, Plus, ScanSearch, Trash2 } from "lucide-react";
import {
  categoriesList,
  categoryCreate,
  categoryDelete,
  metadataQueue,
  metadataScan,
  metadataStats,
  metadataUpdate,
  projectRoot,
  type CategoryRow,
  type MetaQueueRow,
  type MetaStats,
} from "../lib/tauri";

const field =
  "rounded-lg border border-neutral-200 bg-white px-2 py-1 text-[11px] dark:border-[#26262e] dark:bg-[#16161b]";

function QueueRow({
  row,
  cats,
  root,
  onSaved,
}: {
  row: MetaQueueRow;
  cats: string[];
  root: string;
  onSaved: () => void;
}) {
  const [category, setCategory] = useState(row.category === "Uncategorized" ? "" : row.category);
  const [title, setTitle] = useState(row.title);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    setBusy(true);
    try {
      await metadataUpdate(row.wallpaper_id, {
        category: category || row.category,
        title,
      });
      onSaved();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-neutral-100 px-3 py-2 dark:border-[#1f1f26]">
      <img
        src={convertFileSrc(root ? `${root}/${row.thumb}` : row.thumb)}
        alt=""
        className="h-10 w-16 shrink-0 rounded object-cover"
      />
      <div className="min-w-0 flex-1">
        <div className="truncate text-xs">{row.name}</div>
        <div className="text-[11px] text-neutral-500 dark:text-neutral-400">
          {row.category} · suggested {row.suggested ?? "none"} ·{" "}
          {Math.round(row.confidence * 100)}%{row.reasons ? ` (${row.reasons})` : ""}
        </div>
      </div>
      <input
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        placeholder="Title"
        className={field + " w-40"}
      />
      <select value={category} onChange={(e) => setCategory(e.target.value)} className={field}>
        <option value="">Keep {row.category}</option>
        {cats.map((c) => (
          <option key={c} value={c}>{c}</option>
        ))}
      </select>
      <button
        onClick={save}
        disabled={busy}
        className="rounded-md bg-amber-500 px-2 py-1 text-[11px] font-medium text-black disabled:opacity-50 dark:bg-[#c9a227]"
      >
        Save
      </button>
    </div>
  );
}

export default function Categories() {
  const [root, setRoot] = useState("");
  const [stats, setStats] = useState<MetaStats | null>(null);
  const [cats, setCats] = useState<CategoryRow[]>([]);
  const [queue, setQueue] = useState<MetaQueueRow[]>([]);
  const [name, setName] = useState("");
  const [parent, setParent] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDel, setConfirmDel] = useState<number | null>(null);

  useEffect(() => {
    projectRoot().then(setRoot).catch(() => {});
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [s, c, q] = await Promise.all([metadataStats(), categoriesList(), metadataQueue()]);
      setStats(s);
      setCats(c.categories);
      setQueue(q.items);
    } catch (e) {
      setError(String(e));
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const scan = async () => {
    setBusy(true);
    setError(null);
    try {
      await metadataScan();
      await refresh();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const create = async () => {
    if (!name.trim()) return;
    try {
      await categoryCreate(name.trim(), parent ? Number(parent) : undefined);
      setName("");
      await refresh();
    } catch (e) {
      setError(String(e));
    }
  };

  const remove = async (id: number) => {
    if (confirmDel !== id) {
      setConfirmDel(id);
      return;
    }
    try {
      await categoryDelete(id);
      setConfirmDel(null);
      await refresh();
    } catch (e) {
      setError(String(e));
    }
  };

  const names = cats.map((c) => c.name);
  return (
    <div className="flex h-full min-h-0">
      <div className="flex w-80 shrink-0 flex-col border-r border-neutral-200 dark:border-[#26262e]">
        <div className="border-b border-neutral-200 px-4 py-3 dark:border-[#26262e]">
          <h2 className="text-sm font-semibold">Categories</h2>
          <p className="mt-0.5 text-[11px] text-neutral-500 dark:text-neutral-400">
            Top-level categories and subcategories.
          </p>
        </div>
        <div className="space-y-1 overflow-y-auto p-2">
          {cats.map((c) => (
            <div
              key={c.id}
              className={
                "group flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-xs hover:bg-neutral-50 dark:hover:bg-[#1c1c23] " +
                (c.parent ? "ml-4" : "")
              }
            >
              <FolderTree size={13} className="shrink-0 text-amber-500" />
              <span className="min-w-0 flex-1 truncate">{c.name}</span>
              <span className="text-[10px] text-neutral-400">{c.count}</span>
              <button
                onClick={() => remove(c.id)}
                onBlur={() => setConfirmDel((v) => (v === c.id ? null : v))}
                aria-label={`Delete ${c.name}`}
                className={
                  "rounded p-0.5 " +
                  (confirmDel === c.id
                    ? "text-red-600"
                    : "text-neutral-300 opacity-0 group-hover:opacity-100 dark:text-neutral-600")
                }
              >
                {confirmDel === c.id ? <span className="text-[10px]">!</span> : <Trash2 size={12} />}
              </button>
            </div>
          ))}
        </div>
        <div className="space-y-2 border-t border-neutral-200 p-3 dark:border-[#26262e]">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="New category"
            className="w-full rounded-lg border border-neutral-200 bg-white px-2 py-1.5 text-xs dark:border-[#26262e] dark:bg-[#16161b]"
          />
          <select
            value={parent}
            onChange={(e) => setParent(e.target.value)}
            className="w-full rounded-lg border border-neutral-200 bg-white px-2 py-1.5 text-xs dark:border-[#26262e] dark:bg-[#16161b]"
          >
            <option value="">Top level</option>
            {cats.filter((c) => !c.parent_id).map((c) => (
              <option key={c.id} value={c.id}>Inside {c.name}</option>
            ))}
          </select>
          <button
            onClick={create}
            disabled={!name.trim()}
            className="flex w-full items-center justify-center gap-1 rounded-lg bg-amber-500 px-2 py-1.5 text-xs font-medium text-black disabled:opacity-40 dark:bg-[#c9a227]"
          >
            <Plus size={12} /> Add category
          </button>
        </div>
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-start gap-3 px-6 pt-4">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold">Classification review</h2>
            <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
              Suggestions come from filename/title keywords. Manual edits always win and are
              recorded in history; unknown metadata stays empty.
            </p>
          </div>
          <button
            onClick={scan}
            disabled={busy}
            className="ml-auto flex items-center gap-1.5 rounded-lg border border-neutral-200 px-3 py-1.5 text-xs hover:bg-neutral-100 disabled:opacity-50 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
          >
            <ScanSearch size={13} /> {busy ? "Scanning…" : "Rescan metadata"}
          </button>
        </div>

        {error && (
          <div className="mx-6 mt-3 rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
            {error}
          </div>
        )}

        {stats && (
          <div className="grid grid-cols-3 gap-2 px-6 pt-3 md:grid-cols-6">
            {[
              ["Categories", stats.categories], ["Subcategories", stats.subcategories],
              ["Queue", stats.queue], ["Low confidence", stats.low_confidence],
              ["Uncategorized", stats.uncategorized], ["Manual", stats.manual],
            ].map(([l, v]) => (
              <div key={l} className="rounded-lg border border-neutral-200 bg-white p-2 dark:border-[#26262e] dark:bg-[#16161b]">
                <div className="text-[10px] text-neutral-500 dark:text-neutral-400">{l}</div>
                <div className="text-sm font-semibold">{v}</div>
              </div>
            ))}
          </div>
        )}

        <div className="mt-3 flex-1 overflow-y-auto px-6">
          <div className="overflow-hidden rounded-xl border border-neutral-200 bg-white dark:border-[#26262e] dark:bg-[#16161b]">
            {queue.map((row) => (
              <QueueRow
                key={row.wallpaper_id}
                row={row}
                cats={names}
                root={root}
                onSaved={refresh}
              />
            ))}
            {queue.length === 0 && (
              <div className="py-12 text-center text-xs text-neutral-500 dark:text-neutral-400">
                Review queue is empty{stats?.scanned ? "." : " — run a metadata scan."}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
