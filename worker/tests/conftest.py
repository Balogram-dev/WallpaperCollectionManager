import hashlib
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def make_library(root: Path, rows=None, images=None) -> Path:
    """Build a small migrated library. `images` maps rel path -> PIL image;
    `rows` maps rel path -> catalog overrides. Defaults cover most test needs."""
    lib = root / "Wallpapers"
    for d in ("Desktop-Landscape/Full-HD", "Desktop-Landscape/4K",
              "Portrait-Mobile/4K", "Previews/Thumbs", "Wallpaper-Catalog"):
        (lib / d).mkdir(parents=True, exist_ok=True)
    if images is None:
        base = Image.effect_noise((1920, 1080), 90).convert("RGB")
        portrait = Image.effect_noise((1080, 1920), 90).convert("RGB")
        images = {
            "Desktop-Landscape/Full-HD/alpha.jpg": base,
            "Desktop-Landscape/Full-HD/alpha-copy.jpg": base.copy(),
            "Desktop-Landscape/Full-HD/alpha-small.jpg": base.resize((960, 540)),
            "Desktop-Landscape/Full-HD/alpha-recomp.jpg": base.copy(),
            "Desktop-Landscape/Full-HD/flat.jpg": Image.new("RGB", (1280, 720), (128, 128, 128)),
            "Portrait-Mobile/4K/phone.jpg": portrait,
            "Desktop-Landscape/4K/mountain-sunset.jpg": Image.effect_noise((2560, 1440), 70).convert("RGB"),
            "Desktop-Landscape/4K/sports-car.jpg": Image.effect_noise((2560, 1440), 70).convert("RGB"),
        }
    overrides = rows or {}
    rows = []
    for i, (rel, img) in enumerate(images.items(), 1):
        p = lib / rel
        img.save(p, "JPEG", quality=40 if "recomp" in rel else 95)
        w, h = img.size
        row = {
            "id": f"w{i:04d}", "file": rel, "name": Path(rel).name,
            "category": "Nature", "tags": "", "resolution": "4K" if max(w, h) >= 2560 else "Full-HD",
            "w": w, "h": h, "orientation": "Portrait" if h > w else "Landscape",
            "aspect": round(w / h, 3), "aspect_label": f"{w}:{h}", "format": "JPG",
            "bytes": p.stat().st_size, "title": Path(rel).stem.replace("-", " ").title(),
            "source": "https://example.com/x.jpg", "pin": "https://pinterest.com/pin/1/",
            "status": "Original", "device": "Portrait-Mobile" if h > w else "Desktop-Landscape",
            "slug": Path(rel).stem,
        }
        row.update(overrides.get(rel, {}))
        rows.append(row)
        img.resize((48, 32)).save(lib / f"Previews/Thumbs/w{i:04d}.jpg", "JPEG")
    (lib / "Wallpaper-Catalog" / "catalog.json").write_text(json.dumps({
        "generated": "test", "count": len(rows), "wallpapers": rows, "duplicate_groups": [],
    }), encoding="utf-8")
    from engine.migrate import migrate_library
    migrate_library(root)
    return root


@pytest.fixture()
def lib_root(tmp_path):
    return make_library(tmp_path)


def file_md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()
