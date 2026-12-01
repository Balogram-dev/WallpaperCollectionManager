"""Phase 3: favorites/collections persistence, filtering and re-migration survival."""
import json
import sqlite3
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import queries, userdata  # noqa: E402
from engine.migrate import migrate_library  # noqa: E402


def make_root(root: Path) -> Path:
    lib = root / "Wallpapers"
    for d in ("Desktop-Landscape/Full-HD", "Desktop-Landscape/4K",
              "Portrait-Mobile/4K", "Previews/Thumbs", "Wallpaper-Catalog"):
        (lib / d).mkdir(parents=True, exist_ok=True)
    files = {
        "Desktop-Landscape/Full-HD/a.jpg": (640, 360),
        "Desktop-Landscape/4K/b.jpg": (3840, 2160),
        "Portrait-Mobile/4K/c.jpg": (600, 900),
    }
    rows = []
    for rel, (w, h) in files.items():
        p = lib / rel
        Image.new("RGB", (w, h), (40, 80, 120)).save(p, "JPEG")
        rows.append({
            "id": f"w{len(rows)+1:04d}", "file": rel, "name": Path(rel).name,
            "category": "Nature", "tags": "", "resolution": "4K" if w >= 3840 else "Full-HD",
            "w": w, "h": h, "orientation": "Portrait" if h > w else "Landscape",
            "aspect": round(w / h, 3), "aspect_label": f"{w}:{h}", "format": "JPG",
            "bytes": p.stat().st_size, "title": "Test", "source": "https://example.com/x.jpg",
            "pin": "https://pinterest.com/pin/1/", "status": "Original",
            "device": "Portrait-Mobile" if h > w else "Desktop-Landscape", "slug": "test",
        })
        Image.new("RGB", (48, 32), (10, 10, 10)).save(
            lib / f"Previews/Thumbs/w{len(rows):04d}.jpg", "JPEG")
    (lib / "Wallpaper-Catalog" / "catalog.json").write_text(json.dumps({
        "generated": "test", "count": len(rows), "wallpapers": rows, "duplicate_groups": [],
    }), encoding="utf-8")
    return root


@pytest.fixture()
def root(tmp_path):
    make_root(tmp_path)
    migrate_library(tmp_path)
    return tmp_path


def test_favorites_toggle_and_filter(root):
    assert queries.dashboard_stats(root)["favorites"] == 0
    r = userdata.favorites_toggle("w0001", root=root)
    assert r["favorite"] is True and r["favorites"] == 1

    res = queries.library_query({"favorite": True}, root=root)
    assert res["total"] == 1
    assert res["items"][0]["id"] == "w0001" and res["items"][0]["favorite"] == 1
    assert queries.library_item("w0001", root=root)["favorite"] is True

    userdata.favorites_set(["w0001", "w0002"], False, root=root)
    assert queries.dashboard_stats(root)["favorites"] == 0
    assert queries.library_query({"favorite": True}, root=root)["total"] == 0


def test_collections_crud_and_filter(root):
    c = userdata.collections_create("Evening", root=root)
    assert c["id"] > 0
    with pytest.raises(ValueError):
        userdata.collections_create("Evening", root=root)
    with pytest.raises(ValueError):
        userdata.collections_create("  ", root=root)

    userdata.collections_add(c["id"], ["w0001", "w0002"], root=root)
    listing = userdata.collections_list(root=root)["collections"]
    assert len(listing) == 1 and listing[0]["count"] == 2

    res = queries.library_query({"collection_id": c["id"]}, root=root)
    assert res["total"] == 2
    item = queries.library_item("w0001", root=root)
    assert [x["name"] for x in item["collections"]] == ["Evening"]

    userdata.collections_remove(c["id"], ["w0001"], root=root)
    assert queries.library_query({"collection_id": c["id"]}, root=root)["total"] == 1

    userdata.collections_delete(c["id"], root=root)
    assert userdata.collections_list(root=root)["collections"] == []
    assert queries.dashboard_stats(root)["collections"] == 0


def test_user_data_survives_remigration(root):
    userdata.favorites_set(["w0001"], True, root=root)
    c = userdata.collections_create("Keep me", root=root)
    userdata.collections_add(c["id"], ["w0002"], root=root)

    report = migrate_library(root)
    assert report["ok"], report

    assert queries.dashboard_stats(root)["favorites"] == 1
    listing = userdata.collections_list(root=root)["collections"]
    assert len(listing) == 1 and listing[0]["name"] == "Keep me" and listing[0]["count"] == 1
    assert queries.library_item("w0002", root=root)["collections"][0]["name"] == "Keep me"


def test_missing_collection_is_not_found(root):
    with pytest.raises(LookupError):
        userdata.collections_add(999, ["w0001"], root=root)
    con = sqlite3.connect(root / "data" / "app.db")
    assert con.execute("SELECT COUNT(*) FROM favorites").fetchone()[0] == 0
    con.close()
