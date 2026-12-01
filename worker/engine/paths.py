"""Project path resolution. All engine functions take an optional root override
so tests can run against a synthetic mini-library."""
import os
from pathlib import Path


def locate(root: Path | None = None) -> dict:
    if root is None:
        env = os.environ.get("WALLPAPER_ROOT")
        root = Path(env) if env else Path(__file__).resolve().parents[2]
    root = Path(root).resolve()
    lib = root / "Wallpapers"
    return {
        "root": root,
        "library": lib,
        "catalog": lib / "Wallpaper-Catalog" / "catalog.json",
        "data": root / "data",
        "db": root / "data" / "app.db",
        "overrides": root / "scratch" / "overrides.json",
        "settings": root / "data" / "settings.json",
        "worker_log": root / "data" / "worker.log",
    }
