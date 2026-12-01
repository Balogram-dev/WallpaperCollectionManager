import { useCallback, useEffect, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { ArrowUpDown, ScanLine, X } from "lucide-react";
import {
  projectRoot,
  qualityResults,
  qualityScan,
  qualityStatus,
  type QualityRow,
  type QualityStatus,
} from "../lib/tauri";

const fmt = new Intl.NumberFormat();
const PAGE = 200;

const ISSUE_LABEL: Record<string, string> = {
  invalid: "Invalid",
  resolution_mismatch: "Resolution",
  dimensions_changed: "Dimensions",
  below_1080p: "<1080p",
  soft: "Soft",
  dark: "Dark",
  bright: "Bright",
  low_contrast: "Low contrast",
  clipped: "Clipped",
  rotated: "Rotated",
};

const FILTERS: [string, string][] = [
  ["", "All"],
  ["review", "Review queue"],
  ["invalid", "Invalid"],
  ["resolution_mismatch", "Resolution"],
  ["soft", "Soft"],
  ["low_contrast", "Low contrast"],
  ["dark", "Dark"],
  ["rotated", "Rotated"],
];

const SORTS = [
  ["score", "Sort: quality"],
  ["name", "Sort: name"],
  ["pixels", "Sort: resolution"],
] as const;

function scoreColor(score: number | null) {
  if (score === null) return "bg-neutral-300 dark:bg-neutral-600";
  if (score >= 80) return "bg-emerald-500";
  if (score >= 60) return "bg-amber-500";
  return "bg-red-500";
}

function issueClass(issue: string) {
  if (issue === "invalid") return "border-red-500/40 text-red-600 dark:text-red-400";
  if (["soft", "dark", "bright", "low_contrast", "clipped"].includes(issue))
    return "border-amber-500/40 text-amber-700 dark:text-[#e3bd4d]";
  return "border-neutral-300 text-neutral-500 dark:border-[#3d3520] dark:text-neutral-400";
}

function Stat({
  label,
  value,
  sub,
  alert,
}: {
  label: string;
  value: string;
  sub?: string;
  alert?: boolean;
}) {
  return (
    <div
      className={
        "rounded-xl border bg-white p-4 dark:bg-[#16161b] " +
        (alert
          ? "border-amber-500/40"
          : "border-neutral-200 dark:border-[#26262e]")
      }
    >
      <div className="text-xs text-neutral-500 dark:text-neutral-400">{label}</div>
      <div className="mt-1 text-xl font-semibold">{value}</div>
      {sub && <div className="text-[11px] text-neutral-500 dark:text-neutral-400">{sub}</div>}
    </div>
  );
}

function Detail({
  row,
  root,
  onClose,
}: {
  row: QualityRow;
  root: string;
  onClose: () => void;
}) {
  const full = row.file.startsWith("Wallpapers/") ? row.file : `Wallpapers/${row.file}`;
  const src = convertFileSrc(root ? `${root}/${full}` : full);
  const metrics: [string, string][] = [
    ["File", row.file],
    ["Measured", `${row.width ?? "?"} × ${row.height ?? "?"}`],
    ["Effective (EXIF)", `${row.effective_width ?? "?"} × ${row.effective_height ?? "?"}`],
    ["Catalog → measured", `${row.catalog_resolution ?? "—"} → ${row.measured_resolution ?? "—"}`],
    ["Format / mode", `${row.format ?? "—"} / ${row.mode ?? "—"}`],
    ["Megapixels", row.megapixels ? `${row.megapixels} MP` : "—"],
    ["Aspect", row.aspect ? String(row.aspect) : "—"],
    ["EXIF orientation", row.exif_orientation ? String(row.exif_orientation) : "—"],
    ["Device fit", row.device_fit ?? "—"],
    ["Quality score", row.quality_score === null ? "—" : `${row.quality_score} / 100`],
    ["Sharpness", row.sharpness === null ? "—" : String(row.sharpness)],
    ["Contrast", row.contrast === null ? "—" : String(row.contrast)],
    ["Mean luma", row.mean_luma === null ? "—" : String(row.mean_luma)],
    ["Clipping low/high", `${row.clipping_low ?? "—"}% / ${row.clipping_high ?? "—"}%`],
    ["Scanned", row.scanned_at],
  ];
  return (
    <div className="flex h-full w-96 shrink-0 flex-col border-l border-neutral-200 bg-white dark:border-[#26262e] dark:bg-[#131317]">
      <div className="flex items-center gap-2 border-b border-neutral-200 px-4 py-3 dark:border-[#26262e]">
        <h2 className="min-w-0 flex-1 truncate text-[13px] font-semibold">{row.name}</h2>
        <button
          onClick={onClose}
          aria-label="Close details"
          className="rounded p-1 hover:bg-neutral-100 dark:hover:bg-[#1c1c23]"
        >
          <X size={15} />
        </button>
      </div>
      <div className="border-b border-neutral-200 bg-black/40 p-2 dark:border-[#26262e]">
        <img src={src} alt="" className="mx-auto max-h-64 w-auto object-contain" />
      </div>
      <div className="flex-1 overflow-y-auto p-4">
        <div className="mb-3 flex flex-wrap gap-1">
          {row.issues.length === 0 && (
            <span className="rounded-full border border-emerald-500/40 px-2 py-0.5 text-[11px] text-emerald-600 dark:text-emerald-400">
              No issues
            </span>
          )}
          {row.issues.map((i) => (
            <span
              key={i}
              className={"rounded-full border px-2 py-0.5 text-[11px] " + issueClass(i)}
            >
              {ISSUE_LABEL[i] ?? i}
            </span>
          ))}
        </div>
        {row.error && (
          <div className="mb-3 rounded-lg bg-red-50 px-2 py-1.5 text-[11px] text-red-700 dark:bg-red-500/10 dark:text-red-300">
            {row.error}
          </div>
        )}
        <div className="space-y-1">
          {metrics.map(([k, v]) => (
            <div
              key={k}
              className="flex justify-between gap-3 border-b border-neutral-100 py-1.5 text-xs dark:border-[#1f1f26]"
            >
              <span className="text-neutral-500 dark:text-neutral-400">{k}</span>
              <span className="break-all text-right">{v}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function Quality() {
  const [root, setRoot] = useState("");
  const [status, setStatus] = useState<QualityStatus | null>(null);
  const [rows, setRows] = useState<QualityRow[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState("score");
  const [order, setOrder] = useState("asc");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<QualityRow | null>(null);

  useEffect(() => {
    projectRoot().then(setRoot).catch(() => {});
  }, []);

  const loadStatus = useCallback(async () => {
    try {
      setStatus(await qualityStatus());
    } catch (e) {
      setError(String(e));
    }
  }, []);

  const load = useCallback(
    async (nextOffset: number, replace: boolean) => {
      try {
        const out = await qualityResults({
          issue: filter && filter !== "review" ? filter : undefined,
          review: filter === "review" || undefined,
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
      }
    },
    [filter, sort, order],
  );

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  useEffect(() => {
    load(0, true);
  }, [load]);

  const runScan = async () => {
    setBusy(true);
    setError(null);
    try {
      const out = await qualityScan();
      setStatus(out);
      setFilter("");
      await load(0, true);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const counts = status?.counts;
  const last = status?.last_run;

  return (
    <div className="relative flex h-full min-h-0">
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-start gap-3 px-6 pt-4">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold">Quality scan</h2>
            <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
              Measures dimensions, EXIF orientation, format and quality metrics directly from the
              files. Read-only — nothing in Wallpapers/ is modified.
            </p>
            {last && (
              <p className="mt-1 text-[11px] text-neutral-500 dark:text-neutral-400">
                Last scan {last.finished_at ?? "in progress"} · {last.scanned} files ·{" "}
                {last.duration_s ?? "—"}s{last.invalid ? ` · ${last.invalid} invalid` : ""}
              </p>
            )}
          </div>
          <button
            onClick={runScan}
            disabled={busy}
            className="ml-auto flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-2 text-[13px] font-medium text-black hover:bg-amber-400 disabled:opacity-50 dark:bg-[#c9a227]"
          >
            <ScanLine size={15} />
            {busy ? "Scanning…" : last ? "Scan again" : "Run scan"}
          </button>
        </div>

        {busy && (
          <div className="mx-6 mt-3 rounded-lg border border-amber-500/40 bg-amber-500/5 px-3 py-2 text-xs text-amber-700 dark:text-[#e3bd4d]">
            Scanning {fmt.format(counts?.total ?? 0)} files — this can take a few minutes.
          </div>
        )}
        {error && (
          <div className="mx-6 mt-3 rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
            {error}
          </div>
        )}

        {counts && (
          <div className="grid grid-cols-2 gap-3 px-6 pt-4 md:grid-cols-5">
            <Stat label="Scanned" value={`${fmt.format(counts.scanned)} / ${fmt.format(counts.total)}`} />
            <Stat label="Invalid" value={fmt.format(counts.invalid)} alert={counts.invalid > 0} />
            <Stat
              label="Resolution mismatches"
              value={fmt.format(counts.mismatches)}
              alert={counts.mismatches > 0}
            />
            <Stat label="Review queue" value={fmt.format(counts.review)} alert={counts.review > 0} />
            <Stat
              label="Average score"
              value={counts.avg_score === null ? "—" : String(counts.avg_score)}
              sub="0–100"
            />
          </div>
        )}

        <div className="flex flex-wrap items-center gap-1.5 px-6 pt-4">
          {FILTERS.map(([value, label]) => (
            <button
              key={value}
              onClick={() => setFilter(value)}
              className={
                "rounded-full border px-2.5 py-1 text-[11px] " +
                (filter === value
                  ? "border-amber-500/60 bg-amber-500/10 text-amber-700 dark:text-[#e3bd4d]"
                  : "border-neutral-200 text-neutral-600 hover:bg-neutral-100 dark:border-[#26262e] dark:text-neutral-300 dark:hover:bg-[#1c1c23]")
              }
            >
              {label}
              {value === "review" && counts ? ` (${counts.review})` : ""}
            </button>
          ))}
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value)}
            className="ml-auto rounded-lg border border-neutral-200 bg-white px-2 py-1 text-[11px] dark:border-[#26262e] dark:bg-[#16161b]"
          >
            {SORTS.map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
          <button
            onClick={() => setOrder((o) => (o === "asc" ? "desc" : "asc"))}
            aria-label="Toggle sort direction"
            className="rounded-lg border border-neutral-200 px-2 py-1 dark:border-[#26262e]"
          >
            <ArrowUpDown size={13} />
          </button>
          <span className="text-[11px] text-neutral-500 dark:text-neutral-400">
            {fmt.format(total)} rows
          </span>
        </div>

        <div className="mt-3 flex-1 overflow-y-auto px-6">
          {counts?.scanned === 0 && !busy ? (
            <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-neutral-300 py-16 text-sm text-neutral-500 dark:border-[#26262e] dark:text-neutral-400">
              <ScanLine size={30} />
              No scan yet — run a scan to measure the library.
            </div>
          ) : (
            <div className="overflow-hidden rounded-xl border border-neutral-200 bg-white dark:border-[#26262e] dark:bg-[#16161b]">
              {rows.map((r) => (
                <button
                  key={r.wallpaper_id}
                  onClick={() => setDetail(r)}
                  data-testid={`quality-${r.wallpaper_id}`}
                  className="flex w-full items-center gap-3 border-b border-neutral-100 px-3 py-2 text-left hover:bg-neutral-50 dark:border-[#1f1f26] dark:hover:bg-[#1c1c23]"
                >
                  <img
                    loading="lazy"
                    src={convertFileSrc(root ? `${root}/${r.thumb}` : r.thumb)}
                    alt=""
                    className="h-10 w-16 shrink-0 rounded object-cover"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs">{r.name}</div>
                    <div className="text-[11px] text-neutral-500 dark:text-neutral-400">
                      {r.effective_width ?? "?"} × {r.effective_height ?? "?"} · {r.format ?? "—"} ·{" "}
                      {r.category}
                    </div>
                  </div>
                  <div className="hidden w-36 shrink-0 text-[11px] text-neutral-500 md:block dark:text-neutral-400">
                    {r.catalog_resolution ?? "—"} → {r.measured_resolution ?? "—"}
                  </div>
                  <div className="w-20 shrink-0">
                    <div className="mb-0.5 text-right text-[11px] tabular-nums">
                      {r.quality_score ?? "—"}
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-neutral-100 dark:bg-[#0a0a0c]">
                      <div
                        className={"h-full rounded-full " + scoreColor(r.quality_score)}
                        style={{ width: `${Math.max(2, r.quality_score ?? 0)}%` }}
                      />
                    </div>
                  </div>
                  <div className="flex w-40 flex-wrap justify-end gap-1">
                    {r.issues.slice(0, 2).map((i) => (
                      <span
                        key={i}
                        className={"rounded-full border px-1.5 text-[10px] " + issueClass(i)}
                      >
                        {ISSUE_LABEL[i] ?? i}
                      </span>
                    ))}
                    {r.issues.length > 2 && (
                      <span className="text-[10px] text-neutral-400">+{r.issues.length - 2}</span>
                    )}
                  </div>
                </button>
              ))}
              {rows.length === 0 && (
                <div className="py-12 text-center text-xs text-neutral-500 dark:text-neutral-400">
                  No rows match this filter.
                </div>
              )}
            </div>
          )}

          {rows.length < total && (
            <div className="py-4 text-center">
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
      </div>

      {detail && <Detail row={detail} root={root} onClose={() => setDetail(null)} />}
    </div>
  );
}
