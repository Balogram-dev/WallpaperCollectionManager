import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const stats = {
  total: 1007,
  originals: 991,
  converted: 16,
  by_resolution: { "8K": 28, "4K": 219, "Full-HD": 400, "Other-Resolutions": 360 },
  by_orientation: { Landscape: 626, Portrait: 374, "Ultra-Wide": 7 },
  by_device: { "Desktop-Landscape": 606, "Portrait-Mobile": 374 },
  by_category: { Nature: 173, Anime: 166 },
  by_format: { JPG: 842, PNG: 123, WEBP: 42 },
  storage_bytes: 1161900940,
  categories: 18,
  manual_categories: 392,
  favorites: 0,
  collections: 0,
  duplicate_candidates: 16,
  missing_titles: 363,
  review_queue: 15,
};

const qualityStatusPayload = {
  last_run: {
    id: 1, started_at: "2026-11-30T01:00:00", finished_at: "2026-11-30T01:00:04",
    scanned: 1007, invalid: 0, duration_s: 4.2, status: "done",
  },
  counts: { total: 1007, scanned: 1007, invalid: 0, mismatches: 0, review: 5, avg_score: 75.2 },
  by_issue: { soft: 5 },
};

const qualityRow = {
  wallpaper_id: "w0001", name: "x.jpg", thumb: "Wallpapers/Previews/Thumbs/w0001.jpg",
  category: "Nature", file: "Desktop-Landscape/Full-HD/x.jpg",
  width: 1920, height: 1080, effective_width: 1920, effective_height: 1080,
  format: "JPG", mode: "RGB", exif_orientation: 1, exif_present: 0,
  megapixels: 2.07, aspect: 1.778, catalog_resolution: "Full-HD",
  measured_resolution: "Full-HD", resolution_match: 1, bytes: 123456,
  mean_luma: 120, contrast: 40, sharpness: 50, clipping_low: 0, clipping_high: 0,
  quality_score: 82, device_fit: "desktop 1080p", issues: [], error: null,
  scanned_at: "2026-11-30T01:00:00",
};

let libraryStatusPayload: Record<string, unknown> = {
  root: "C:/proj",
  configured: true,
  has_library: true,
  has_database: true,
  catalog_count: 1007,
  app_version: "1.0.0",
};

const cloudCatalogPayload = {
  version: 1, generated: "2026-12-01T00:00:00Z", count: 1007, bytes: 1161900940,
  local_version: null, to_download: 2008, wallpapers_missing: 1007,
  bytes_to_download: 1200000000, free_bytes: 100000000000, required_bytes: 2400000000,
  enough_space: true, size_mismatches: 0,
};

