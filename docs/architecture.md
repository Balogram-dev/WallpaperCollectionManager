# Architecture

Wallpaper Collection Manager — Windows-first desktop application for managing an
offline wallpaper library (current baseline: **1007 cataloged images**, 991
originals + 16 landscape derivatives, ~1.16 GB).

## Components

```
┌──────────────────────────────────────────────────────────┐
│  app/  Tauri 2 shell (Rust) + React/TS/Vite/Tailwind UI  │
│  - navigation, theme, settings, error surfaces           │
│  - worker process ownership (spawn / request / stop)     │
└───────────────┬──────────────────────────────────────────┘
                │ newline-delimited JSON over stdio
┌───────────────▼──────────────────────────────────────────┐
│  worker/  Python 3.12 processing engine                  │
│  - engine/: pure, testable functions (paths, settings,   │
│    migrate, queries) — library reads only                │
│  - server.py: request dispatch loop                      │
└───────────────┬──────────────────────────────────────────┘
                │ reads
┌───────────────▼──────────────────────────────────────────┐
│  Wallpapers/   production library (NEVER written by app) │
│  data/         app.db (SQLite) + settings.json + logs    │
│  tools/        legacy pipeline (provenance; guarded)     │
│  scratch/      staging, manifests, inventory.json        │
└──────────────────────────────────────────────────────────┘
```

## Decisions that affect compatibility with the existing library

1. **The existing HTML gallery stays untouched and functional** (`index.html`,
   `Wallpapers/Previews/gallery.html`). The desktop app never writes into
   `Wallpapers/`.
2. **CSV/JSON catalogs remain the portable source of truth** for library facts.
   `data/app.db` is application state (registered wallpapers with computed
   identity, relationships, duplicate records, later: favorites, collections,
   jobs, edit history). Re-running migration rebuilds it from the catalog.
3. **Identity = content MD5.** The catalog has no md5 column; the migration
   computes one per file. Display IDs (`wNNNN`) are kept from the catalog.
   Category overrides (`scratch/overrides.json`, 393 MD5-keyed) are applied on
   import and marked `category_source='manual'`.
4. **Original ↔ derivative relationships are derived and verified**: every
   `Converted` row must match exactly one `Original` row by
   slug + source URL + pin. Migration fails loudly otherwise (16/16 currently).
5. **Rotation vs landscape conversion will be separate operations** (Phase 8).
   Normal portraits are never rotated sideways; only genuine EXIF/sideways
   cases are corrected, and the blurred-background extension always keeps the
   subject upright.
6. **`Wallpapers/` is the system of record; the legacy pipeline is frozen for
   growth.** `build.py` hard-fails if any inventory source path is missing, and
   refuses a rebuild that would shrink the library (`--force` overrides only the
   shrink check). Reason: the 637 original Pinterest staging files were deleted
   after dedupe, so a naive `scan.py → build.py` run would rebuild ~370 images
   from `scratch/new` only and destroy the 1007-image library. Add new
   wallpapers through the app/worker import path (incremental append), not a
   full rebuild; a rebuild requires restoring the sources first.

## Worker protocol

Request: `{"id": <int>, "method": "<name>", "params": {...}}`
Response: `{"id": <int>, "ok": true, "result": {...}}` or
`{"id": <int>, "ok": false, "error": {"code": "...", "message": "..."}}`

Methods (Phase 1–4): `ping`, `version`, `shutdown`, `settings_get`,
`settings_set`, `migrate_library`, `migration_report`, `dashboard_stats`,
`library_query`, `library_item`, `favorites_set`, `favorites_toggle`,
`collections_list`, `collections_create`, `collections_rename`,
`collections_delete`, `collections_add`, `collections_remove`,
`quality_scan`, `quality_status`, `quality_results`.

`library_query` accepts `q`, `category`, `status`, `resolution`, `orientation`,
`device`, `favorite`, `collection_id`, `sort` (`name|pixels|kb|cat`), `order`,
`limit` (max 1000) and `offset`. Rows carry a computed `favorite` flag.
`library_item` adds `favorite`, `collections`, `originals` and `derivatives`.

## User data (Phase 3)

Favorites and collections live in `favorites`, `collections` and
`collection_items` inside `data/app.db`. `migrate_library` stashes those tables
before rebuilding the database and restores only rows whose wallpapers still
exist, so a re-import never loses user organization.

## Quality scan (Phase 4)

`quality_scan` opens every library file read-only, measures real dimensions,
EXIF orientation, format/mode and quality metrics (sharpness, contrast, mean
luma, clipping) on a ≤1024px grayscale copy, and stores one row per wallpaper in
`scan_results`. Resolution tiers are recomputed from measured pixels, never from
filenames; `resolution_mismatch` and `dimensions_changed` flag catalog drift.

`review=1` is set only for actionable defects: invalid file, resolution
mismatch, changed dimensions, soft, over-bright, low contrast or highlight
clipping. Dark/low-key art, sources below 1080p and EXIF rotation are recorded
as informational issues but stay out of the review queue. Scan results are
derived data: they are recreated by a scan and are not preserved across a
library migration.

The Rust shell spawns `worker/server.py` with the project venv's python on
demand, matches responses by id, routes errors to the UI, and logs stderr to
`data/app.log`. One bad request never kills the worker; an exit fails all
in-flight requests with a clear error.

## Error and logging strategy

- Python worker: `data/worker.log` (stdlib logging).
- Shell: `data/app.log` (worker stderr, spawn/stop events).
- UI: inline error states per page; top-level worker banner.

## What is intentionally not here yet

Discover/Downloads (P9), Editor Studio/Batch (P8), Duplicates UI (P5),
Categories (P6), Collections (P3), Devices (P7), Automation (P11), Reports
(P12) — placeholders mark their planned phase. Phase order exists so the
tested processing engine lands before any interface that uses it.


## Phases 5–12 modules

`duplicates`, `metadata`, `devices`, `editor`, `downloads`, `gallery`,
`automation` and `reports` each own their tables and worker methods. Long
operations (batch editing, downloads, maintenance) run on worker threads and
are polled; `recover()` marks jobs interrupted by a worker crash. The catalog is
regenerated from the database by the `catalog` maintenance job, with a backup.
