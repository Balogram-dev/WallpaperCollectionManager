# Installation and setup (development)

Prerequisites (already installed on this machine during Phase 1):

- Python 3.12 + Pillow (`pip install -r requirements.txt` into `.venv/`)
- Node 24 + npm 11
- Rust stable-msvc (rustup) + Visual Studio 2022 Build Tools (MSVC linker)
- WebView2 runtime (Windows 11 ships it)

## One-time setup

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd app
npm install
```

## Run the desktop app (dev)

```powershell
cd app
npm run tauri dev
```

The shell auto-spawns the Python worker (`.venv\Scripts\python.exe worker\server.py`)
on first request. No network access is needed at any point after npm install.

## Tests

```powershell
.venv\Scripts\python -m pytest worker\tests -q     # worker protocol + migration engine
cd app && npm test                                  # frontend smoke tests (vitest + RTL)
```

## Production build

```powershell
cd app
npm run tauri build
```

Installer/MSI land in `app\src-tauri\target\release\bundle\`.

## Where things live

| Path | Purpose |
|---|---|
| `Wallpapers/` | the library — production data, app reads only |
| `data/app.db` | SQLite application state (rebuilt by migration) |
| `data/migration-report.json` | latest migration result |
| `data/app.log`, `data/worker.log` | shell and worker logs |
| `Backups/` | `tools/backup.py` snapshots + MD5 manifests |
| `scratch/inventory.json` | provenance record of all 1010 source files (precious — never overwrite) |
