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
  favorite: number;
}

export interface ItemDetail extends WallpaperRow {
  derivatives: WallpaperRow[];
  originals: WallpaperRow[];
  collections: { id: number; name: string }[];
}

export interface CollectionSummary {
  id: number;
  name: string;
  created_at: string;
  count: number;
}

export interface QualityRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  scanned: number;
  invalid: number;
  duration_s: number | null;
  status: string;
}

export interface QualityStatus {
  last_run: QualityRun | null;
  counts: {
    total: number;
    scanned: number;
    invalid: number;
    mismatches: number;
    review: number;
    avg_score: number | null;
  };
  by_issue: Record<string, number>;
}

export interface QualityRow {
  wallpaper_id: string;
  name: string;
  thumb: string;
  category: string;
  file: string;
  width: number | null;
  height: number | null;
  effective_width: number | null;
  effective_height: number | null;
  format: string | null;
  mode: string | null;
  exif_orientation: number | null;
  exif_present: number | null;
  megapixels: number | null;
  aspect: number | null;
  catalog_resolution: string | null;
  measured_resolution: string | null;
  resolution_match: number;
  bytes: number;
  mean_luma: number | null;
  contrast: number | null;
  sharpness: number | null;
  clipping_low: number | null;
  clipping_high: number | null;
  quality_score: number | null;
  device_fit: string | null;
  issues: string[];
  error: string | null;
  scanned_at: string;
}

