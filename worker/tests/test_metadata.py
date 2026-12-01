"""Phase 6: classification confidence, manual priority, categories/subcategories."""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import metadata  # noqa: E402


def test_classify_is_advisory_and_never_invents():
    cat, conf, hits = metadata.classify("Mountain sunset over a lake")
    assert cats_contains(cat, "Nature") and conf >= 0.5 and hits
    cat, conf, hits = metadata.classify("zzz qqq nothing")
    assert cat is None and conf == 0.0 and hits == []


def cats_contains(cat, *names):
    return cat in names


def test_categories_and_subcategories(lib_root):
    out = metadata.categories(root=lib_root)
    assert any(c["name"] == "Nature" for c in out["categories"])
    sub = metadata.category_create("Mountain", parent_id=out["categories"][0]["id"], root=lib_root)
    assert sub["parent_id"] is not None
    listing = metadata.categories(root=lib_root)["categories"]
    assert any(c["name"] == "Mountain" and c["parent"] for c in listing)
    with pytest.raises(ValueError):
        metadata.category_create("Mountain", root=lib_root)
    metadata.category_delete(sub["id"], root=lib_root)
    with pytest.raises(LookupError):
        metadata.category_delete(9999, root=lib_root)


def test_scan_flags_low_confidence_and_manual_wins(lib_root):
    con = sqlite3.connect(lib_root / "data" / "app.db")
    con.execute("UPDATE wallpapers SET category='Uncategorized', title='qqq zzz' WHERE id='w0005'")
    con.commit()
    con.close()

    out = metadata.scan(lib_root)
    assert out["queue"] >= 1
    q = metadata.queue(root=lib_root)
    item = next(i for i in q["items"] if i["wallpaper_id"] == "w0005")
    assert item["suggested"] is None          # unknown stays unknown
    assert item["needs_review"] == 1

    upd = metadata.update("w0005", {"category": "Minimalist", "title": "Clean slate",
                                    "tags": "minimal,simple"}, root=lib_root)
    assert upd["category"] == "Minimalist" and upd["category_source"] == "manual"
    hist = metadata.history("w0005", root=lib_root)["history"]
    assert {h["field"] for h in hist} == {"category", "title", "tags"}

    metadata.scan(lib_root)
    con = sqlite3.connect(lib_root / "data" / "app.db")
    row = con.execute("SELECT category, category_source FROM wallpapers WHERE id='w0005'").fetchone()
    review = con.execute("SELECT needs_review FROM metadata_results WHERE wallpaper_id='w0005'").fetchone()[0]
    con.close()
    assert row == ("Minimalist", "manual")
    assert review == 0                        # manual decisions never re-queue
