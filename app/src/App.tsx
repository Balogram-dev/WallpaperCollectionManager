import { useCallback, useEffect, useState } from "react";
import {
  Bot,
  Circle,
  CircleDot,
  Compass,
  Copy,
  Download,
  FileText,
  FolderHeart,
  Images,
  Layers,
  LayoutDashboard,
  Monitor,
  Moon,
  Settings as SettingsIcon,
  Sun,
  Tags,
  Wand2,
} from "lucide-react";
import Dashboard from "./pages/Dashboard";
import Library from "./pages/Library";
import SettingsPage from "./pages/Settings";
import ComingSoon from "./pages/ComingSoon";
import { workerStatus, type WorkerStatus as Status } from "./lib/tauri";

type PageId = "dashboard" | "library" | "settings";

const NAV: {
  id: string;
  label: string;
  icon: React.ComponentType<{ size?: number | string; className?: string }>;
  page?: PageId;
  phase?: number;
}[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard, page: "dashboard" },
  { id: "library", label: "Library", icon: Images, page: "library" },
  { id: "discover", label: "Discover", icon: Compass, phase: 10 },
  { id: "downloads", label: "Downloads", icon: Download, phase: 9 },
  { id: "editor", label: "Editor Studio", icon: Wand2, phase: 8 },
  { id: "batch", label: "Batch Processing", icon: Layers, phase: 8 },
  { id: "duplicates", label: "Duplicates", icon: Copy, phase: 5 },
  { id: "categories", label: "Categories", icon: Tags, phase: 6 },
  { id: "collections", label: "Collections", icon: FolderHeart, phase: 3 },
  { id: "devices", label: "Devices & Monitors", icon: Monitor, phase: 7 },
  { id: "automation", label: "Automation", icon: Bot, phase: 11 },
  { id: "reports", label: "Reports", icon: FileText, phase: 12 },
  { id: "settings", label: "Settings", icon: SettingsIcon, page: "settings" },
];

export default function App() {
  const [selected, setSelected] = useState<string>("dashboard");
  const [dark, setDark] = useState(() => localStorage.getItem("theme") !== "light");
  const [status, setStatus] = useState<Status | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);

  const refreshStatus = useCallback(() => {
    workerStatus().then(setStatus).catch(() => setStatus(null));
  }, []);

  useEffect(() => {
    refreshStatus();
    const t = setInterval(refreshStatus, 20000);
    return () => clearInterval(t);
  }, [refreshStatus]);

  return (
    <div className="flex h-screen bg-neutral-100 text-neutral-900 dark:bg-[#0d0d10] dark:text-neutral-100">
      <aside className="flex w-56 shrink-0 flex-col border-r border-neutral-200 bg-white dark:border-[#26262e] dark:bg-[#131317]">
        <div className="px-5 pb-3 pt-5">
          <div className="text-[15px] font-semibold tracking-tight">Wallpaper Manager</div>
          <div className="text-xs text-neutral-500 dark:text-neutral-400">
            1,007-image library
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 pb-4">
          {NAV.map((item) => {
            const Icon = item.icon;
            const active = item.id === selected;
            return (
              <button
                key={item.id}
                data-testid={`nav-${item.id}`}
                onClick={() => setSelected(item.id)}
                className={
                  "mb-0.5 flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] transition-colors " +
                  (active
                    ? "bg-amber-500/10 font-medium text-amber-700 dark:bg-[#c9a227]/10 dark:text-[#e3bd4d]"
                    : item.page
                      ? "text-neutral-700 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-[#1c1c23]"
                      : "text-neutral-400 hover:bg-neutral-100 dark:text-neutral-500 dark:hover:bg-[#1c1c23]")
                }
              >
                <Icon size={16} />
                <span className="flex-1">{item.label}</span>
                {item.phase && (
                  <span className="rounded-full border border-neutral-200 px-1.5 py-px text-[10px] dark:border-[#26262e]">
                    P{item.phase}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-neutral-200 bg-white px-6 py-3 dark:border-[#26262e] dark:bg-[#131317]">
          <h1 className="text-sm font-semibold capitalize">
            {NAV.find((n) => n.id === selected)?.label ?? selected}
          </h1>
          <div className="ml-auto flex items-center gap-3">
            <span className="flex items-center gap-1.5 text-xs text-neutral-500 dark:text-neutral-400">
              {status?.running ? (
                <>
                  <CircleDot size={12} className="text-emerald-500" />
                  worker online
                </>
              ) : (
                <>
                  <Circle size={12} className="text-neutral-400" />
                  worker {status?.last_error ? "error" : "offline"}
                </>
              )}
            </span>
            <button
              onClick={() => setDark((d) => !d)}
              className="rounded-lg border border-neutral-200 p-1.5 hover:bg-neutral-100 dark:border-[#26262e] dark:hover:bg-[#1c1c23]"
              aria-label="Toggle theme"
            >
              {dark ? <Sun size={15} /> : <Moon size={15} />}
            </button>
          </div>
        </header>

        {status?.last_error && (
          <div className="border-b border-red-300/60 bg-red-50 px-6 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
            Worker: {status.last_error}
          </div>
        )}

        <main className="min-h-0 flex-1 overflow-y-auto">
          {selected === "dashboard" && <Dashboard />}
          {selected === "library" && <Library />}
          {selected === "settings" && <SettingsPage onWorkerChange={refreshStatus} />}
          {(() => {
            const item = NAV.find((n) => n.id === selected);
            return item?.phase ? <ComingSoon label={item.label} phase={item.phase} /> : null;
          })()}
        </main>
      </div>
    </div>
  );
}
