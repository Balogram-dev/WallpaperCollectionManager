"""Application settings persisted to data/settings.json (created on first use)."""
import json
import sys
from .paths import locate

DEFAULTS = {
    "pythonPath": "",
    "workerPath": "",
    "libraryPath": "",
    "theme": "dark",
    # discovery sources: the app never scrapes, and sources without permitted
    # automated access stay off until the user explicitly enables them
    "downloadSources": {
        "wallhaven": True,
        "hdqwalls": True,
        "unsplash": True,
        "pexels": True,
        "pinterest": False,
        "magnific": False,
        "reddit": False,
        "google": False,
    },
}


def get_settings(root=None) -> dict:
    p = locate(root)["settings"]
    out = dict(DEFAULTS)
    if p.exists():
        try:
            out.update(json.loads(p.read_text(encoding="utf-8")))
        except Exception as e:
            print(f"settings unreadable, using defaults: {e}", file=sys.stderr)
    return out


def set_settings(values: dict, root=None) -> dict:
    p = locate(root)["settings"]
    p.parent.mkdir(parents=True, exist_ok=True)
    merged = {**get_settings(root), **{k: v for k, v in values.items() if k in DEFAULTS}}
    p.write_text(json.dumps(merged, indent=2), encoding="utf-8")
    return merged
