import { invoke } from "@tauri-apps/api/core";

export interface DashboardStats {
  total: number;
  originals: number;
  converted: number;
  by_resolution: Record<string, number>;
  by_orientation: Record<string, number>;
  by_device: Record<string, number>;
  by_category: Record<string, number>;
  by_format: Record<string, number>;
  storage_bytes: number;
  categories: number;
  manual_categories: number;
  favorites: number;
  collections: number;
  duplicate_candidates: number;
  missing_titles: number;
  review_queue: number;
}

export interface WallpaperRow {
  id: string;
  file: string;
  name: string;
  category: string;
  category_source: string;
  tags: string;
  resolution: string;
  w: number;
  h: number;
  orientation: string;
  aspect: number;
  aspect_label: string;
  format: string;
  bytes: number;
  title: string;
  source: string;
  pin: string;
  status: string;
  device: string;
  slug: string;
  thumb: string;
}

export interface ItemDetail extends WallpaperRow {
  derivatives: WallpaperRow[];
  originals: WallpaperRow[];
}

export interface LibraryResult {
  total: number;
  count: number;
  offset: number;
  items: WallpaperRow[];
}

export interface MigrationReport {
  ok: boolean;
  catalog_rows: number;
  registered: number;
  problem_count: number;
  relationships: number;
  converted_rows: number;
  overrides_applied: number;
  duplicate_groups: number;
  duration_s: number;
  problems?: string[];
}

export interface WorkerStatus {
  running: boolean;
  last_error: string | null;
  pending: number;
}

export async function callWorker<T>(
  method: string,
  params: Record<string, unknown> = {},
): Promise<T> {
  return invoke<T>("worker_request", { method, params });
}

export const projectRoot = () => invoke<string>("project_root");
export const workerStart = () => invoke<string>("worker_start");
export const workerStop = () => invoke<string>("worker_stop");
export const workerStatus = () => invoke<WorkerStatus>("worker_status");
