# Release & packaging (Phase 13-14)

## Artifacts

| Artifact | Path | Status |
| --- | --- | --- |
| Web assets | `app/dist/` | built by `npm run build` |
| Python worker | `dist/wallpaper-worker.exe` | via PyInstaller (`worker.spec`) |
| Staged worker | `app/src-tauri/binaries/wallpaper-worker-x86_64-pc-windows-msvc.exe` | copied by `scripts/build_worker.ps1` |
| Installer | `app/src-tauri/target/release/bundle/nsis/*.exe` | via `npm run tauri build -- --bundles nsis` |
| Icons | `app/src-tauri/icons/` | generated (32/128/256 PNG + ICO) |

## Build

One shot (tests, frontend build, worker, installer):

```powershell
scripts\build_installer.ps1
```

or step by step:

```powershell
.venv\Scripts\python -m pytest worker/tests -q
cd app; npm test; npm run build; cd ..
scripts\build_worker.ps1
cd app
npm run tauri build -- --bundles nsis
```

## Worker launch (Phase 14)

`worker_start` resolves the worker in this order:

1. dev checkout — `root\.venv\Scripts\python.exe root\worker\server.py`
2. installed build — the frozen exe bundled as a resource at
   `<install>\binaries\wallpaper-worker-x86_64-pc-windows-msvc.exe`

Both paths get `WALLPAPER_ROOT=<root>` in the environment; the worker reads it
in `worker/engine/paths.py` (falling back to its own location for dev runs).

Project root resolution: walk up from the exe for `worker\server.py` +
`Wallpapers\`, then fall back to `%USERPROFILE%\Documents\Projects\WallpaperCollectionManager`
(the current library home), then the process cwd.

## Known limitations

- The installer does not ship the library; a profile without
  `Documents\Projects\WallpaperCollectionManager` starts with the worker up but
  the engine reporting `NOT_READY` until a library exists there. First-run
  library import/location picker is still open.
- The staged worker is a bundle *resource*, not a Tauri `externalBin` sidecar;
  switch `tauri.conf.json` when the sidecar API is preferred.

## Verification checklist

- [x] `pytest worker/tests` green (38)
- [x] `npm test` and `npm run build` green
- [x] Frozen worker answers `version`/`dashboard_stats` with `WALLPAPER_ROOT` set
- [ ] App launches, worker status is online, library shows 1007 items
- [ ] Settings → migration report matches the catalog
- [ ] Scan, duplicates, editor, downloads, reports smoke-tested
- [ ] Installer installs on a clean Windows profile and the worker starts
- [ ] Uninstall leaves `Documents\Projects\WallpaperCollectionManager` intact
