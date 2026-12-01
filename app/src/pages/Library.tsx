import { useCallback, useEffect, useRef, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import {
  ArrowUpDown,
  CheckSquare,
  FolderPlus,
  ImageOff,
  Images,
  LayoutGrid,
  List,
  Square,
  Star,
  X,
} from "lucide-react";
import {
  callWorker,
  collectionsAdd,
  collectionsList,
  favoritesSet,
  favoritesToggle,
  projectRoot,
  type CollectionSummary,
  type ItemDetail,
  type LibraryResult,
  type WallpaperRow,
} from "../lib/tauri";

const fmt = new Intl.NumberFormat();
const PAGE = 200;

const CATEGORIES = [
  "Nature", "Anime", "Dark", "Cars", "Abstract", "Gaming", "Fantasy", "Space",
  "Animals", "Cityscapes", "Portraits", "Quotes", "Technology", "Minimalist",
  "Uncategorized", "Sports", "Luxury", "Architecture",
];
const RESOLUTIONS = ["8K", "4K", "Full-HD", "Other-Resolutions"];
const ORIENTATIONS = ["Landscape", "Portrait", "Ultra-Wide"];
const SORTS = [
  ["name", "Sort: name"],
  ["pixels", "Sort: resolution"],
  ["kb", "Sort: file size"],
  ["cat", "Sort: category"],
] as const;

export interface LibraryPreset {
  collection: number;
  nonce: number;
}

const field =
  "rounded-lg border border-neutral-200 bg-white px-2.5 py-1.5 text-[13px] outline-none " +
  "focus:border-amber-500/60 dark:border-[#26262e] dark:bg-[#16161b]";

function kb(n: number) {
  return `${Math.round(n / 1024).toLocaleString()} KB`;
}

type ViewMode = "grid" | "list";
const VIEW_KEY = "library-view";

/** Thumbnail paths are stored root-relative ("Wallpapers/Previews/…"); file
 * paths are library-relative. Normalize both before handing to the asset
 * protocol so dev and installed builds resolve the same way. */
function fileUrl(root: string, rel: string) {
  const p = rel.startsWith("Wallpapers/") ? rel : `Wallpapers/${rel}`;
  return convertFileSrc(root ? `${root}/${p}` : p);
}

/** Thumbnail with lazy loading and a clean placeholder when the file is missing. */
function Thumb({
  src,
  alt,
  className,
  iconSize = 16,
}: {
  src: string;
  alt: string;
  className: string;
  iconSize?: number;
}) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [src]);
  if (!src || failed) {
    return (
      <div
        role="img"
        aria-label={`${alt} thumbnail unavailable`}
        className={
          "flex items-center justify-center bg-neutral-100 text-neutral-400 dark:bg-[#0a0a0c] dark:text-neutral-600 " +
          className
        }
      >
        <ImageOff size={iconSize} />
      </div>
    );
  }
  return (
    <img
      loading="lazy"
      decoding="async"
      src={src}
      alt={alt}
      className={className}
      onError={() => setFailed(true)}
    />
  );
}

