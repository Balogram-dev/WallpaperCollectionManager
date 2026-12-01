import { useCallback, useEffect, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { CheckCircle2, Eye, ImagePlus, Play, UserRound } from "lucide-react";
import {
  callWorker,
  editPortraits,
  editPresetCreate,
  editPresets,
  editPreview,
  editStart,
  editStatus,
  projectRoot,
  type EditOp,
  type EditPreset,
  type EditStatus,
  type ItemDetail,
  type LibraryResult,
  type PortraitCandidate,
  type WallpaperRow,
} from "../lib/tauri";
import OpBuilder from "../components/OpBuilder";

export default function Editor({ preset }: { preset?: { id: string; nonce: number } }) {
  const [root, setRoot] = useState("");
  const [rows, setRows] = useState<WallpaperRow[]>([]);
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<WallpaperRow | null>(null);
  const [ops, setOps] = useState<EditOp[]>([]);
  const [presets, setPresets] = useState<EditPreset[]>([]);
  const [preview, setPreview] = useState<string | null>(null);
  const [job, setJob] = useState<EditStatus | null>(null);
  const [portraits, setPortraits] = useState<PortraitCandidate[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    projectRoot().then(setRoot).catch(() => {});
  }, []);

  const loadPresets = useCallback(async () => {
    try { setPresets((await editPresets()).presets); } catch { /* noop */ }
  }, []);

  useEffect(() => { loadPresets(); }, [loadPresets]);

  useEffect(() => {
    if (!preset) return;
    callWorker<ItemDetail>("library_item", { id: preset.id }).then((d) => {
      setSelected(d);
      setRows((prev) => (prev.some((r) => r.id === d.id) ? prev : [d, ...prev]));
      setPreview(null);
      setJob(null);
    }).catch((e) => setError(String(e)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preset?.nonce]);

  useEffect(() => {
    const t = setTimeout(async () => {
      try {
        const out = await callWorker<LibraryResult>("library_query", { q: q || undefined, limit: 100 });
        setRows(out.items);
        setSelected((cur) => cur ?? out.items[0] ?? null);
      } catch (e) { setError(String(e)); }
    }, q ? 250 : 0);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    if (!job || ["done", "cancelled", "interrupted", "failed"].includes(job.job.status)) return;
    const t = setInterval(async () => {
      try { setJob(await editStatus(job.job.id)); } catch { /* noop */ }
    }, 700);
    return () => clearInterval(t);
  }, [job?.job.id, job?.job.status]);

  const doPreview = async () => {
    if (!selected || ops.length === 0) return;
    try { setPreview((await editPreview(selected.id, ops)).path); } catch (e) { setError(String(e)); }
  };

  const apply = async () => {
    if (!selected || ops.length === 0) return;
    try { setJob(await editStatus((await editStart([selected.id], ops)).job_id)); }
    catch (e) { setError(String(e)); }
  };

  const savePreset = async (name: string) => {
    try { await editPresetCreate(name, ops); await loadPresets(); } catch (e) { setError(String(e)); }
  };

  const openPortraits = async () => {
    try { setPortraits((await editPortraits()).items); } catch (e) { setError(String(e)); }
  };

  const usePortrait = (p: PortraitCandidate) => {
    setOps([{ op: "portrait_to_landscape", w: 3840, h: 2160 }]);
    const row = rows.find((r) => r.id === p.id);
    if (row) setSelected(row);
    setPortraits(null);
  };

  return (
    <div className="flex h-full min-h-0">
      <div className="flex w-64 shrink-0 flex-col border-r border-neutral-200 dark:border-[#26262e]">
        <div className="border-b border-neutral-200 p-3 dark:border-[#26262e]">
          <h2 className="text-sm font-semibold">Editor Studio</h2>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search library…"
            className="mt-2 w-full rounded-lg border border-neutral-200 bg-white px-2 py-1.5 text-xs dark:border-[#26262e] dark:bg-[#16161b]" />
        </div>
        <div className="flex-1 overflow-y-auto p-1.5">
          {rows.map((r) => (
            <button key={r.id} onClick={() => { setSelected(r); setPreview(null); }}
              className={"flex w-full items-center gap-2 rounded-lg px-1.5 py-1.5 text-left " +
                (selected?.id === r.id ? "bg-amber-500/10" : "hover:bg-neutral-50 dark:hover:bg-[#1c1c23]")}>
              <img src={convertFileSrc(root ? `${root}/${r.thumb}` : r.thumb)} alt="" className="h-8 w-12 rounded object-cover" />
              <span className="min-w-0 flex-1 truncate text-[11px]">{r.name}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2 px-4 pt-3">
          <h3 className="min-w-0 flex-1 truncate text-xs font-medium">{selected?.name ?? "Select an image"}</h3>
          <button onClick={openPortraits} className="flex items-center gap-1 rounded-lg border border-neutral-200 px-2 py-1 text-[11px] dark:border-[#26262e]">
            <UserRound size={12} /> Portrait candidates
          </button>
        </div>
        {error && <div className="mx-4 mt-2 rounded-lg bg-red-50 px-2 py-1 text-[11px] text-red-700 dark:bg-red-500/10 dark:text-red-300">{error}</div>}
        <div className="flex flex-1 items-center justify-center p-4">
          {preview ? (
            <img src={convertFileSrc(`${root}/${preview}`)} alt="edit preview" className="max-h-full max-w-full rounded-xl object-contain shadow-lg" />
          ) : selected ? (
            <img src={convertFileSrc(`${root}/${selected.thumb}`)} alt="" className="max-h-full max-w-full rounded-xl object-contain opacity-60" />
          ) : (
            <span className="text-sm text-neutral-500">Pick an image to begin.</span>
          )}
        </div>
        {job && (
          <div className="mx-4 mb-4 rounded-xl border border-neutral-200 p-3 text-xs dark:border-[#26262e]">
            <div className="flex items-center gap-2">
              {job.job.status === "done" ? <CheckCircle2 size={14} className="text-emerald-500" /> : <Play size={14} className="text-amber-500" />}
              <span className="font-medium">Job #{job.job.id} · {job.job.status}</span>
              <span className="ml-auto">{job.job.done}/{job.job.total} done{job.job.failed ? ` · ${job.job.failed} failed` : ""}</span>
            </div>
            {job.outputs.filter((o) => o.output_id).map((o) => (
              <div key={o.id} className="mt-1 text-[11px] text-neutral-500 dark:text-neutral-400">{o.source_id} → {o.output_id}</div>
            ))}
          </div>
        )}
      </div>

      <div className="w-80 shrink-0 space-y-2 overflow-y-auto border-l border-neutral-200 p-3 dark:border-[#26262e]">
        <OpBuilder ops={ops} setOps={setOps} presets={presets}
          onApplyPreset={(p) => setOps(p.ops)} onSavePreset={savePreset} />
        <button onClick={doPreview} disabled={!selected || ops.length === 0}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-neutral-200 px-2 py-1.5 text-xs disabled:opacity-40 dark:border-[#26262e]">
          <Eye size={13} /> Preview operations
        </button>
        <button onClick={apply} disabled={!selected || ops.length === 0}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-amber-500 px-2 py-2 text-xs font-medium text-black disabled:opacity-40 dark:bg-[#c9a227]">
          <ImagePlus size={13} /> Apply & save derivative
        </button>
        <p className="text-[10px] leading-relaxed text-neutral-500 dark:text-neutral-400">
          Derivatives are written to Wallpapers/Edited, verified, linked to their original and added
          to the library. The original file is never modified.
        </p>
      </div>

      {portraits && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/70 p-8" onClick={() => setPortraits(null)}>
          <div className="max-h-[80vh] w-[540px] overflow-y-auto rounded-xl bg-white p-4 dark:bg-[#131317]" onClick={(e) => e.stopPropagation()}>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-sm font-semibold">Portrait → landscape candidates</h3>
              <button onClick={() => setPortraits(null)} className="text-xs text-neutral-500">Close</button>
            </div>
            <p className="mb-2 text-[11px] text-neutral-500">Auto-detected from real dimensions. Nothing converts until you approve it.</p>
            {portraits.map((p) => (
              <div key={p.id} className="flex items-center gap-2 border-b border-neutral-100 py-1.5 text-xs dark:border-[#1f1f26]">
                <img src={convertFileSrc(root ? `${root}/${p.thumb}` : p.thumb)} alt="" className="h-9 w-7 rounded object-cover" />
                <div className="min-w-0 flex-1">
                  <div className="truncate">{p.name}</div>
                  <div className="text-[10px] text-neutral-500">{p.w}×{p.h} · {p.reason}</div>
                </div>
                <button onClick={() => usePortrait(p)} disabled={!p.recommended}
                  className="rounded-md bg-amber-500 px-2 py-1 text-[10px] font-medium text-black disabled:opacity-40 dark:bg-[#c9a227]">
                  Convert
                </button>
                <button onClick={() => setPortraits(portraits.filter((x) => x.id !== p.id))}
                  className="rounded-md border border-neutral-200 px-2 py-1 text-[10px] dark:border-[#26262e]">Skip</button>
              </div>
            ))}
            {portraits.length === 0 && <div className="py-6 text-center text-xs text-neutral-500">No candidates left.</div>}
          </div>
        </div>
      )}
    </div>
  );
}
