# PyInstaller spec for the Python worker (Phase 13/14).
# Build:  .venv\Scripts\python -m PyInstaller worker.spec --clean --noconfirm
# Output: dist/wallpaper-worker.exe  (bundled as a Tauri resource under app/src-tauri/binaries)
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

# engine lives under worker/ and server.py imports it as a top-level package
worker_dir = os.path.join(SPECPATH, "worker")  # noqa: F821 — provided by PyInstaller
sys.path.insert(0, worker_dir)

hidden = collect_submodules("PIL") + collect_submodules("engine")

a = Analysis(
    ["worker/server.py"],
    pathex=[worker_dir],
    binaries=[],
    datas=[],
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="wallpaper-worker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
)
