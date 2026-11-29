import { render, screen, waitFor } from "@testing-library/react";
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

const invokeMock = vi.fn(async (cmd: string, args?: { method?: string; params?: Record<string, unknown> }) => {
  if (cmd === "project_root") return "C:/proj";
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
      }] };
    if (m === "library_item")
      return { ...stats, id: "w0001", derivatives: [], originals: [] };
    if (m === "migration_report") return { ok: true, catalog_rows: 1007, registered: 1007 };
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
});

describe("App shell", () => {
  it("shows all 13 navigation modules", () => {
    render(<App />);
    expect(screen.getByTestId("nav-dashboard")).toBeInTheDocument();
    expect(screen.getByTestId("nav-library")).toBeInTheDocument();
    expect(screen.getByTestId("nav-settings")).toBeInTheDocument();
    for (const id of ["discover", "downloads", "editor", "batch", "duplicates",
      "categories", "collections", "devices", "automation", "reports"]) {
      expect(screen.getByTestId(`nav-${id}`)).toBeInTheDocument();
    }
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
    expect(screen.getByText(/1,007 wallpapers/)).toBeInTheDocument();
  });

  it("shows a phase placeholder for unbuilt modules", async () => {
    render(<App />);
    await userEvent.click(screen.getByTestId("nav-duplicates"));
    expect(await screen.findByText(/planned for Phase 5/)).toBeInTheDocument();
  });
});
