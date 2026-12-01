import { useCallback, useEffect, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { ScanSearch } from "lucide-react";
import {
  duplicatesDecide,
  duplicatesList,
  duplicatesScan,
  duplicatesStatus,
  projectRoot,
  type DupPair,
  type DupStatus,
} from "../lib/tauri";

const fmt = new Intl.NumberFormat();
const KINDS: [string, string][] = [
  ["", "All pairs"], ["exact", "Exact"], ["resized", "Resized"],
  ["recompressed", "Recompressed"], ["near", "Near / crop"],
];
const DECISIONS: [string, string][] = [
  ["", "Any decision"], ["undecided", "Undecided"], ["duplicate", "Duplicate"],
  ["keep_both", "Keep both"], ["not_duplicate", "Not duplicate"],
];

function Thumb({ root, name, thumb, w, h, tag }: {
  root: string; name: string; thumb: string; w: number; h: number; tag: string;
}) {
  return (
    <div className="min-w-0 rounded-lg border border-neutral-200 p-2 dark:border-[#26262e]">
      <img
        src={convertFileSrc(root ? `${root}/${thumb}` : thumb)}
        alt=""
        className="aspect-[4/3] w-full rounded bg-neutral-100 object-cover dark:bg-[#0a0a0c]"
      />
      <div className="mt-1 truncate text-[11px]" title={name}>{tag} · {name}</div>
      <div className="text-[10px] text-neutral-500 dark:text-neutral-400">{w} × {h}</div>
    </div>
  );
}

export default function Duplicates() {
  const [root, setRoot] = useState("");
  const [status, setStatus] = useState<DupStatus | null>(null);
  const [rows, setRows] = useState<DupPair[]>([]);
  const [kind, setKind] = useState("");
  const [decision, setDecision] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    projectRoot().then(setRoot).catch(() => {});
  }, []);

  const refresh = useCallback(async () => {
    try {
      setStatus(await duplicatesStatus());
    } catch (e) {
      setError(String(e));
    }
  }, []);

  const load = useCallback(async () => {
    try {
      const out = await duplicatesList({
        kind: kind || undefined,
        decision: decision || undefined,
        limit: 500,
      });
      setRows(out.items);
    } catch (e) {
      setError(String(e));
    }
  }, [kind, decision]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    load();
  }, [load]);

  const scan = async () => {
    setBusy(true);
    setError(null);
    try {
      setStatus(await duplicatesScan());
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const decide = async (row: DupPair, value: string, keeper?: string) => {
    try {
      await duplicatesDecide(row.id, value, keeper);
      setRows((prev) => prev.map((r) => r.id === row.id
        ? { ...r, decision: value, keeper: keeper ?? null } : r));
      refresh();
    } catch (e) {
      setError(String(e));
    }
  };

  const s = status;
  return (
    <div className="mx-auto max-w-5xl space-y-4 p-6">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold">Duplicate review</h2>
          <p className="mt-0.5 text-xs text-neutral-500 dark:text-neutral-400">
            Exact (MD5) plus perceptual matching finds resized, recompressed and cropped copies.
            Nothing is deleted — every decision is recorded.
          </p>
        </div>
        <button
          onClick={scan}
          disabled={busy}
          className="ml-auto flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-2 text-[13px] font-medium text-black hover:bg-amber-400 disabled:opacity-50 dark:bg-[#c9a227]"
        >
          <ScanSearch size={15} /> {busy ? "Scanning…" : "Scan for duplicates"}
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          {error}
        </div>
      )}

      {s && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
          {[
            ["Pairs", s.pairs], ["Exact", s.exact], ["Resized", s.resized],
            ["Recompressed", s.recompressed], ["Near", s.near], ["Undecided", s.undecided],
            ["Decided", s.decided], ["Hashed", s.hashed],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl border border-neutral-200 bg-white p-3 dark:border-[#26262e] dark:bg-[#16161b]">
              <div className="text-[11px] text-neutral-500 dark:text-neutral-400">{label}</div>
              <div className="mt-0.5 text-lg font-semibold">{fmt.format(value as number)}</div>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <select value={kind} onChange={(e) => setKind(e.target.value)} className={sel}>
          {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select value={decision} onChange={(e) => setDecision(e.target.value)} className={sel}>
          {DECISIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <span className="ml-auto text-xs text-neutral-500 dark:text-neutral-400">
          {rows.length} shown
        </span>
      </div>

      {!s ? (
        <div className="py-16 text-center text-sm text-neutral-500">Loading…</div>
      ) : s.hashed === 0 ? (
        <div className="rounded-xl border border-dashed border-neutral-300 py-16 text-center text-sm text-neutral-500 dark:border-[#26262e]">
          No scan yet — run a scan to find duplicates.
        </div>
      ) : rows.length === 0 ? (
        <div className="py-12 text-center text-xs text-neutral-500">No pairs match this filter.</div>
      ) : (
        <div className="space-y-3">
          {rows.map((r) => (
            <div key={r.id} data-testid={`dup-${r.id}`}
              className="rounded-xl border border-neutral-200 bg-white p-3 dark:border-[#26262e] dark:bg-[#16161b]">
              <div className="grid grid-cols-2 gap-3">
                <Thumb root={root} name={r.a_name} thumb={r.a_thumb} w={r.a_w} h={r.a_h} tag="A" />
                <Thumb root={root} name={r.b_name} thumb={r.b_thumb} w={r.b_w} h={r.b_h} tag="B" />
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-full border border-neutral-200 px-2 py-0.5 capitalize dark:border-[#3d3520] dark:text-[#e3bd4d]">
                  {r.kind}
                </span>
                <span className="font-medium">{r.similarity}% similar</span>
                <span className="text-neutral-500 dark:text-neutral-400">distance {r.distance}</span>
                {r.decision && (
                  <span className="rounded-full border border-emerald-500/40 px-2 py-0.5 text-emerald-600 dark:text-emerald-400">
                    {r.decision.replace("_", " ")}{r.keeper ? ` · keep ${r.keeper.toUpperCase()}` : ""}
                  </span>
                )}
                <span className="ml-auto flex flex-wrap items-center gap-1">
                  <button onClick={() => decide(r, "keep_both")} className={act}>Keep both</button>
                  <button onClick={() => decide(r, "not_duplicate")} className={act}>Not duplicate</button>
                  <span className="ml-1 text-neutral-500 dark:text-neutral-400">Duplicate of:</span>
                  <button onClick={() => decide(r, "duplicate", "a")} className={act}>keep A</button>
                  <button onClick={() => decide(r, "duplicate", "b")} className={act}>keep B</button>
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

const sel =
  "rounded-lg border border-neutral-200 bg-white px-2.5 py-1.5 text-[13px] dark:border-[#26262e] dark:bg-[#16161b]";
const act =
  "rounded-md border border-neutral-200 px-2 py-1 text-[11px] hover:bg-neutral-100 dark:border-[#3d3520] dark:hover:bg-[#1c1c23]";
