"""Project path resolution. All engine functions take an optional root override
so tests can run against a synthetic mini-library."""
from pathlib import Path


def locate(root: Path | None = None) -> dict:
    root = (root or Path(__file__).resolve().parents[2]).resolve()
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
