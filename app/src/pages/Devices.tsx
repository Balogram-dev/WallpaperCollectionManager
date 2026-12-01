import { useCallback, useEffect, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { Monitor, Plus, Trash2, X } from "lucide-react";
import {
  devicePreview,
  deviceProfileCreate,
  deviceProfileDelete,
  deviceProfiles,
  deviceSuitability,
  projectRoot,
  type DeviceProfile,
  type DeviceSuitability,
} from "../lib/tauri";

const field =
  "rounded-lg border border-neutral-200 bg-white px-2 py-1 text-xs dark:border-[#26262e] dark:bg-[#16161b]";

export default function Devices() {
  const [root, setRoot] = useState("");
  const [profiles, setProfiles] = useState<DeviceProfile[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [suit, setSuit] = useState<DeviceSuitability | null>(null);
  const [name, setName] = useState("");
  const [monitors, setMonitors] = useState([{ w: 1920, h: 1080 }]);
  const [preview, setPreview] = useState<string | null>(null);
  const [confirmDel, setConfirmDel] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    projectRoot().then(setRoot).catch(() => {});
  }, []);

  const loadProfiles = useCallback(async () => {
    try {
      const out = await deviceProfiles();
      setProfiles(out.profiles);
      setSelected((cur) => cur ?? out.profiles[0]?.id ?? null);
    } catch (e) {
      setError(String(e));
    }
  }, []);

  useEffect(() => {
    loadProfiles();
  }, [loadProfiles]);

  useEffect(() => {
    if (!selected) return;
    deviceSuitability(selected, 24).then(setSuit).catch((e) => setError(String(e)));
  }, [selected]);

  const create = async () => {
    if (!name.trim()) return;
    try {
      const p = await deviceProfileCreate(name.trim(), monitors.map((m) => ({ ...m, x: 0, y: 0 })));
      setName("");
      await loadProfiles();
      setSelected(p.id);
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
      await deviceProfileDelete(id);
      setConfirmDel(null);
      if (selected === id) setSelected(null);
      await loadProfiles();
    } catch (e) {
      setError(String(e));
    }
  };

  const openPreview = async (wid: string) => {
    if (!selected) return;
    try {
      const out = await devicePreview(selected, wid);
      setPreview(out.path);
    } catch (e) {
      setError(String(e));
    }
  };

  return (
    <div className="flex h-full min-h-0">
      <div className="flex w-80 shrink-0 flex-col border-r border-neutral-200 dark:border-[#26262e]">
        <div className="border-b border-neutral-200 px-4 py-3 dark:border-[#26262e]">
          <h2 className="text-sm font-semibold">Device profiles</h2>
          <p className="mt-0.5 text-[11px] text-neutral-500 dark:text-neutral-400">
            Exact monitor sizes; suitability uses real pixels.
          </p>
        </div>
        <div className="flex-1 space-y-1 overflow-y-auto p-2">
          {profiles.map((p) => (
            <div key={p.id}
              className={"group flex items-center gap-2 rounded-lg px-2 py-2 text-xs " +
                (selected === p.id ? "bg-amber-500/10 dark:bg-[#c9a227]/10" : "hover:bg-neutral-50 dark:hover:bg-[#1c1c23]")}>
              <Monitor size={13} className="shrink-0 text-amber-500" />
              <button onClick={() => setSelected(p.id)} className="min-w-0 flex-1 text-left">
                <div className="truncate">{p.name}</div>
                <div className="text-[10px] text-neutral-500 dark:text-neutral-400">
                  {p.width}×{p.height} · {p.count} monitor{p.count > 1 ? "s" : ""}
                </div>
              </button>
              <button onClick={() => remove(p.id)}
                onBlur={() => setConfirmDel((v) => (v === p.id ? null : v))}
                aria-label={`Delete ${p.name}`}
                className={"rounded p-0.5 " + (confirmDel === p.id ? "text-red-600" : "text-neutral-300 opacity-0 group-hover:opacity-100 dark:text-neutral-600")}>
                {confirmDel === p.id ? <span className="text-[10px]">!</span> : <Trash2 size={12} />}
              </button>
            </div>
          ))}
        </div>
        <div className="space-y-2 border-t border-neutral-200 p-3 dark:border-[#26262e]">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="New profile name" className={field + " w-full"} />
          {monitors.map((m, i) => (
            <div key={i} className="flex items-center gap-1">
              <input type="number" value={m.w} onChange={(e) => setMonitors((prev) => prev.map((x, j) => j === i ? { ...x, w: Number(e.target.value) } : x))} className={field + " w-20"} />
              <span className="text-xs">×</span>
              <input type="number" value={m.h} onChange={(e) => setMonitors((prev) => prev.map((x, j) => j === i ? { ...x, h: Number(e.target.value) } : x))} className={field + " w-20"} />
              <button onClick={() => setMonitors((prev) => prev.filter((_, j) => j !== i))} disabled={monitors.length === 1} className="text-neutral-400 disabled:opacity-30"><X size={12} /></button>
            </div>
          ))}
          <button onClick={() => setMonitors((prev) => [...prev, { w: 1920, h: 1080 }])} className="text-[11px] text-amber-600 dark:text-[#e3bd4d]">+ Add monitor</button>
          <button onClick={create} disabled={!name.trim()} className="flex w-full items-center justify-center gap-1 rounded-lg bg-amber-500 px-2 py-1.5 text-xs font-medium text-black disabled:opacity-40 dark:bg-[#c9a227]">
            <Plus size={12} /> Create profile
          </button>
        </div>
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-start gap-3 px-6 pt-4">
          <div>
            <h2 className="text-sm font-semibold">{suit?.profile.name ?? "Suitability"}</h2>
            <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
              {suit ? `${suit.profile.width}×${suit.profile.height} · aspect ${suit.profile.aspect} · ${suit.total} wallpapers scored` : "Select a profile."}
            </p>
          </div>
          {error && <span className="ml-auto text-xs text-red-600">{error}</span>}
        </div>
        <div className="grid flex-1 grid-cols-3 gap-3 overflow-y-auto p-6 md:grid-cols-5 xl:grid-cols-6">
          {suit?.items.map((it) => (
            <div key={it.id} className="overflow-hidden rounded-xl border border-neutral-200 bg-white dark:border-[#26262e] dark:bg-[#16161b]">
              <img loading="lazy" src={convertFileSrc(root ? `${root}/${it.thumb}` : it.thumb)} alt="" className="aspect-[4/3] w-full object-cover" />
              <div className="p-2">
                <div className="truncate text-[11px]" title={it.name}>{it.name}</div>
                <div className="mt-1 flex items-center gap-1 text-[10px] text-neutral-500 dark:text-neutral-400">
                  <span>{it.w}×{it.h}</span>
                  <span className="ml-auto font-medium text-neutral-700 dark:text-neutral-200">{it.score}</span>
                </div>
                <div className="mt-1 flex items-center gap-1">
                  {it.compatible === 1 ? (
                    <span className="rounded-full border border-emerald-500/40 px-1.5 text-[10px] text-emerald-600 dark:text-emerald-400">native</span>
                  ) : (
                    <span className="rounded-full border border-neutral-200 px-1.5 text-[10px] text-neutral-400 dark:border-[#26262e]">scaled</span>
                  )}
                  <button onClick={() => openPreview(it.id)} className="ml-auto text-[10px] text-amber-600 hover:underline dark:text-[#e3bd4d]">Preview</button>
                </div>
              </div>
            </div>
          ))}
          {suit && suit.items.length === 0 && (
            <div className="col-span-full py-16 text-center text-sm text-neutral-500">No scored wallpapers.</div>
          )}
        </div>
      </div>

      {preview && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/70 p-8" onClick={() => setPreview(null)}>
          <div className="relative max-h-full max-w-full overflow-auto rounded-xl bg-black shadow-2xl">
            <img src={convertFileSrc(`${root}/${preview}`)} alt="multi-monitor preview" className="max-h-[85vh] w-auto" />
            <button onClick={() => setPreview(null)} aria-label="Close preview" className="absolute right-2 top-2 rounded-md bg-black/60 p-1 text-white"><X size={16} /></button>
          </div>
        </div>
      )}
    </div>
  );
}
