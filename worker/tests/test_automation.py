"""Phase 11: incremental inbox validation, thumbnail repair, catalog sync, recovery."""
import csv
import json
import sqlite3
import sys
import time
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import automation, downloads  # noqa: E402


def test_inbox_validation_classifies_and_scores(lib_root, tmp_path):
    src = tmp_path / "mountain-sunset.jpg"
    Image.effect_noise((1600, 900), 70).convert("RGB").save(src, "JPEG")
    downloads.manual_import(str(src), root=lib_root)
    out = automation.run_sync("inbox", root=lib_root)
    assert out["done"] == 1 and out["failed"] == 0
    con = sqlite3.connect(lib_root / "data/app.db")
    row = con.execute("SELECT suggested,quality_score,w,h FROM inbox_items").fetchone()
    con.close()
    assert row[0] == "Nature" and row[1] is not None and (row[2], row[3]) == (1600, 900)


def test_thumbnail_repair(lib_root):
    thumb = lib_root / "Wallpapers/Previews/Thumbs/w0001.jpg"
    thumb.unlink()
    out = automation.run_sync("thumbs", root=lib_root)
    assert out["failed"] == 0 and thumb.exists()


def test_catalog_sync_matches_database(lib_root):
    out = automation.run_sync("catalog", root=lib_root)
    con = sqlite3.connect(lib_root / "data/app.db")
    db_count = con.execute("SELECT COUNT(*) FROM wallpapers").fetchone()[0]
    con.close()
    assert out["done"] == db_count
    cat = json.loads((lib_root / "Wallpapers/Wallpaper-Catalog/catalog.json").read_text(encoding="utf-8"))
    assert cat["count"] == db_count and len(cat["wallpapers"]) == db_count
    with (lib_root / "Wallpapers/Wallpaper-Catalog/catalog.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    assert len(rows) - 1 == db_count
    assert (lib_root / "Wallpapers/Wallpaper-Catalog/catalog.backup.json").exists()
    assert automation.catalog_status(root=lib_root)["synced"] is True


def test_jobs_run_and_recovery(lib_root):
    job = automation.run("thumbs", root=lib_root)
    end = time.time() + 10
    while time.time() < end:
        if automation.jobs(root=lib_root)["jobs"][0]["status"] == "done":
            break
        time.sleep(0.05)
    assert automation.jobs(root=lib_root)["jobs"][0]["status"] == "done"

    con = sqlite3.connect(lib_root / "data/app.db")
    con.execute("INSERT INTO maintenance_jobs(kind,status,created_at) VALUES ('inbox','running','x')")
    con.commit()
    con.close()
    assert automation.recover(root=lib_root)["recovered"] == 1