export interface QualityResults {
  total: number;
  count: number;
  offset: number;
  items: QualityRow[];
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
export const appVersion = () => invoke<string>("app_version");

export interface LibraryStatus {
  root: string;
  configured: boolean;
  has_library: boolean;
  has_database: boolean;
  catalog_count: number | null;
  app_version: string;
}

export const libraryStatus = () => invoke<LibraryStatus>("library_status");
export const librarySelect = (path: string) =>
  invoke<{ root: string; ok: boolean }>("library_select", { path });
export const settingsGet = () => callWorker<Record<string, unknown>>("settings_get");
export const settingsSet = (values: Record<string, unknown>) =>
  callWorker<Record<string, unknown>>("settings_set", values);

export interface CloudCatalog {
  version: number;
  generated: string;
  count: number;
  bytes: number;
  local_version: number | null;
  to_download: number;
  wallpapers_missing: number;
  bytes_to_download: number;
  free_bytes: number;
  required_bytes: number;
  enough_space: boolean;
  size_mismatches: number;
}

export interface CloudJob {
  id: number;
  kind: string;
  status: string;
  catalog_version: number | null;
  total: number;
  done: number;
  failed: number;
  registered: number;
  bytes_total: number;
  bytes_done: number;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface CloudStatus {
  job: CloudJob | null;
  counts: Record<string, number>;
  active: { path: string; bytes: number; bytes_done: number }[];
  failed_items: { path: string; error: string }[];
  errors_total: number;
  registered: number;
}

export interface CloudCheck {
  local_version: number | null;
  remote_version: number;
  update_available: boolean;
  count: number;
  bytes: number;
}

export const cloudCatalog = () => callWorker<CloudCatalog>("cloud_catalog");
export const cloudCheck = () => callWorker<CloudCheck>("cloud_check");
export const cloudStart = () =>
  callWorker<{ job_id: number; total: number; bytes: number; catalog_version: number }>(
    "cloud_start");
export const cloudStatus = (job_id?: number) =>
  callWorker<CloudStatus>("cloud_status", { job_id });
export const cloudPause = (job_id?: number) =>
  callWorker<{ job_id: number; pause_requested: boolean }>("cloud_pause", { job_id });
export const cloudResume = (job_id?: number) =>
  callWorker<{ job_id: number; pending: number }>("cloud_resume", { job_id });
export const cloudCancel = (job_id?: number) =>
  callWorker<{ job_id: number; cancel_requested: boolean }>("cloud_cancel", { job_id });
export const workerStart = () => invoke<string>("worker_start");
export const workerStop = () => invoke<string>("worker_stop");
export const workerStatus = () => invoke<WorkerStatus>("worker_status");

export const favoritesSet = (ids: string[], on: boolean) =>
  callWorker<{ updated: number; favorites: number }>("favorites_set", { ids, on });

export const favoritesToggle = (id: string) =>
  callWorker<{ id: string; favorite: boolean; favorites: number }>("favorites_toggle", { id });

export const collectionsList = () =>
  callWorker<{ collections: CollectionSummary[] }>("collections_list");

export const collectionsCreate = (name: string) =>
  callWorker<CollectionSummary>("collections_create", { name });

export const collectionsDelete = (id: number) =>
  callWorker<{ deleted: boolean; id: number }>("collections_delete", { id });

export const collectionsAdd = (id: number, ids: string[]) =>
  callWorker<{ collection_id: number; added: number; count: number }>("collections_add", { id, ids });

export const collectionsRemove = (id: number, ids: string[]) =>
  callWorker<{ collection_id: number; removed: number; count: number }>("collections_remove", { id, ids });

export const qualityStatus = () => callWorker<QualityStatus>("quality_status");

export const qualityResults = (params: Record<string, unknown> = {}) =>
  callWorker<QualityResults>("quality_results", params);

export const qualityScan = (limit?: number) =>
  callWorker<QualityStatus>("quality_scan", { limit });

export interface DupStatus {
  hashed: number;
  pairs: number;
  exact: number;
  resized: number;
  recompressed: number;
  near: number;
  undecided: number;
  decided: number;
}

export interface DupPair {
  id: number;
  a_id: string;
  b_id: string;
  kind: string;
  distance: number;
  similarity: number;
  decision: string | null;
  keeper: string | null;
  decided_at: string | null;
  a_name: string;
  a_thumb: string;
  a_w: number;
  a_h: number;
  b_name: string;
  b_thumb: string;
  b_w: number;
  b_h: number;
}

export interface DupResults {
  total: number;
  count: number;
  offset: number;
  items: DupPair[];
}

export const duplicatesScan = () => callWorker<DupStatus>("duplicates_scan");
export const duplicatesStatus = () => callWorker<DupStatus>("duplicates_status");
export const duplicatesList = (params: Record<string, unknown> = {}) =>
  callWorker<DupResults>("duplicates_list", params);
export const duplicatesDecide = (id: number, decision: string, keeper?: string) =>
  callWorker<{ id: number; decision: string }>("duplicates_decide", { id, decision, keeper });

export interface MetaStats {
  categories: number;
  subcategories: number;
  scanned: number;
  low_confidence: number;
  queue: number;
  uncategorized: number;
  missing_titles: number;
  manual: number;
}

export interface CategoryRow {
  id: number;
  name: string;
  parent_id: number | null;
  parent: string | null;
  color: string | null;
  count: number;
}

export interface MetaQueueRow {
  wallpaper_id: string;
  confidence: number;
  suggested: string | null;
  reasons: string;
  needs_review: number;
  name: string;
  title: string;
  tags: string;
  category: string;
  category_source: string;
  thumb: string;
  w: number;
  h: number;
}

export interface MetaQueue {
  total: number;
  count: number;
  offset: number;
  items: MetaQueueRow[];
}

export const metadataScan = () => callWorker<MetaStats>("metadata_scan");
export const metadataStats = () => callWorker<MetaStats>("metadata_stats");
export const categoriesList = () =>
  callWorker<{ categories: CategoryRow[] }>("categories_list");
export const categoryCreate = (name: string, parent_id?: number) =>
  callWorker<{ id: number; name: string }>("category_create", { name, parent_id });
export const categoryDelete = (id: number) =>
  callWorker<{ deleted: boolean; id: number }>("category_delete", { id });
export const metadataQueue = (params: Record<string, unknown> = {}) =>
  callWorker<MetaQueue>("metadata_queue", params);
export const metadataUpdate = (id: string, fields: Record<string, string>) =>
  callWorker<{ id: string; category: string; category_source: string; title: string }>(
    "metadata_update", { id, fields });
export const metadataHistory = (id: string) =>
  callWorker<{ history: { field: string; old_value: string; new_value: string; changed_at: string }[] }>(
    "metadata_history", { id });

export interface DeviceMonitor { w: number; h: number; x: number; y: number }
export interface DeviceProfile {
  id: number;
  name: string;
  monitors: DeviceMonitor[];
  width: number;
  height: number;
  aspect: number;
  count: number;
  created_at: string;
}
export interface DeviceSuitItem {
  id: string; name: string; thumb: string; w: number; h: number;
  category: string; aspect: number; score: number; compatible: number;
}
export interface DeviceSuitability {
  profile: DeviceProfile;
  total: number;
  items: DeviceSuitItem[];
}

export const deviceProfiles = () =>
  callWorker<{ profiles: DeviceProfile[] }>("device_profiles");
export const deviceProfileCreate = (name: string, monitors: DeviceMonitor[]) =>
  callWorker<DeviceProfile>("device_profile_create", { name, monitors });
export const deviceProfileDelete = (id: number) =>
  callWorker<{ deleted: boolean }>("device_profile_delete", { id });
export const deviceSuitability = (id: number, limit = 24) =>
  callWorker<DeviceSuitability>("device_suitability", { id, limit });
export const devicePreview = (id: number, wallpaper_id: string) =>
  callWorker<{ path: string; width: number; height: number }>("device_preview", { id, wallpaper_id });

export type EditOp = { op: string; [key: string]: unknown };
export interface EditJob {
  id: number;
  status: string;
  total: number;
  done: number;
  failed: number;
  ops: string;
  sources: string;
  preset: string | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}
export interface EditOutput {
  id: number;
  job_id: number;
  source_id: string;
  output_id: string | null;
  status: string;
  error: string | null;
}
export interface EditStatus {
  job: EditJob;
  outputs: EditOutput[];
}
export interface EditPreset { id: number; name: string; ops: EditOp[]; created_at: string }
export interface PortraitCandidate {
  id: string; name: string; thumb: string; w: number; h: number;
  aspect: number; recommended: number; reason: string;
}

export const editPreview = (id: string, ops: EditOp[]) =>
  callWorker<{ path: string; width: number; height: number }>("edit_preview", { id, ops });
export const editStart = (ids: string[], ops: EditOp[], preset?: string) =>
  callWorker<{ job_id: number; total: number }>("edit_start", { ids, ops, preset });
export const editStatus = (id: number) =>
  callWorker<EditStatus>("edit_status", { id });
export const editJobs = (limit = 20) =>
  callWorker<{ jobs: EditJob[] }>("edit_jobs", { limit });
export const editCancel = (id: number) =>
  callWorker<{ cancelled: boolean }>("edit_cancel", { id });
export const editResume = (id: number) =>
  callWorker<{ job_id: number; total: number }>("edit_resume", { id });
export const editPresets = () =>
  callWorker<{ presets: EditPreset[] }>("edit_presets");
export const editPresetCreate = (name: string, ops: EditOp[]) =>
  callWorker<EditPreset>("edit_preset_create", { name, ops });
export const editPresetDelete = (id: number) =>
  callWorker<{ deleted: boolean }>("edit_preset_delete", { id });
export const editPortraits = (limit = 100) =>
  callWorker<{ total: number; items: PortraitCandidate[] }>("edit_portraits", { limit });

export interface SourceInfo {
  id: string; license: string; restricted: boolean; needs_key: boolean;
  enabled: boolean; reason: string | null;
}
export interface DownloadCandidate {
  url: string; title: string; page: string; license: string;
  w?: number; h?: number;
}
export interface DownloadJob {
  id: number; source: string; query: string; status: string;
  total: number; done: number; failed: number; created_at: string; finished_at: string | null;
}
export interface DownloadItem {
  id: number; job_id: number; url: string; title: string; status: string;
  path: string | null; error: string | null;
}
export interface DownloadStatus { job: DownloadJob; items: DownloadItem[] }
export interface InboxItem {
  id: number; path: string; name: string; md5: string; source: string; page: string;
  license: string; w: number; h: number; bytes: number; status: string;
  duplicate_of: string | null; wallpaper_id: string | null; created_at: string;
}

export const downloadsSources = () =>
  callWorker<{ sources: SourceInfo[] }>("downloads_sources");
export const downloadsSearch = (source: string, query: string, limit = 12) =>
  callWorker<{ source: string; query: string; items: DownloadCandidate[]; license: string }>(
    "downloads_search", { source, query, limit });
export const downloadsEnqueue = (source: string, query: string, limit = 6) =>
  callWorker<{ job_id: number; total: number }>("downloads_enqueue", { source, query, limit });
export const downloadsStatus = (id: number) =>
  callWorker<DownloadStatus>("downloads_status", { id });
export const downloadsJobs = (limit = 20) =>
  callWorker<{ jobs: DownloadJob[] }>("downloads_jobs", { limit });
export const downloadsCancel = (id: number) =>
  callWorker<{ cancelled: boolean }>("downloads_cancel", { id });
export const downloadsResume = (id: number) =>
  callWorker<{ job_id: number }>("downloads_resume", { id });
export const inboxList = (params: Record<string, unknown> = {}) =>
  callWorker<{ total: number; items: InboxItem[] }>("inbox_list", params);
export const inboxImport = (path: string) =>
  callWorker<{ id: number; status: string; duplicate_of: string | null; w: number; h: number }>(
    "inbox_import", { path });
export const inboxApprove = (id: number) =>
  callWorker<{ id: number; wallpaper_id: string; file: string }>("inbox_approve", { id });
export const inboxReject = (id: number) =>
  callWorker<{ id: number; rejected: boolean }>("inbox_reject", { id });

export interface GalleryItem {
  id: string; name: string; thumb: string; file: string; w: number; h: number;
  category: string; resolution: string; similarity?: number; distance?: number;
}

export const gallerySimilar = (id: string, limit = 24) =>
  callWorker<{ items: GalleryItem[]; total: number }>("gallery_similar", { id, limit });
export const galleryRandom = (count = 24, params: Record<string, unknown> = {}) =>
  callWorker<{ items: GalleryItem[] }>("gallery_random", { count, ...params });
export const galleryExport = (id: string) =>
  callWorker<{ path: string; bytes: number; name: string }>("gallery_export", { id });

export interface MaintJob {
  id: number; kind: string; status: string; total: number; done: number;
  failed: number; error: string | null; created_at: string; finished_at: string | null;
}
export interface JobError { id: number; job_id: number; item: string; error: string; created_at: string }
export interface CatalogStatus {
  exists: boolean; db_count: number; catalog_count?: number; generated?: string;
  synced?: boolean; backup?: boolean; error?: string;
}

export const maintenanceRun = (kind: string) =>
  callWorker<{ job_id: number; kind: string }>("maintenance_run", { kind });
export const maintenanceJobs = (limit = 20) =>
  callWorker<{ jobs: MaintJob[] }>("maintenance_jobs", { limit });
export const maintenanceErrors = (job_id?: number) =>
  callWorker<{ errors: JobError[] }>("maintenance_errors", { job_id });
export const catalogStatus = () => callWorker<CatalogStatus>("catalog_status");

export const reportsOverview = () =>
  callWorker<Record<string, unknown>>("reports_overview");
export const reportRows = (kind: string) =>
  callWorker<{ rows: Record<string, unknown>[] }>("report_rows", { kind });
export const reportExport = (kind: string, format: string) =>
  callWorker<{ path: string; rows: number; format: string; kind: string }>(
    "report_export", { kind, format });
export const exportsList = () =>
  callWorker<{ exports: { name: string; bytes: number; modified: string }[] }>("exports_list");
