import { useCallback, useEffect, useState } from "react";
import { Download, FileText } from "lucide-react";
import { exportsList, reportExport, reportRows, reportsOverview } from "../lib/tauri";

const KINDS = ["library", "categories", "storage", "duplicates", "quality", "metadata", "processing"];
const fmtBytes = (n: number) => `${(n / 1073741824).toFixed(2)} GB`;

export default function Reports() {
  const [ov, setOv] = useState<Record<string, any> | null>(null);
  const [kind, setKind] = useState("library");
  const [rows, setRows] = useState<Record<string, unknown>[]>([]);
  const [exports, setExports] = useState<{ name: string; bytes: number; modified: string }[]>([]);
  const [flash, setFlash] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadExports = useCallback(async () => {
    try { setExports((await exportsList()).exports); } catch { /* noop */ }
  }, []);

  useEffect(() => {
    reportsOverview().then(setOv).catch((e) => setError(String(e)));
    loadExports();
  }, [loadExports]);

  useEffect(() => {
    reportRows(kind).then((r) => setRows(r.rows.slice(0, 200))).catch((e) => setError(String(e)));
  }, [kind]);

  const exportAs = async (fmt: string) => {
    try {
      const out = await reportExport(kind, fmt);
      setFlash(`Exported ${out.rows} rows → ${out.path}`);
      loadExports();
    } catch (e) { setError(String(e)); }
  };

  const lib = ov?.library as any;
  const cards = lib ? [
    ["Wallpapers", String(lib.total), `${fmtBytes(lib.bytes)} on disk`],
    ["8K", String(lib.tiers?.["8K"] ?? 0), "ultra-high resolution"],
    ["4K", String(lib.tiers?.["4K"] ?? 0), "UHD and 5K"],
    ["Portrait", String(lib.orientation?.["Portrait"] ?? 0), "phone-shaped"],
    ["Duplicate pairs", String((ov?.duplicates as any)?.pairs ?? 0), `${((ov?.duplicates as any)?.decided ?? 0)} decided`],
    ["Quality avg", String((ov?.quality as any)?.avg_score ?? "—"), `${(ov?.quality as any)?.review ?? 0} in review`],
    ["Inbox pending", String(ov?.inbox_pending ?? 0), "awaiting approval"],
    ["Exports", String(exports.length), "files generated"],
  ] : [];

  const columns = rows.length ? Object.keys(rows[0]) : [];
  return (
    <div className="mx-auto max-w-6xl space-y-4 p-6">
      <div>
        <h2 className="text-sm font-semibold">Reports &amp; analytics</h2>
        <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
          Library, storage, duplicates, quality, metadata and processing reports. Export to CSV or
          JSON under data/exports.
        </p>
      </div>
      {error && <div className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700 dark:bg-red-500/10 dark:text-red-300">{error}</div>}
      {flash && <div className="rounded-lg bg-emerald-500/10 px-3 py-2 text-xs text-emerald-700 dark:text-emerald-300">{flash}</div>}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {cards.map(([label, value, sub]) => (
          <div key={label} className="rounded-xl border border-neutral-200 bg-white p-3 dark:border-[#26262e] dark:bg-[#16161b]">
            <div className="text-[11px] text-neutral-500 dark:text-neutral-400">{label}</div>
            <div className="mt-0.5 text-lg font-semibold">{value}</div>
            <div className="text-[10px] text-neutral-400">{sub}</div>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        {KINDS.map((k) => (
          <button key={k} onClick={() => setKind(k)}
            className={"rounded-full border px-2.5 py-1 text-[11px] capitalize " +
              (kind === k ? "border-amber-500/60 bg-amber-500/10 text-amber-700 dark:text-[#e3bd4d]" : "border-neutral-200 dark:border-[#26262e]")}>
            {k}
          </button>
        ))}
        <span className="ml-auto flex gap-1">
          <button onClick={() => exportAs("csv")} className="flex items-center gap-1 rounded-lg border border-neutral-200 px-2 py-1 text-[11px] dark:border-[#26262e]"><Download size={11} /> CSV</button>
          <button onClick={() => exportAs("json")} className="flex items-center gap-1 rounded-lg border border-neutral-200 px-2 py-1 text-[11px] dark:border-[#26262e]"><Download size={11} /> JSON</button>
        </span>
      </div>

      <div className="overflow-x-auto rounded-xl border border-neutral-200 dark:border-[#26262e]">
        <table className="w-full text-left text-[11px]">
          <thead className="bg-neutral-50 text-neutral-500 dark:bg-[#16161b] dark:text-neutral-400">
            <tr>{columns.map((c) => <th key={c} className="px-2 py-1.5 font-medium">{c}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-t border-neutral-100 dark:border-[#1f1f26]">
                {columns.map((c) => <td key={c} className="max-w-48 truncate px-2 py-1">{String(r[c] ?? "")}</td>)}
              </tr>
            ))}
            {rows.length === 0 && <tr><td className="px-2 py-8 text-center text-neutral-500">No rows for this report.</td></tr>}
          </tbody>
        </table>
      </div>

      <div className="rounded-xl border border-neutral-200 p-3 text-[11px] dark:border-[#26262e]">
        <div className="mb-1 flex items-center gap-1 text-xs font-semibold"><FileText size={12} /> Recent exports</div>
        {exports.slice(0, 8).map((e) => (
          <div key={e.name} className="flex justify-between border-b border-neutral-100 py-1 dark:border-[#1f1f26]">
            <span className="truncate">{e.name}</span>
            <span className="text-neutral-400">{(e.bytes / 1024).toFixed(1)} KB · {e.modified.replace("T", " ")}</span>
          </div>
        ))}
        {exports.length === 0 && <div className="text-neutral-500">No exports yet.</div>}
      </div>
    </div>
  );
}