const invokeMock = vi.fn(async (cmd: string, args?: { method?: string; params?: Record<string, unknown> }) => {
  if (cmd === "project_root") return "C:/proj";
  if (cmd === "app_version") return "1.0.0";
  if (cmd === "library_status") return libraryStatusPayload;
  if (cmd === "worker_status") return { running: true, last_error: null, pending: 0 };
  if (cmd === "worker_request") {
    const m = args?.method ?? "";
    if (m === "dashboard_stats") return stats;
    if (m === "library_query")
      return { total: 1007, count: 1, offset: 0, items: [{
        id: "w0001", file: "Wallpapers/Desktop-Landscape/Full-HD/x.jpg", name: "x.jpg",
        category: "Nature", category_source: "auto", tags: "", resolution: "Full-HD",
        w: 1920, h: 1080, orientation: "Landscape", aspect: 1.778, aspect_label: "1920:1080",
        format: "JPG", bytes: 123456, title: "", source: "", pin: "", status: "Original",
        device: "Desktop-Landscape", slug: "x", thumb: "Wallpapers/Previews/Thumbs/w0001.jpg",
        favorite: 0,
      }] };
    if (m === "collections_list")
      return { collections: [
        { id: 1, name: "Evening", created_at: "2026-11-30T00:00:00", count: 1 },
      ] };
    if (m === "collections_create")
      return { id: 2, name: "New", created_at: "2026-11-30T00:00:00", count: 0 };
    if (m === "collections_delete") return { deleted: true, id: 1 };
    if (m === "favorites_set") return { updated: 1, favorites: 1 };
    if (m === "favorites_toggle") return { id: "w0001", favorite: true, favorites: 1 };
    if (m === "quality_status" || m === "quality_scan") return qualityStatusPayload;
    if (m === "quality_results")
      return { total: 1, count: 1, offset: 0, items: [qualityRow] };
    if (m === "duplicates_status" || m === "duplicates_scan")
      return { hashed: 1007, pairs: 12, exact: 3, resized: 4, recompressed: 3, near: 2, undecided: 10, decided: 2 };
    if (m === "duplicates_list")
      return { total: 1, count: 1, offset: 0, items: [{
        id: 1, a_id: "w0001", b_id: "w0002", kind: "exact", distance: 3,
        similarity: 95.3, decision: null, keeper: null, decided_at: null,
        a_name: "a.jpg", a_thumb: "Wallpapers/Previews/Thumbs/w0001.jpg", a_w: 1920, a_h: 1080,
        b_name: "b.jpg", b_thumb: "Wallpapers/Previews/Thumbs/w0002.jpg", b_w: 1920, b_h: 1080,
      }] };
    if (m === "duplicates_decide") return { id: 1, decision: "keep_both" };
    if (m === "metadata_stats" || m === "metadata_scan")
      return { categories: 18, subcategories: 1, scanned: 1007, low_confidence: 4, queue: 4, uncategorized: 15, missing_titles: 363, manual: 392 };
    if (m === "categories_list")
      return { categories: [{ id: 1, name: "Nature", parent_id: null, parent: null, color: null, count: 173 }] };
    if (m === "metadata_queue")
      return { total: 1, count: 1, offset: 0, items: [{
        wallpaper_id: "w0001", confidence: 0.3, suggested: "Nature", reasons: "sunset",
        needs_review: 1, name: "x.jpg", title: "", tags: "", category: "Uncategorized",
        category_source: "auto", thumb: "Wallpapers/Previews/Thumbs/w0001.jpg", w: 1920, h: 1080,
      }] };
    if (m === "metadata_update")
      return { id: "w0001", category: "Nature", category_source: "manual", title: "x" };
    if (m === "device_profiles")
      return { profiles: [{ id: 1, name: "4K Desktop", monitors: [{ w: 3840, h: 2160, x: 0, y: 0 }], width: 3840, height: 2160, aspect: 1.778, count: 1, created_at: "2026-11-30" }] };
    if (m === "device_suitability")
      return { profile: { id: 1, name: "4K Desktop", monitors: [], width: 3840, height: 2160, aspect: 1.778, count: 1, created_at: "2026-11-30" }, total: 1, items: [{ id: "w0001", name: "x.jpg", thumb: "Wallpapers/Previews/Thumbs/w0001.jpg", w: 1920, h: 1080, category: "Nature", aspect: 1.778, score: 64, compatible: 0 }] };
    if (m === "edit_presets" || m === "edit_jobs") return { presets: [], jobs: [] };
    if (m === "edit_portraits") return { total: 0, items: [] };
    if (m === "downloads_sources")
      return { sources: [{ id: "wallhaven", license: "Wallhaven license", restricted: false, needs_key: false, enabled: true, reason: null }] };
    if (m === "inbox_list") return { total: 0, items: [] };
    if (m === "downloads_jobs") return { jobs: [] };
    if (m === "maintenance_jobs" || m === "maintenance_errors")
      return { jobs: [], errors: [] };
    if (m === "catalog_status")
      return { exists: true, db_count: 8, catalog_count: 8, generated: "2026-11-30", synced: true, backup: true };
    if (m === "reports_overview")
      return { library: { total: 8, bytes: 1024 ** 3, tiers: { "8K": 1, "4K": 2 }, status: {}, orientation: { Portrait: 1 } }, categories: { Nature: 8 }, duplicates: { pairs: 0, decided: 0 }, quality: { avg_score: 70, review: 0 }, metadata: {}, processing: {}, inbox_pending: 0 };
    if (m === "report_rows") return { rows: [{ id: "w0001", name: "x.jpg" }] };
    if (m === "exports_list") return { exports: [] };
    if (m === "library_item")
      return { ...stats, id: "w0001", favorite: false, collections: [], derivatives: [], originals: [] };
    if (m === "migration_report") return { ok: true, catalog_rows: 1007, registered: 1007 };
    if (m === "cloud_catalog") return cloudCatalogPayload;
    if (m === "cloud_status") return { job: null, counts: {}, active: [], failed_items: [], errors_total: 0, registered: 0 };
  }
  return {};
});

