import { useState } from "react";
import { Plus, RotateCcw, X } from "lucide-react";
import type { EditOp } from "../lib/tauri";
import type { EditPreset } from "../lib/tauri";

const QUICK: [string, EditOp][] = [
  ["Rotate 90°", { op: "rotate", angle: 90 }],
  ["Rotate 180°", { op: "rotate", angle: 180 }],
  ["Flip H", { op: "flip", axis: "h" }],
  ["Flip V", { op: "flip", axis: "v" }],
  ["EXIF fix", { op: "exif_transpose" }],
  ["Portrait → 4K", { op: "portrait_to_landscape", w: 3840, h: 2160 }],
];

const TYPES = [
  ["resize", "Resize"], ["crop", "Crop"], ["to_aspect", "To aspect ratio"],
  ["canvas", "Canvas extend"], ["blur_extend", "Blur extend"],
] as const;

const field =
  "rounded-lg border border-neutral-200 bg-white px-2 py-1 text-[11px] dark:border-[#26262e] dark:bg-[#16161b]";

export default function OpBuilder({
  ops,
  setOps,
  presets,
  onApplyPreset,
  onSavePreset,
}: {
  ops: EditOp[];
  setOps: (ops: EditOp[]) => void;
  presets?: EditPreset[];
  onApplyPreset?: (p: EditPreset) => void;
  onSavePreset?: (name: string) => void;
}) {
  const [type, setType] = useState<string>("resize");
  const [w, setW] = useState(3840);
  const [h, setH] = useState(2160);
  const [fit, setFit] = useState("cover");
  const [aspect, setAspect] = useState("1.7778");
  const [mode, setMode] = useState("blur");
  const [crop, setCrop] = useState({ l: 0, t: 0, r: 1, b: 1 });
  const [presetName, setPresetName] = useState("");

  const add = () => {
    let op: EditOp;
    if (type === "resize") op = { op: "resize", w, h, fit };
    else if (type === "crop") op = { op: "crop", box: [crop.l, crop.t, crop.r, crop.b] };
    else if (type === "to_aspect") op = { op: "to_aspect", aspect: Number(aspect), mode };
    else if (type === "canvas") op = { op: "canvas", w, h, mode: "extend" };
    else op = { op: "blur_extend", w, h };
    setOps([...ops, op]);
  };

  return (
    <div className="space-y-3 rounded-xl border border-neutral-200 bg-white p-3 dark:border-[#26262e] dark:bg-[#16161b]">
      <div className="flex items-center justify-between">
        <div className="text-xs font-semibold">Operations</div>
        <button onClick={() => setOps([])} className="flex items-center gap-1 text-[11px] text-neutral-500 hover:text-neutral-900 dark:hover:text-white">
          <RotateCcw size={11} /> Clear
        </button>
      </div>

      <div className="flex flex-wrap gap-1">
        {QUICK.map(([label, op]) => (
          <button key={label} onClick={() => setOps([...ops, op])}
            className="rounded-md border border-neutral-200 px-1.5 py-1 text-[10px] hover:bg-neutral-100 dark:border-[#3d3520] dark:hover:bg-[#1c1c23]">
            {label}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-1">
        <select value={type} onChange={(e) => setType(e.target.value)} className={field}>
          {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        {(type === "resize" || type === "canvas" || type === "blur_extend") && (
          <>
            <input type="number" value={w} onChange={(e) => setW(Number(e.target.value))} className={field + " w-16"} />
            <span className="text-[10px]">×</span>
            <input type="number" value={h} onChange={(e) => setH(Number(e.target.value))} className={field + " w-16"} />
          </>
        )}
        {type === "resize" && (
          <select value={fit} onChange={(e) => setFit(e.target.value)} className={field}>
            <option value="cover">cover</option><option value="contain">contain</option>
          </select>
        )}
        {type === "to_aspect" && (
          <>
            <select value={aspect} onChange={(e) => setAspect(e.target.value)} className={field}>
              <option value="1.7778">16:9</option><option value="2.3333">21:9</option>
              <option value="0.5625">9:16</option><option value="3.5556">32:9</option>
            </select>
            <select value={mode} onChange={(e) => setMode(e.target.value)} className={field}>
              <option value="blur">blur extend</option><option value="extend">black extend</option>
              <option value="crop">crop</option>
            </select>
          </>
        )}
        {type === "crop" && (
          <>
            {(["l", "t", "r", "b"] as const).map((k) => (
              <input key={k} type="number" step="0.05" value={crop[k]}
                onChange={(e) => setCrop({ ...crop, [k]: Number(e.target.value) })}
                aria-label={`crop ${k}`} className={field + " w-12"} />
            ))}
          </>
        )}
        <button onClick={add} className="flex items-center gap-1 rounded-md bg-amber-500 px-2 py-1 text-[10px] font-medium text-black dark:bg-[#c9a227]">
          <Plus size={11} /> Add
        </button>
      </div>

      <div className="flex min-h-8 flex-wrap gap-1">
        {ops.map((op, i) => (
          <span key={i} className="flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/5 px-2 py-0.5 text-[10px]">
            {op.op}{op.angle ? ` ${op.angle}°` : ""}{op.w ? ` ${op.w}×${op.h}` : ""}
            <button onClick={() => setOps(ops.filter((_, j) => j !== i))} aria-label="Remove operation"><X size={9} /></button>
          </span>
        ))}
        {ops.length === 0 && <span className="text-[11px] text-neutral-400">No operations yet.</span>}
      </div>

      {(presets || onSavePreset) && (
        <div className="space-y-1 border-t border-neutral-100 pt-2 dark:border-[#1f1f26]">
          {presets && (
            <select value="" onChange={(e) => {
              const p = presets.find((x) => String(x.id) === e.target.value);
              if (p && onApplyPreset) onApplyPreset(p);
              e.currentTarget.value = "";
            }} className={field + " w-full"}>
              <option value="">Apply preset…</option>
              {presets.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          )}
          {onSavePreset && (
            <div className="flex gap-1">
              <input value={presetName} onChange={(e) => setPresetName(e.target.value)}
                placeholder="Preset name" className={field + " min-w-0 flex-1"} />
              <button onClick={() => { if (presetName.trim()) { onSavePreset(presetName.trim()); setPresetName(""); } }}
                disabled={!presetName.trim() || ops.length === 0}
                className="rounded-md border border-neutral-200 px-2 py-1 text-[10px] disabled:opacity-40 dark:border-[#26262e]">
                Save
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
