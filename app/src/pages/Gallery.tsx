import { useEffect, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { ArrowLeft, ArrowRight, Columns2, Download, Pencil, Shuffle, Sparkles, X } from "lucide-react";
import {
  callWorker,
  devicePreview,
  deviceProfiles,
  galleryExport,
  galleryRandom,
  gallerySimilar,
  projectRoot,
  type DeviceProfile,
  type GalleryItem,
  type LibraryResult,
} from "../lib/tauri";

const sel =
  "rounded-lg border border-neutral-200 bg-white px-2.5 py-1.5 text-xs dark:border-[#26262e] dark:bg-[#16161b]";
const CATS = ["", "Nature", "Anime", "Dark", "Cars", "Abstract", "Gaming", "Fantasy", "Space",
  "Animals", "Cityscapes", "Portraits", "Quotes", "Technology", "Minimalist", "Sports", "Luxury", "Architecture"];

export default function Gallery({ onEdit }: { onEdit: (id: string) => void }) {
  const [root, setRoot] = useState("");
  const [items, setItems] = useState<GalleryItem[]>([]);
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [res, setRes] = useState("");
  const [mode, setMode] = useState("browse");
  const [viewer, setViewer] = useState<number | null>(null);
  const [profiles, setProfiles] = useState<DeviceProfile[]>([]);
  const [profileId, setProfileId] = useState(0);
  const [devicePreviewPath, setDevicePreviewPath] = useState<string | null>(null);
  const [compareA, setCompareA] = useState<GalleryItem | null>(null);
  const [compareB, setCompareB] = useState<GalleryItem | null>(null);
  const [picking, setPicking] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { projectRoot().then(setRoot).catch(() => {}); }, []);
  useEffect(() => {
    deviceProfiles().then((r) => { setProfiles(r.profiles); setProfileId(r.profiles[0]?.id ?? 0); }).catch(() => {});
  }, []);
  useEffect(() => {
    if (!flash) return;
    const t = setTimeout(() => setFlash(null), 3000);
    return () => clearTimeout(t);
  }, [flash]);

  const toItem = (r: LibraryResult["items"][number]): GalleryItem => ({
    id: r.id, name: r.name, thumb: r.thumb, file: r.file, w: r.w, h: r.h,
    category: r.category, resolution: r.resolution,
  });

  useEffect(() => {
    if (mode !== "browse") return;
    const t = setTimeout(async () => {
      try {
        const out = await callWorker<LibraryResult>("library_query", {
          q: q || undefined, category: cat || undefined, resolution: res || undefined, limit: 300,
        });
        setItems(out.items.map(toItem));
      } catch (e) { setError(String(e)); }
    }, q ? 250 : 0);
    return () => clearTimeout(t);
  }, [q, cat, res, mode]);

  useEffect(() => {
    if (viewer === null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setViewer(null); setDevicePreviewPath(null); }
      if (e.key === "ArrowLeft") setViewer((v) => (v === null ? v : Math.max(0, v - 1)));
      if (e.key === "ArrowRight") setViewer((v) => (v === null ? v : Math.min(items.length - 1, v + 1)));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [viewer, items.length]);

  const random = async () => {
    try {
      setMode("random");
      setItems((await galleryRandom(36, { category: cat || undefined })).items);
    } catch (e) { setError(String(e)); }
  };

  const similar = async () => {
    const idx = viewer;
    if (idx === null) return;
    try {
      setMode("similar");
      const out = await gallerySimilar(items[idx].id, 36);
      setItems(out.items);
      setViewer(0);
    } catch (e) { setError(String(e)); }
  };

  const exportOriginal = async () => {
    const idx = viewer;
    if (idx === null) return;
    try {
      const out = await galleryExport(items[idx].id);
      setFlash(`Exported to ${out.path}`);
    } catch (e) { setError(String(e)); }
  };

  const previewOnDevice = async () => {
    const idx = viewer;
    if (idx === null || !profileId) return;
    try {
      setDevicePreviewPath((await devicePreview(profileId, items[idx].id)).path);
    } catch (e) { setError(String(e)); }
  };

  const onCard = (it: GalleryItem, index: number) => {
    if (picking && compareA) {
      setCompareB(it);
      setPicking(false);
      return;
    }
    setViewer(index);
  };

  const current = viewer !== null ? items[viewer] : null;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-wrap items-center gap-2 px-6 pt-4">
        <input value={q} onChange={(e) => { setQ(e.target.value); setMode("browse"); }} placeholder="Search…" className={sel + " w-56"} />
        <select value={cat} onChange={(e) => { setCat(e.target.value); setMode("browse"); }} className={sel}>
          {CATS.map((c) => <option key={c} value={c}>{c || "All categories"}</option>)}
        </select>
        <select value={res} onChange={(e) => { setRes(e.target.value); setMode("browse"); }} className={sel}>
          <option value="">All resolutions</option>
          {["8K", "4K", "Full-HD", "Other-Resolutions"].map((r) => <option key={r}>{r}</option>)}
        </select>
        <button onClick={random} className="flex items-center gap-1 rounded-lg border border-neutral-200 px-2 py-1.5 text-xs dark:border-[#26262e]">
          <Shuffle size={12} /> Random
        </button>
        {mode !== "browse" && (
          <button onClick={() => setMode("browse")} className="text-xs text-amber-600 dark:text-[#e3bd4d]">back to browse</button>
        )}
        {picking && <span className="text-xs text-amber-600 dark:text-[#e3bd4d]">Pick a second image to compare…</span>}
        <span className="ml-auto text-xs text-neutral-500">{items.length} images{flash ? ` · ${flash}` : ""}</span>
      </div>
      {error && <div className="mx-6 mt-2 rounded bg-red-50 px-2 py-1 text-xs text-red-700 dark:bg-red-500/10 dark:text-red-300">{error}</div>}

      <div className="grid flex-1 grid-cols-3 gap-2 overflow-y-auto p-6 md:grid-cols-5 xl:grid-cols-7">
        {items.map((it, index) => (
          <button key={it.id} onClick={() => onCard(it, index)}
            className="group relative overflow-hidden rounded-lg border border-neutral-200 bg-white text-left dark:border-[#26262e] dark:bg-[#16161b]">
            <img loading="lazy" src={convertFileSrc(root ? `${root}/${it.thumb}` : it.thumb)} alt="" className="aspect-[4/3] w-full object-cover" />
            <div className="p-1.5">
              <div className="truncate text-[10px]">{it.name}</div>
              <div className="flex gap-1 text-[9px] text-neutral-500 dark:text-neutral-400">
                <span>{it.resolution}</span><span>·</span><span>{it.w}×{it.h}</span>
                {it.similarity !== undefined && <span className="ml-auto text-amber-600">{it.similarity}%</span>}
              </div>
            </div>
          </button>
        ))}
        {items.length === 0 && <div className="col-span-full py-16 text-center text-sm text-neutral-500">No images.</div>}
      </div>

      {current && (
        <div className="fixed inset-0 z-30 flex flex-col bg-black/95" onClick={() => { setViewer(null); setDevicePreviewPath(null); }}>
          <div className="flex items-center gap-2 p-3 text-xs text-white/70">
            <span className="truncate">{current.name} · {current.w}×{current.h}</span>
            <span className="ml-auto flex flex-wrap items-center gap-1" onClick={(e) => e.stopPropagation()}>
              <button onClick={exportOriginal} className="flex items-center gap-1 rounded border border-white/20 px-2 py-1"><Download size={11} /> Download</button>
              <button onClick={() => { setCompareA(current); setViewer(null); setPicking(true); }} className="flex items-center gap-1 rounded border border-white/20 px-2 py-1"><Columns2 size={11} /> Compare</button>
              <button onClick={() => onEdit(current.id)} className="flex items-center gap-1 rounded border border-white/20 px-2 py-1"><Pencil size={11} /> Edit</button>
              <button onClick={similar} className="flex items-center gap-1 rounded border border-white/20 px-2 py-1"><Sparkles size={11} /> Similar</button>
              {profiles.length > 0 && (
                <>
                  <select value={profileId} onChange={(e) => setProfileId(Number(e.target.value))}
                    className="rounded border border-white/20 bg-black/40 px-1 py-1 text-[11px] text-white">
                    {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                  <button onClick={previewOnDevice} className="rounded border border-white/20 px-2 py-1">Device preview</button>
                </>
              )}
              <button onClick={() => { setViewer(null); setDevicePreviewPath(null); }} aria-label="Close viewer" className="rounded border border-white/20 p-1"><X size={12} /></button>
            </span>
          </div>
          <div className="flex min-h-0 flex-1 items-center justify-center gap-4 px-8 pb-6" onClick={(e) => e.stopPropagation()}>
            <button onClick={() => setViewer((v) => Math.max(0, (v ?? 0) - 1))} disabled={viewer === 0} className="text-white/60 disabled:opacity-20"><ArrowLeft size={28} /></button>
            <img src={convertFileSrc(root ? `${root}/Wallpapers/${current.file}` : `Wallpapers/${current.file}`)}
              alt="" className="max-h-full max-w-full object-contain" />
            <button onClick={() => setViewer((v) => Math.min(items.length - 1, (v ?? 0) + 1))} disabled={viewer === items.length - 1} className="text-white/60 disabled:opacity-20"><ArrowRight size={28} /></button>
          </div>
          {devicePreviewPath && (
            <div className="absolute inset-0 flex items-center justify-center bg-black/80" onClick={(e) => { e.stopPropagation(); setDevicePreviewPath(null); }}>
              <img src={convertFileSrc(`${root}/${devicePreviewPath}`)} alt="device preview" className="max-h-[80vh] max-w-[90vw] rounded-lg" />
            </div>
          )}
        </div>
      )}

      {compareA && compareB && (
        <div className="fixed inset-0 z-40 flex flex-col bg-black/95 p-6" onClick={() => { setCompareA(null); setCompareB(null); }}>
          <div className="flex items-center justify-between text-xs text-white/70">
            <span>{compareA.name} ↔ {compareB.name}</span>
            <button aria-label="Close compare"><X size={16} /></button>
          </div>
          <div className="flex min-h-0 flex-1 gap-3 pt-3">
            {[compareA, compareB].map((it, i) => (
              <div key={i} className="flex min-w-0 flex-1 flex-col">
                <img src={convertFileSrc(root ? `${root}/${it.thumb}` : it.thumb)} alt="" className="min-h-0 flex-1 rounded object-contain" />
                <div className="mt-1 text-center text-[11px] text-white/60">{it.w}×{it.h} · {it.resolution}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
