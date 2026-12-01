import { useEffect, useState } from "react";
import { callWorker, type DashboardStats } from "../lib/tauri";

const fmt = new Intl.NumberFormat();

function StatCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-[#26262e] dark:bg-[#16161b]">
      <div className="text-xs text-neutral-500 dark:text-neutral-400">{label}</div>
      <div className="mt-1 text-xl font-semibold">{value}</div>
      {sub && <div className="text-[11px] text-neutral-500 dark:text-neutral-400">{sub}</div>}
    </div>
  );
}

function BarList({
  title,
  data,
  max = 10,
}: {
  title: string;
  data: Record<string, number>;
  max?: number;
}) {
  const entries = Object.entries(data).slice(0, max);
  const peak = Math.max(1, ...entries.map(([, v]) => v));
  return (
    <div className="rounded-xl border border-neutral-200 bg-white p-4 dark:border-[#26262e] dark:bg-[#16161b]">
      <div className="mb-3 text-xs font-medium text-neutral-500 dark:text-neutral-400">
        {title}
      </div>
      <div className="space-y-1.5">
        {entries.map(([k, v]) => (
          <div key={k} className="flex items-center gap-2 text-xs">
            <span className="w-28 shrink-0 truncate text-right text-neutral-600 dark:text-neutral-300">
              {k}
            </span>
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-neutral-100 dark:bg-[#1c1c23]">
              <div
                className="h-full rounded-full bg-amber-500/70 dark:bg-[#c9a227]/70"
                style={{ width: `${(v / peak) * 100}%` }}
              />
            </div>
            <span className="w-10 tabular-nums text-neutral-500 dark:text-neutral-400">{v}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function Dashboard() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    callWorker<DashboardStats>("dashboard_stats")
      .then(setStats)
      .catch((e) => setError(String(e)));
  }, []);

  if (error)
    return (
      <div className="p-8 text-sm text-red-600 dark:text-red-300">
        Could not load library statistics — {error}
        <div className="mt-2 text-xs text-neutral-500">
          If the library was never migrated, run the migration from Settings.
        </div>
      </div>
    );
  if (!stats) return <div className="p-8 text-sm text-neutral-500">Loading statistics…</div>;

  return (
    <div className="space-y-5 p-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-5">
        <StatCard label="Total wallpapers" value={fmt.format(stats.total)} />
        <StatCard label="Originals" value={fmt.format(stats.originals)} />
        <StatCard label="Converted" value={fmt.format(stats.converted)} sub="landscape derivatives" />
        <StatCard
          label="Storage"
          value={`${(stats.storage_bytes / 2 ** 30).toFixed(2)} GB`}
        />
        <StatCard label="Categories" value={fmt.format(stats.categories)} sub={`${stats.manual_categories} manually set`} />
        <StatCard label="4K + 8K" value={fmt.format((stats.by_resolution["4K"] ?? 0) + (stats.by_resolution["8K"] ?? 0))} />
        <StatCard label="Duplicate candidates" value={fmt.format(stats.duplicate_candidates)} sub="groups recorded" />
        <StatCard label="Favorites" value={fmt.format(stats.favorites)} sub="starred wallpapers" />
        <StatCard label="Collections" value={fmt.format(stats.collections)} sub="user collections" />
        <StatCard
          label="Awaiting review"
          value={fmt.format(stats.review_queue)}
          sub={`${stats.missing_titles} missing titles`}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <BarList title="Top categories" data={stats.by_category} />
        <BarList title="Resolutions" data={stats.by_resolution} max={8} />
        <BarList title="Devices" data={stats.by_device} max={8} />
        <BarList title="Formats" data={stats.by_format} max={8} />
      </div>
    </div>
  );
}