/** Full-size lightbox: opens the original file (not the thumbnail). */
function Lightbox({
  item,
  root,
  onClose,
}: {
  item: WallpaperRow;
  root: string;
  onClose: () => void;
}) {
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Preview ${item.name}`}
      onClick={onClose}
      className="fixed inset-0 z-50 flex flex-col bg-black/85 p-6 backdrop-blur-sm"
    >
      <div
        className="flex items-start gap-3 text-white"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{item.name}</div>
          <div className="mt-0.5 text-[11px] text-white/60">
            {item.w} × {item.h} · {item.resolution} · {item.format} · {kb(item.bytes)}
          </div>
        </div>
        <button
          type="button"
          aria-label="Close preview"
          onClick={onClose}
          className="rounded p-1 hover:bg-white/10"
        >
          <X size={18} />
        </button>
      </div>
      <div
        className="mt-4 flex min-h-0 flex-1 items-center justify-center"
        onClick={(e) => e.stopPropagation()}
      >
        {failed ? (
          <div className="text-sm text-white/70">Could not load the full-size image.</div>
        ) : (
          <img
            src={fileUrl(root, item.file)}
            alt={item.title || item.name}
            onError={() => setFailed(true)}
            className="max-h-full max-w-full rounded-lg object-contain shadow-2xl"
          />
        )}
      </div>
    </div>
  );
}

function DetailPanel({
  item,
  root,
  collections,
  onClose,
  onFavorite,
  onAdd,
}: {
  item: ItemDetail;
  root: string;
  collections: CollectionSummary[];
  onClose: () => void;
  onFavorite: () => void;
  onAdd: (collectionId: number) => void;
}) {
  const rows: [string, string][] = [
    ["ID", item.id],
    ["File", item.file],
    ["Category", `${item.category} (${item.category_source})`],
    ["Dimensions", `${item.w} × ${item.h}`],
    ["Resolution tier", item.resolution],
    ["Orientation", item.orientation],
    ["Aspect ratio", item.aspect_label || String(item.aspect)],
    ["Format", item.format],
    ["File size", kb(item.bytes)],
    ["Status", item.status],
    ["Device folder", item.device],
    ["Tags", item.tags || "—"],
    ["Title", item.title || "—"],
    ["Source", item.source || "—"],
  ];

  return (
    <div className="flex h-full w-96 shrink-0 flex-col border-l border-neutral-200 bg-white dark:border-[#26262e] dark:bg-[#131317]">
      <div className="flex items-center gap-1 border-b border-neutral-200 px-4 py-3 dark:border-[#26262e]">
        <h2 className="min-w-0 flex-1 truncate text-[13px] font-semibold">{item.name}</h2>
        <button
          onClick={onFavorite}
          aria-label={item.favorite ? "Remove favorite" : "Add favorite"}
          className={
            "rounded p-1 hover:bg-neutral-100 dark:hover:bg-[#1c1c23] " +
            (item.favorite ? "text-amber-500" : "text-neutral-400")
          }
        >
          <Star size={15} fill={item.favorite ? "currentColor" : "none"} />
        </button>
        <button
          onClick={onClose}
          aria-label="Close details"
          className="rounded p-1 hover:bg-neutral-100 dark:hover:bg-[#1c1c23]"
        >
          <X size={15} />
        </button>
      </div>

      <div className="border-b border-neutral-200 bg-black/40 p-2 dark:border-[#26262e]">
        <img
          src={fileUrl(root, item.file)}
          alt={item.title || item.name}
          className="mx-auto max-h-64 w-auto object-contain"
        />
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {item.pin && (
          <a
            href={item.pin}
            target="_blank"
            rel="noreferrer"
            className="mb-3 block rounded-lg bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:bg-[#c9a227]/10 dark:text-[#e3bd4d]"
          >
            Open source pin ↗
          </a>
        )}
        <div className="space-y-1">
          {rows.map(([k, v]) => (
            <div
              key={k}
              className="flex justify-between gap-3 border-b border-neutral-100 py-1.5 text-xs dark:border-[#1f1f26]"
            >
              <span className="text-neutral-500 dark:text-neutral-400">{k}</span>
              <span className="break-all text-right">{v}</span>
            </div>
          ))}
        </div>

        <div className="mt-4 text-xs font-medium text-neutral-500 dark:text-neutral-400">
          Collections
        </div>
        <div className="mt-1 flex flex-wrap gap-1">
          {item.collections.length === 0 && (
            <span className="text-xs text-neutral-400">Not in a collection yet</span>
          )}
          {item.collections.map((c) => (
            <span
              key={c.id}
              className="rounded-full border border-neutral-200 px-2 py-0.5 text-[11px] dark:border-[#3d3520] dark:text-[#e3bd4d]"
            >
              {c.name}
            </span>
          ))}
        </div>
        {collections.length > 0 && (
          <select
            value=""
            onChange={(e) => {
              const id = Number(e.target.value);
              if (id) onAdd(id);
              e.currentTarget.value = "";
            }}
            className={field + " mt-2 w-full text-xs"}
          >
            <option value="">Add to collection…</option>
            {collections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.count})
              </option>
            ))}
          </select>
        )}

        {(item.derivatives.length > 0 || item.originals.length > 0) && (
          <div className="mt-4 text-xs font-medium text-neutral-500 dark:text-neutral-400">
            Relationships
          </div>
        )}
        {[...item.originals, ...item.derivatives].map((d) => (
          <div
            key={d.id}
            className="mt-2 flex items-center gap-2 rounded-lg border border-neutral-200 p-2 text-xs dark:border-[#26262e]"
          >
            <Thumb
              src={fileUrl(root, d.thumb)}
              alt={d.name}
              iconSize={14}
              className="h-9 w-14 shrink-0 rounded object-cover"
            />
            <div className="min-w-0">
              <div className="truncate">{d.name}</div>
              <div className="text-neutral-500 dark:text-neutral-400">
                {d.status === "Converted" ? "landscape derivative" : "original"} · {d.resolution}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function Library({ preset }: { preset?: LibraryPreset }) {
  const [root, setRoot] = useState("");
  const [rows, setRows] = useState<WallpaperRow[]>([]);
  const [total, setTotal] = useState(0);
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [status, setStatus] = useState("");
  const [res, setRes] = useState("");
  const [orient, setOrient] = useState("");
  const [sort, setSort] = useState("name");
  const [order, setOrder] = useState("asc");
  const [favoriteOnly, setFavoriteOnly] = useState(false);
  const [collectionId, setCollectionId] = useState(0);
  const [collections, setCollections] = useState<CollectionSummary[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [detail, setDetail] = useState<ItemDetail | null>(null);
  const [preview, setPreview] = useState<WallpaperRow | null>(null);
  const [view, setView] = useState<ViewMode>(() =>
    localStorage.getItem(VIEW_KEY) === "list" ? "list" : "grid",
  );

  useEffect(() => {
    localStorage.setItem(VIEW_KEY, view);
  }, [view]);
  const qRef = useRef(q);
  qRef.current = q;
  const anchor = useRef<number | null>(null);

  useEffect(() => {
    projectRoot().then(setRoot).catch(() => {});
  }, []);

  const refreshCollections = useCallback(async () => {
    try {
      const r = await collectionsList();
      setCollections(r.collections ?? []);
    } catch {
      setCollections([]);
    }
  }, []);

  useEffect(() => {
    refreshCollections();
  }, [refreshCollections]);

  useEffect(() => {
    if (preset) {
      setCollectionId(preset.collection);
      setFavoriteOnly(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preset?.nonce]);

  useEffect(() => {
    if (!flash) return;
    const t = setTimeout(() => setFlash(null), 2600);
    return () => clearTimeout(t);
  }, [flash]);

  const load = useCallback(
    async (nextOffset: number, replace: boolean) => {
      setBusy(true);
      setError(null);
      try {
        const out = await callWorker<LibraryResult>("library_query", {
          q: qRef.current || undefined,
          category: cat || undefined,
          status: status || undefined,
          resolution: res || undefined,
          orientation: orient || undefined,
          favorite: favoriteOnly || undefined,
          collection_id: collectionId || undefined,
          sort,
          order,
          limit: PAGE,
          offset: nextOffset,
        });
        setRows((prev) => (replace ? out.items : [...prev, ...out.items]));
        setTotal(out.total);
        setOffset(nextOffset);
      } catch (e) {
        setError(String(e));
      } finally {
        setBusy(false);
      }
    },
    [cat, status, res, orient, favoriteOnly, collectionId, sort, order],
  );

  useEffect(() => {
    setSelected(new Set());
    anchor.current = null;
    const t = setTimeout(() => load(0, true), q ? 300 : 0);
    return () => clearTimeout(t);
  }, [q, load]);

  const openDetail = async (row: WallpaperRow) => {
    try {
      setDetail(await callWorker<ItemDetail>("library_item", { id: row.id }));
    } catch (e) {
      setError(String(e));
    }
  };

  const toggleSelect = (id: string, index: number, range: boolean) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (range && anchor.current !== null) {
        const [a, b] = [anchor.current, index].sort((x, y) => x - y);
        for (const r of rows.slice(a, b + 1)) next.add(r.id);
      } else if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
    anchor.current = index;
  };

  const toggleFavorite = async (it: WallpaperRow) => {
    try {
      const out = await favoritesToggle(it.id);
      setRows((prev) =>
        prev.map((x) => (x.id === it.id ? { ...x, favorite: out.favorite ? 1 : 0 } : x)),
      );
      if (detail?.id === it.id) setDetail({ ...detail, favorite: out.favorite ? 1 : 0 });
      if (favoriteOnly && !out.favorite) {
        setRows((prev) => prev.filter((x) => x.id !== it.id));
        setTotal((n) => Math.max(0, n - 1));
      }
    } catch (e) {
      setError(String(e));
    }
  };

  const favoriteSelected = async () => {
    try {
      const ids = [...selected];
      await favoritesSet(ids, true);
      setRows((prev) => prev.map((x) => (ids.includes(x.id) ? { ...x, favorite: 1 } : x)));
      setFlash(`${ids.length} added to favorites`);
      setSelected(new Set());
    } catch (e) {
      setError(String(e));
    }
  };

  const addSelectedTo = async (id: number) => {
    if (!id) return;
    try {
      const out = await collectionsAdd(id, [...selected]);
      const name = collections.find((c) => c.id === id)?.name ?? "collection";
      setFlash(`${out.added} added to ${name}`);
      setSelected(new Set());
      refreshCollections();
    } catch (e) {
      setError(String(e));
    }
  };

  const addDetailTo = async (id: number) => {
    if (!detail) return;
    try {
      await collectionsAdd(id, [detail.id]);
      const name = collections.find((c) => c.id === id)?.name ?? "collection";
      if (!detail.collections.some((c) => c.id === id)) {
        setDetail({ ...detail, collections: [...detail.collections, { id, name }] });
      }
      setFlash(`Added to ${name}`);
      refreshCollections();
    } catch (e) {
      setError(String(e));
    }
  };

  const thumbSrc = (it: WallpaperRow) => fileUrl(root, it.thumb);

  return (
    <div className="relative flex h-full min-h-0">
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-2 px-6 pt-4">
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search filename, title, category, tags…"
            className={field + " w-64"}
          />
          <select value={cat} onChange={(e) => setCat(e.target.value)} className={field}>
            <option value="">All categories</option>
            {CATEGORIES.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
          <select value={status} onChange={(e) => setStatus(e.target.value)} className={field}>
            <option value="">Original + converted</option>
            <option value="Original">Originals only</option>
            <option value="Converted">Converted only</option>
          </select>
          <select value={res} onChange={(e) => setRes(e.target.value)} className={field}>
            <option value="">All resolutions</option>
            {RESOLUTIONS.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
          <select value={orient} onChange={(e) => setOrient(e.target.value)} className={field}>
            <option value="">All orientations</option>
            {ORIENTATIONS.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
          <select
            value={collectionId}
            onChange={(e) => setCollectionId(Number(e.target.value))}
            className={field}
          >
            <option value={0}>All collections</option>
            {collections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.count})
              </option>
            ))}
          </select>
          <select value={sort} onChange={(e) => setSort(e.target.value)} className={field}>
            {SORTS.map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
          <button
            onClick={() => setOrder((o) => (o === "asc" ? "desc" : "asc"))}
            title={order === "asc" ? "Ascending" : "Descending"}
            aria-label="Toggle sort direction"
            className={field + " px-2"}
          >
            <ArrowUpDown size={14} />
          </button>
          <button
            onClick={() => setFavoriteOnly((v) => !v)}
            aria-label="Show favorites only"
            className={
              "flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[13px] " +
              (favoriteOnly
                ? "border-amber-500/60 bg-amber-500/10 text-amber-700 dark:text-[#e3bd4d]"
                : "border-neutral-200 dark:border-[#26262e]")
            }
          >
            <Star size={14} fill={favoriteOnly ? "currentColor" : "none"} /> Favorites
          </button>
          <div
            role="group"
            aria-label="View mode"
            className="flex items-center overflow-hidden rounded-lg border border-neutral-200 dark:border-[#26262e]"
          >
            <button
              type="button"
              aria-label="Grid view"
              aria-pressed={view === "grid"}
              title="Grid view"
              onClick={() => setView("grid")}
              className={
                "px-2 py-1.5 " +
                (view === "grid"
                  ? "bg-amber-500/15 text-amber-600 dark:text-[#e3bd4d]"
                  : "hover:bg-neutral-100 dark:hover:bg-[#1c1c23]")
              }
            >
              <LayoutGrid size={14} />
            </button>
            <button
              type="button"
              aria-label="List view"
              aria-pressed={view === "list"}
              title="List view"
              onClick={() => setView("list")}
              className={
                "px-2 py-1.5 " +
                (view === "list"
                  ? "bg-amber-500/15 text-amber-600 dark:text-[#e3bd4d]"
                  : "hover:bg-neutral-100 dark:hover:bg-[#1c1c23]")
              }
            >
              <List size={14} />
            </button>
          </div>
          <span className="ml-auto text-xs text-neutral-500 dark:text-neutral-400">
            {fmt.format(total)} wallpapers{busy ? " · loading…" : ""}
          </span>
        </div>

        {selected.size > 0 && (
          <div className="mx-6 mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/5 px-3 py-2 text-xs">
            <span className="font-medium">{selected.size} selected</span>
            <button
              onClick={favoriteSelected}
              className="flex items-center gap-1 rounded-md border border-neutral-200 px-2 py-1 hover:bg-white dark:border-[#3d3520] dark:hover:bg-[#1c1c23]"
            >
              <Star size={13} /> Favorite
            </button>
            <span className="flex items-center gap-1">
              <FolderPlus size={13} />
              <select
                value=""
                onChange={(e) => addSelectedTo(Number(e.target.value))}
                className={field + " py-1 text-xs"}
              >
                <option value="">Add to collection…</option>
                {collections.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.count})
                  </option>
                ))}
              </select>
            </span>
            {collections.length === 0 && (
              <span className="text-neutral-500 dark:text-neutral-400">
                Create a collection in the Collections tab first.
              </span>
            )}
            <button
              onClick={() => setSelected(new Set())}
              className="ml-auto flex items-center gap-1 rounded-md border border-neutral-200 px-2 py-1 dark:border-[#3d3520]"
            >
              <X size={13} /> Clear
            </button>
          </div>
        )}

        {error && (
          <div className="mx-6 mt-3 rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
            {error}
          </div>
        )}

        {view === "grid" ? (
        <div className="grid flex-1 auto-rows-max grid-cols-4 gap-3 overflow-y-auto p-6 pt-4 md:grid-cols-6 xl:grid-cols-8 [grid-auto-rows:max-content]">
          {rows.map((it, idx) => {
            const isSel = selected.has(it.id);
            return (
              <div
                key={it.id}
                role="button"
                tabIndex={0}
                data-testid={`card-${it.id}`}
                onClick={(e) => {
                  if (e.ctrlKey || e.metaKey) toggleSelect(it.id, idx, false);
                  else openDetail(it);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") openDetail(it);
                }}
                className={
                  "group relative cursor-pointer overflow-hidden rounded-xl border bg-white text-left transition-colors dark:bg-[#16161b] " +
                  (isSel
                    ? "border-amber-500 ring-2 ring-amber-500/30"
                    : "border-neutral-200 hover:border-amber-500/50 dark:border-[#26262e]")
                }
              >
                <button
                  type="button"
                  aria-label={isSel ? "Deselect" : "Select"}
                  onClick={(e) => {
                    e.stopPropagation();
                    toggleSelect(it.id, idx, e.shiftKey);
                  }}
                  className={
                    "absolute left-1.5 top-1.5 z-10 rounded-md bg-black/50 p-0.5 text-white " +
                    (isSel ? "opacity-100" : "opacity-0 group-hover:opacity-100")
                  }
                >
                  {isSel ? <CheckSquare size={16} /> : <Square size={16} />}
                </button>
                <button
                  type="button"
                  aria-label={it.favorite ? "Remove favorite" : "Add favorite"}
                  onClick={(e) => {
                    e.stopPropagation();
                    toggleFavorite(it);
                  }}
                  className={
                    "absolute right-1.5 top-1.5 z-10 rounded-md bg-black/50 p-1 " +
                    (it.favorite
                      ? "text-amber-400"
                      : "text-white/80 opacity-0 group-hover:opacity-100")
                  }
                >
                  <Star size={14} fill={it.favorite ? "currentColor" : "none"} />
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setPreview(it);
                  }}
                  aria-label={`Preview ${it.name}`}
                  className="block w-full cursor-zoom-in"
                >
                  <div className="aspect-[4/3] overflow-hidden bg-neutral-100 dark:bg-[#0a0a0c]">
                    <Thumb
                      src={thumbSrc(it)}
                      alt={it.name}
                      className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-[1.03]"
                    />
                  </div>
                </button>
                <div className="p-2">
                  <div className="truncate text-[11px]" title={it.name}>
                    {it.name}
                  </div>
                  <div className="mt-1 flex items-center gap-1 text-[10px] text-neutral-500 dark:text-neutral-400">
                    <span className="rounded-full border border-neutral-200 px-1.5 dark:border-[#3d3520] dark:text-[#e3bd4d]">
                      {it.resolution}
                    </span>
                    <span>{it.category}</span>
                    {it.status === "Converted" && (
                      <span className="rounded-full border border-emerald-500/40 px-1.5 text-emerald-600 dark:text-emerald-400">
                        conv
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
          {rows.length === 0 && !busy && (
            <div className="col-span-full flex flex-col items-center gap-2 py-16 text-sm text-neutral-500 dark:text-neutral-400">
              <Images size={28} />
              No wallpapers match these filters.
            </div>
          )}
        </div>
        ) : (
        <div className="flex-1 overflow-y-auto px-6 pb-2 pt-4">
          <div className="overflow-hidden rounded-xl border border-neutral-200 dark:border-[#26262e]">
            <div className="grid grid-cols-[32px_52px_minmax(0,1fr)_96px_96px_112px_56px_76px_32px] items-center gap-2 border-b border-neutral-200 bg-neutral-50 px-3 py-2 text-[11px] font-medium text-neutral-500 dark:border-[#26262e] dark:bg-[#16161b] dark:text-neutral-400">
              <span />
              <span>Thumb</span>
              <span>Filename</span>
              <span>Category</span>
              <span>Resolution</span>
              <span>Dimensions</span>
              <span>Format</span>
              <span className="text-right">Size</span>
              <span />
            </div>
            {rows.map((it, idx) => {
              const isSel = selected.has(it.id);
              return (
                <div
                  key={it.id}
                  role="button"
                  tabIndex={0}
                  data-testid={`card-${it.id}`}
                  onClick={(e) => {
                    if (e.ctrlKey || e.metaKey) toggleSelect(it.id, idx, false);
                    else openDetail(it);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") openDetail(it);
                  }}
                  className={
                    "group grid grid-cols-[32px_52px_minmax(0,1fr)_96px_96px_112px_56px_76px_32px] items-center gap-2 border-b border-neutral-100 px-3 py-1.5 text-xs last:border-0 hover:bg-neutral-50 dark:border-[#1f1f26] dark:hover:bg-[#1c1c23] " +
                    (isSel ? "bg-amber-500/5" : "")
                  }
                >
                  <button
                    type="button"
                    aria-label={isSel ? "Deselect" : "Select"}
                    onClick={(e) => {
                      e.stopPropagation();
                      toggleSelect(it.id, idx, e.shiftKey);
                    }}
                    className="text-neutral-400 hover:text-amber-600"
                  >
                    {isSel ? <CheckSquare size={16} /> : <Square size={16} />}
                  </button>
                  <button
                    type="button"
                    aria-label={`Preview ${it.name}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      setPreview(it);
                    }}
                    className="h-9 w-12 cursor-zoom-in overflow-hidden rounded"
                  >
                    <Thumb
                      src={thumbSrc(it)}
                      alt={it.name}
                      iconSize={14}
                      className="h-full w-full object-cover"
                    />
                  </button>
                  <div className="truncate" title={it.name}>
                    {it.name}
                  </div>
                  <span className="truncate" title={it.category}>
                    {it.category}
                  </span>
                  <span>
                    <span className="rounded-full border border-neutral-200 px-1.5 dark:border-[#3d3520] dark:text-[#e3bd4d]">
                      {it.resolution}
                    </span>
                  </span>
                  <span className="whitespace-nowrap">
                    {it.w} × {it.h}
                  </span>
                  <span>{it.format}</span>
                  <span className="text-right">{kb(it.bytes)}</span>
                  <button
                    type="button"
                    aria-label={it.favorite ? "Remove favorite" : "Add favorite"}
                    onClick={(e) => {
                      e.stopPropagation();
                      toggleFavorite(it);
                    }}
                    className={
                      "rounded p-1 " +
                      (it.favorite
                        ? "text-amber-500"
                        : "text-neutral-300 opacity-0 group-hover:opacity-100 dark:text-neutral-600")
                    }
                  >
                    <Star size={14} fill={it.favorite ? "currentColor" : "none"} />
                  </button>
                </div>
              );
            })}
            {rows.length === 0 && !busy && (
              <div className="flex flex-col items-center gap-2 py-16 text-sm text-neutral-500 dark:text-neutral-400">
                <Images size={28} />
                No wallpapers match these filters.
              </div>
            )}
          </div>
        </div>
        )}

        {rows.length < total && (
          <div className="pb-4 text-center">
            <button
              onClick={() => load(offset + PAGE, false)}
              disabled={busy}
              className="rounded-lg border border-neutral-200 px-4 py-1.5 text-xs hover:bg-neutral-100 disabled:opacity-50 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
            >
              Load {Math.min(PAGE, total - rows.length)} more of {fmt.format(total)}
            </button>
          </div>
        )}
      </div>

      {detail && (
        <DetailPanel
          item={detail}
          root={root}
          collections={collections}
          onClose={() => setDetail(null)}
          onFavorite={() => toggleFavorite(detail)}
          onAdd={addDetailTo}
        />
      )}

      {preview && (
        <Lightbox item={preview} root={root} onClose={() => setPreview(null)} />
      )}

      {flash && (
        <div className="pointer-events-none absolute bottom-4 left-1/2 z-20 -translate-x-1/2 rounded-lg bg-neutral-900 px-3 py-1.5 text-xs text-white shadow-lg dark:bg-[#c9a227] dark:text-black">
          {flash}
        </div>
      )}
    </div>
  );
}