vi.mock("@tauri-apps/api/core", () => ({
  invoke: (cmd: string, args?: { method?: string; params?: Record<string, unknown> }) =>
    invokeMock(cmd, args),
  convertFileSrc: (p: string) => `asset://localhost/${encodeURIComponent(p)}`,
}));

beforeEach(() => {
  invokeMock.mockClear();
  localStorage.clear();
  libraryStatusPayload = {
    root: "C:/proj",
    configured: true,
    has_library: true,
    has_database: true,
    catalog_count: 1007,
    app_version: "1.0.0",
  };
});

describe("App shell", () => {
  it("shows all navigation modules", () => {
    render(<App />);
    expect(screen.getByTestId("nav-dashboard")).toBeInTheDocument();
    expect(screen.getByTestId("nav-library")).toBeInTheDocument();
    expect(screen.getByTestId("nav-settings")).toBeInTheDocument();
    for (const id of ["discover", "editor", "batch", "duplicates",
      "categories", "collections", "devices", "automation", "reports"]) {
      expect(screen.getByTestId(`nav-${id}`)).toBeInTheDocument();
    }
  });

  it("opens Setup when this PC has no library yet", async () => {
    libraryStatusPayload = {
      ...libraryStatusPayload,
      configured: false,
      has_library: false,
      has_database: false,
      catalog_count: null,
    };
    render(<App />);
    expect(await screen.findByText(/Download the collection/i)).toBeInTheDocument();
    expect(screen.getByText(/Choose folder/i)).toBeInTheDocument();
    expect(screen.queryByTestId("nav-dashboard")).not.toBeInTheDocument();
    // the plan comes from the worker/online catalog, never from hardcoded numbers
    expect(await screen.findByText(/Catalog v1/)).toBeInTheDocument();
    expect(await screen.findByText(/1,007 wallpapers/)).toBeInTheDocument();
  });

  it("renders dashboard stats from the worker (no hardcoded numbers)", async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByText("1,007")).toBeInTheDocument());
    expect(screen.getByText("991")).toBeInTheDocument();
    expect(screen.getAllByText("16").length).toBeGreaterThanOrEqual(2);
  });

  it("opens the library and lists wallpapers from the worker", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-library"));
    await waitFor(() => expect(screen.getByTestId("card-w0001")).toBeInTheDocument());
    // the sidebar shows the catalog count too, so scope the assertion to the page
    expect(within(document.querySelector("main") as HTMLElement)
      .getByText(/1,007 wallpapers/)).toBeInTheDocument();
  });

  it("renders reports and exports", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-reports"));
    expect(await screen.findByText("Reports & analytics")).toBeInTheDocument();
    expect(await screen.findByText("Wallpapers")).toBeInTheDocument();
    expect(screen.getByText("CSV")).toBeInTheDocument();
  });

  it("resolves thumbnails through the asset protocol and falls back to a placeholder", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-library"));
    const card = await screen.findByTestId("card-w0001");
    const img = within(card).getByAltText("x.jpg");
    expect(img.getAttribute("src")).toContain(encodeURIComponent("Previews/Thumbs/w0001.jpg"));
    fireEvent.error(img);
    expect(await within(card).findByLabelText(/thumbnail unavailable/)).toBeInTheDocument();
  });

  it("opens a larger preview from a thumbnail", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-library"));
    const card = await screen.findByTestId("card-w0001");
    await userEvent.click(within(card).getByLabelText("Preview x.jpg"));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveAttribute("aria-label", "Preview x.jpg");
    expect(within(dialog).getByAltText("x.jpg").getAttribute("src")).toContain(
      encodeURIComponent("Desktop-Landscape/Full-HD/x.jpg"),
    );
    await userEvent.click(within(dialog).getByLabelText("Close preview"));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("switches grid/list views without losing state and remembers the choice", async () => {
    const { unmount } = render(<App />);
    await userEvent.click(screen.getByTestId("nav-library"));
    await screen.findByTestId("card-w0001");
    const search = screen.getByPlaceholderText(/Search filename/);
    await userEvent.type(search, "nat");

    await userEvent.click(screen.getByLabelText("List view"));
    expect(screen.getByText("Filename")).toBeInTheDocument();
    expect(screen.getByText("Dimensions")).toBeInTheDocument();
    expect(search).toHaveValue("nat");
    expect(localStorage.getItem("library-view")).toBe("list");

    await userEvent.click(screen.getByLabelText("Grid view"));
    expect(localStorage.getItem("library-view")).toBe("grid");
    expect(screen.getByPlaceholderText(/Search filename/)).toHaveValue("nat");

    await userEvent.click(screen.getByLabelText("List view"));
    unmount();
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-library"));
    await screen.findByTestId("card-w0001");
    expect(screen.getByLabelText("List view")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Filename")).toBeInTheDocument();
  });

  it("multi-selects a card and shows the selection actions", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-library"));
    const card = await screen.findByTestId("card-w0001");
    await userEvent.click(within(card).getByLabelText("Select"));
    expect(await screen.findByText("1 selected")).toBeInTheDocument();
    expect(screen.getByText("Clear")).toBeInTheDocument();
  });

  it("sends favorite=true when the favorites filter is enabled", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-library"));
    await screen.findByTestId("card-w0001");
    await userEvent.click(screen.getByLabelText("Show favorites only"));
    await waitFor(() => {
      const calls = invokeMock.mock.calls.filter(
        ([cmd, args]) => cmd === "worker_request" && args?.method === "library_query",
      );
      expect(calls[calls.length - 1]?.[1]?.params?.favorite).toBe(true);
    });
  });

  it("renders the collections page", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-collections"));
    expect(await screen.findByText("Evening")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("New collection name")).toBeInTheDocument();
  });

  it("renders the quality scan summary and rows", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-quality"));
    expect(await screen.findByText("Quality scan")).toBeInTheDocument();
    expect(await screen.findByText("1,007 / 1,007")).toBeInTheDocument();
    expect(screen.getByText("Review queue")).toBeInTheDocument();
    expect(await screen.findByTestId("quality-w0001")).toBeInTheDocument();
  });

  it("renders duplicate pairs with decisions", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-duplicates"));
    expect(await screen.findByText("Duplicate review")).toBeInTheDocument();
    expect(await screen.findByTestId("dup-1")).toBeInTheDocument();
    expect(screen.getByText("95.3% similar")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Keep both" })[0]);
    await waitFor(() => {
      const calls = invokeMock.mock.calls.filter(
        ([cmd, args]) => cmd === "worker_request" && args?.method === "duplicates_decide",
      );
      expect(calls.length).toBeGreaterThan(0);
    });
  });

  it("renders categories and the classification queue", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-categories"));
    expect(await screen.findByText("Classification review")).toBeInTheDocument();
    expect((await screen.findAllByText("Nature")).length).toBeGreaterThan(0);
    expect(screen.getByPlaceholderText("New category")).toBeInTheDocument();
  });

  it("renders device profiles and suitability", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-devices"));
    expect(await screen.findByText("Device profiles")).toBeInTheDocument();
    expect((await screen.findAllByText("4K Desktop")).length).toBeGreaterThan(0);
    expect(screen.getByPlaceholderText("New profile name")).toBeInTheDocument();
  });

  it("renders the editor and batch studios", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-editor"));
    expect((await screen.findAllByText("Editor Studio")).length).toBeGreaterThan(0);
    expect(screen.getByText("Operations")).toBeInTheDocument();
    await userEvent.click(screen.getByTestId("nav-batch"));
    expect((await screen.findAllByText("Batch Processing")).length).toBeGreaterThan(0);
    expect(screen.getByText("Job history")).toBeInTheDocument();
  });

  it("renders discovery sources and the inbox", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-discover"));
    expect(await screen.findByText("Discovery & inbox")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Search…")).toBeInTheDocument();
    expect(screen.getByText(/Inbox \(0 pending\)/)).toBeInTheDocument();
  });

  it("renders the gallery browser", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-gallery"));
    expect(await screen.findByText("Random")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Search…")).toBeInTheDocument();
  });

  it("renders automation maintenance actions", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-automation"));
    expect(await screen.findByText("Automation & maintenance")).toBeInTheDocument();
    expect(screen.getByText("Validate inbox")).toBeInTheDocument();
    expect(screen.getByText("Catalog sync")).toBeInTheDocument();
  });
});
