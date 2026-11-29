import { useCallback, useEffect, useRef, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { X } from "lucide-react";
import { callWorker, projectRoot, type ItemDetail, type LibraryResult, type WallpaperRow } from "../lib/tauri";

const fmt = new Intl.NumberFormat();
const PAGE = 200;

function kb(n: number) {
  return `${Math.round(n / 1024).toLocaleString()} KB`;
}

function DetailPanel({ item, onClose }: { item: ItemDetail; onClose: () => void }) {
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
    <div className="flex h-full w-80 shrink-0 flex-col border-l border-neutral-200 bg-white dark:border-[#26262e] dark:bg-[#131317]">
      <div className="flex items-center justify-between border-b border-neutral-200 px-4 py-3 dark:border-[#26262e]">
        <h2 className="truncate text-[13px] font-semibold">{item.name}</h2>
        <button onClick={onClose} aria-label="Close details" className="rounded p-1 hover:bg-neutral-100 dark:hover:bg-[#1c1c23]">
          <X size={15} />
        </button>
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
            <div key={k} className="flex justify-between gap-3 border-b border-neutral-100 py-1.5 text-xs dark:border-[#1f1f26]">
              <span className="text-neutral-500 dark:text-neutral-400">{k}</span>
              <span className="break-all text-right">{v}</span>
            </div>
          ))}
        </div>
        {(item.derivatives.length > 0 || item.originals.length > 0) && (
          <div className="mt-4 text-xs font-medium text-neutral-500 dark:text-neutral-400">
            Relationships
          </div>
        )}
        {[...item.originals, ...item.derivatives].map((d) => (
          <div key={d.id} className="mt-2 flex items-center gap-2 rounded-lg border border-neutral-200 p-2 text-xs dark:border-[#26262e]">
            <img src={convertFileSrc(`${d.thumb}`)} alt="" className="h-9 w-14 rounded object-cover" />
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

export default function Library() {
  const [root, setRoot] = useState("");
  const [rows, setRows] = useState<WallpaperRow[]>([]);
  const [total, setTotal] = useState(0);
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sel, setSel] = useState<ItemDetail | null>(null);
  const qRef = useRef(q);
  qRef.current = q;

  useEffect(() => {
    projectRoot().then(setRoot).catch(() => {});
  }, []);

  const load = useCallback(
    async (nextOffset: number, replace: boolean) => {
      setBusy(true);
      setError(null);
      try {
        const res = await callWorker<LibraryResult>("library_query", {
          q: qRef.current || undefined,
          category: cat || undefined,
          status: status || undefined,
          sort: "name",
          limit: PAGE,
          offset: nextOffset,
        });
        setRows((prev) => (replace ? res.items : [...prev, ...res.items]));
        setTotal(res.total);
        setOffset(nextOffset);
      } catch (e) {
        setError(String(e));
      } finally {
        setBusy(false);
      }
    },
    [cat, status],
  );

  useEffect(() => {
    const t = setTimeout(() => load(0, true), q ? 300 : 0);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, cat, status]);

  const openDetail = async (row: WallpaperRow) => {
    try {
      setSel(await callWorker<ItemDetail>("library_item", { id: row.id }));
    } catch (e) {
      setError(String(e));
    }
  };

  const thumbSrc = (it: WallpaperRow) =>
    convertFileSrc(root ? `${root}/${it.thumb}` : it.thumb);

  return (
    <div className="flex h-full min-h-0">
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-2 px-6 pt-4">
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search filename, title, category, tags…"
            className="w-72 rounded-lg border border-neutral-200 bg-white px-3 py-1.5 text-[13px] outline-none focus:border-amber-500/60 dark:border-[#26262e] dark:bg-[#16161b]"
          />
          <select
            value={cat}
            onChange={(e) => setCat(e.target.value)}
            className="rounded-lg border border-neutral-200 bg-white px-2.5 py-1.5 text-[13px] outline-none dark:border-[#26262e] dark:bg-[#16161b]"
          >
            <option value="">All categories</option>
            <option>Nature</option><option>Anime</option><option>Dark</option><option>Cars</option>
            <option>Abstract</option><option>Gaming</option><option>Fantasy</option><option>Space</option>
            <option>Animals</option><option>Cityscapes</option><option>Portraits</option><option>Quotes</option>
            <option>Technology</option><option>Minimalist</option><option>Uncategorized</option>
            <option>Sports</option><option>Luxury</option><option>Architecture</option>
          </select>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="rounded-lg border border-neutral-200 bg-white px-2.5 py-1.5 text-[13px] outline-none dark:border-[#26262e] dark:bg-[#16161b]"
          >
            <option value="">Original + converted</option>
            <option value="Original">Originals only</option>
            <option value="Converted">Converted only</option>
          </select>
          <span className="ml-auto text-xs text-neutral-500 dark:text-neutral-400">
            {fmt.format(total)} wallpapers{busy ? " · loading…" : ""}
          </span>
        </div>

        {error && (
          <div className="mx-6 mt-3 rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
            {error}
          </div>
        )}

        <div className="grid flex-1 grid-cols-4 gap-3 overflow-y-auto p-6 pt-4 md:grid-cols-6 xl:grid-cols-8">
          {rows.map((it) => (
            <button
              key={it.id}
              onClick={() => openDetail(it)}
              data-testid={`card-${it.id}`}
              className="group overflow-hidden rounded-xl border border-neutral-200 bg-white text-left transition-colors hover:border-amber-500/50 dark:border-[#26262e] dark:bg-[#16161b]"
            >
              <div className="aspect-[4/3] bg-neutral-100 dark:bg-[#0a0a0c]">
                <img
                  loading="lazy"
                  src={thumbSrc(it)}
                  alt=""
                  className="h-full w-full object-cover"
                />
              </div>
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
            </button>
          ))}
        </div>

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

      {sel && <DetailPanel item={sel} onClose={() => setSel(null)} />}
    </div>
  );
}
