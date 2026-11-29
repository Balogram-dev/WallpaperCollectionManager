"""Migration engine test against a synthetic mini-library (4 rows, 1 conversion)."""
import json
import sqlite3
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.migrate import migrate_library  # noqa: E402


def make_lib(root: Path) -> Path:
    lib = root / "Wallpapers"
    for d in ("Portrait-Mobile/4K", "Desktop-Landscape/Full-HD",
              "Landscape-Converted", "Previews/Thumbs", "Wallpaper-Catalog"):
        (lib / d).mkdir(parents=True, exist_ok=True)
    files = {
        "Portrait-Mobile/4K/test-anime-portrait-4k.jpg": (600, 900),
        "Landscape-Converted/test-anime-landscape-4k-converted.jpg": (1280, 720),
        "Desktop-Landscape/Full-HD/test-nature-landscape-fhd.jpg": (640, 360),
    }
    rows = []
    src_pin = {"source": "https://example.com/x.jpg", "pin": "https://pinterest.com/pin/1/"}
    for rel, (w, h) in files.items():
        p = lib / rel
        Image.new("RGB", (w, h), (120, 30, 30)).save(p, "JPEG")
        slug = "test-anime" if "test-anime" in rel else "test-nature"
        rows.append({
            "id": f"w{len(rows)+1:04d}", "file": rel, "name": Path(rel).name,
            "category": "Anime" if "anime" in slug else "Nature", "tags": "",
            "resolution": "4K" if "4K" in rel else "Full-HD",
            "w": w, "h": h, "orientation": "Portrait" if h > w else "Landscape",
            "aspect": round(w / h, 3), "aspect_label": f"{w}:{h}", "format": "JPG",
            "bytes": p.stat().st_size, "title": "Test", **src_pin,
            "status": "Converted" if "Converted" in rel else "Original",
            "device": "Portrait-Mobile" if h > w else "Landscape-Converted",
            "slug": slug,
        })
    for i in range(1, len(rows) + 1):
        Image.new("RGB", (48, 32), (10, 10, 10)).save(lib / f"Previews/Thumbs/w{i:04d}.jpg", "JPEG")
    (lib / "Wallpaper-Catalog" / "catalog.json").write_text(json.dumps({
        "generated": "test", "count": len(rows), "wallpapers": rows,
        "duplicate_groups": [{"kept": rows[0]["file"], "dropped": ["scratch/new/dup.jpg"]}],
    }), encoding="utf-8")
    # override md5 -> category for the first row's content
    import hashlib
    digest = hashlib.md5((lib / rows[0]["file"]).read_bytes()).hexdigest()
    (root / "scratch").mkdir(exist_ok=True)
    (root / "scratch" / "overrides.json").write_text(json.dumps({digest: "Cars"}), encoding="utf-8")
    return root


def test_migrate_mini_library(tmp_path):
    make_lib(tmp_path)
    report = migrate_library(tmp_path)
    assert report["ok"], report
    assert report["registered"] == 3
    assert report["relationships"] == report["converted_rows"] == 1
    assert report["overrides_applied"] == 1
    assert report["missing_thumbnails"] == []
    assert report["problem_count"] == 0

    con = sqlite3.connect(tmp_path / "data" / "app.db")
    w = dict(zip(("id", "cat", "src"), con.execute(
        "SELECT id, category, category_source FROM wallpapers WHERE status='Original' "
        "AND slug='test-anime'").fetchone()))
    assert w["cat"] == "Cars" and w["src"] == "manual"
    rel = con.execute("SELECT original_id, derivative_id FROM relationships").fetchall()
    assert len(rel) == 1
    dup = con.execute("SELECT COUNT(*) FROM dup_groups").fetchone()[0]
    assert dup == 1
    con.close()
