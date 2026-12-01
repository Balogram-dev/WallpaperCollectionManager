# Wallpaper Collection Manager

A Windows-first desktop application for managing, browsing, and processing an
offline wallpaper library (baseline: 1007 cataloged images, 991 originals +
16 landscape derivatives, ~1.16 GB), built on top of the existing tested
processing pipeline.

- **Desktop app**: Tauri 2 + React + TypeScript + Tailwind (`app/`)
- **Processing engine**: Python worker, JSON-over-stdio (`worker/`)
- **Library**: `Wallpapers/` — production data and the system of record; the app reads it, never writes it
- **Legacy pipeline**: `tools/` — scan → build → gallery → QA (guarded, provenance; rebuilds require restored sources)
- **Offline HTML gallery**: `index.html` + `Wallpapers/Previews/gallery.html` (kept functional, independent of the app)

## Status

| Phase | Scope | State |
|---|---|---|
| 0 | Audit, backup, planning | ✅ done |
| 1 | App foundation (shell, worker, settings, dashboard) | ✅ done |
| 2 | Library integration (SQLite import, relationships) | ✅ done |
| 3 | Dashboard, library browser, multi-select, favorites, collections | ✅ done |
| 4 | Image scanning, quality analysis, EXIF, device fit, review queue | ✅ done |
| 5 | Duplicate detection (exact + perceptual, review decisions) | ✅ done |
| 6 | Classification, categories/subcategories, metadata review | ✅ done |
| 7 | Device/multi-monitor profiles, suitability, previews | ✅ done |
| 8 | Editor Studio + batch jobs (progress, cancel, resume, presets) | ✅ done |
| 9 | Discovery adapters, download queue, inbox approval, manual import | ✅ done |
| 10 | Gallery: similar, random, fullscreen, compare, device preview, export | ✅ done |
| 11 | Automation: inbox validation, thumbnail repair, catalog sync, recovery | ✅ done |
| 12 | Reports, analytics, CSV/JSON exports | ✅ done |
| 13 | Packaging: icons, bundle config, build scripts, release docs | ✅ config (installer build pending) |

## Quick start

See [docs/setup.md](docs/setup.md). In short:

```powershell
python -m venv .venv && .venv\Scripts\pip install -r requirements.txt
cd app && npm install && npm run tauri dev
```

## Documentation

- [docs/architecture.md](docs/architecture.md) — components, protocol, compatibility decisions
- [docs/setup.md](docs/setup.md) — install, run, test, build
- [docs/backup.md](docs/backup.md) — snapshot/recovery procedures and known hazards

## Safety rules baked into the project

1. Originals are never overwritten or deleted by any tool in this repo.
2. Edits produce separate derivatives linked to their original.
3. Nothing runs against the library without a snapshot (`tools/backup.py`).
4. The legacy rebuild (`tools/build.py`) refuses stale inventories: it hard-fails
   if any inventory source is missing, and refuses a rebuild that would shrink
   the library (`--force` overrides only the shrink check).
5. New wallpapers are added incrementally (app/worker import), never by
   rebuilding from the remaining staging files — `Wallpapers/` is canonical.
