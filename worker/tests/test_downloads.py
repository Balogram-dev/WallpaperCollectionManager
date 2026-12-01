"""Phase 9: adapters, download queue, duplicate-before-import, inbox approval."""
import io
import sys
import time
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import downloads  # noqa: E402


def img_bytes(w=1200, h=800):
    buf = io.BytesIO()
    Image.effect_noise((w, h), 80).convert("RGB").save(buf, "JPEG", quality=95)
    return buf.getvalue()


def wait(job_id, root, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        out = downloads.status(job_id, root=root)
        if out["job"]["status"] in ("done", "cancelled"):
            return out
        time.sleep(0.05)
    raise AssertionError("download did not finish")


def test_sources_expose_restrictions_and_licenses():
    out = downloads.sources()
    ids = {s["id"]: s for s in out["sources"]}
    assert ids["wallhaven"]["license"]
    assert ids["pinterest"]["restricted"] and ids["magnific"]["restricted"]
    assert ids["unsplash"]["needs_key"]
    gallery = [s for s in out["sources"] if not s["restricted"]]
    assert {s["id"] for s in gallery} >= {"wallhaven", "hdqwalls", "unsplash", "pexels"}


def test_disabled_sources_are_listed_but_off(lib_root):
    ids = {s["id"]: s for s in downloads.sources(root=lib_root)["sources"]}
    for sid in ("pinterest", "reddit", "google"):
        assert ids[sid]["enabled"] is False, sid
    assert ids["reddit"]["reason"] and ids["google"]["reason"]
    assert ids["wallhaven"]["enabled"] is True
    with pytest.raises(ValueError, match="disabled"):
        downloads.search("reddit", "cats", root=lib_root)
    with pytest.raises(ValueError, match="disabled"):
        downloads.search("pinterest", "cats", root=lib_root)


def test_enabling_a_source_never_adds_scraping(lib_root):
    from engine.settings import set_settings
    set_settings({"downloadSources": {"reddit": True}}, root=lib_root)
    ids = {s["id"]: s for s in downloads.sources(root=lib_root)["sources"]}
    assert ids["reddit"]["enabled"] is True
    # there is no adapter behind it, so it still cannot be used
    with pytest.raises(ValueError, match="unknown source"):
        downloads.search("reddit", "cats", root=lib_root)


def test_manual_import_approve_and_duplicate(lib_root, tmp_path):
    src = tmp_path / "holiday-beach.jpg"
    src.write_bytes(img_bytes())
    first = downloads.manual_import(str(src), root=lib_root)
    assert first["status"] == "pending"
    dup = downloads.manual_import(str(src), root=lib_root)
    assert dup["status"] == "duplicate" and dup["duplicate_of"]

    out = downloads.approve(first["id"], root=lib_root)
    assert out["wallpaper_id"].startswith("i")
    con_path = lib_root / "Wallpapers" / out["file"]
    assert con_path.exists()
    thumb = lib_root / "Wallpapers/Previews/Thumbs" / f"{out['wallpaper_id']}.jpg"
    assert thumb.exists()
    with pytest.raises(ValueError):
        downloads.approve(first["id"], root=lib_root)

    rej = downloads.inbox({"status": "duplicate"}, root=lib_root)["items"][0]
    p = Path(rej["path"])
    downloads.reject(rej["id"], root=lib_root)
    assert not p.exists()


def test_queue_download_and_duplicate_detection(lib_root, monkeypatch):
    payload = img_bytes(1600, 900)
    monkeypatch.setitem(downloads.ADAPTERS, "fake", lambda q, n: [
        {"url": "fake://one", "title": "Ocean Sunset", "page": "", "license": "test"}
    ])
    monkeypatch.setattr(downloads, "_download", lambda url: payload)

    job = downloads.enqueue("fake", "ocean", 1, root=lib_root)
    res = wait(job["job_id"], lib_root)
    assert res["job"]["status"] == "done" and res["job"]["done"] == 1
    pending = downloads.inbox({"status": "pending"}, root=lib_root)["items"]
    assert len(pending) == 1 and pending[0]["w"] == 1600 and pending[0]["h"] == 900

    # same bytes again → duplicate, never imported twice
    job2 = downloads.enqueue("fake", "ocean", 1, root=lib_root)
    time.sleep(0.4)
    wait(job2["job_id"], lib_root)
    dups = downloads.inbox({"status": "duplicate"}, root=lib_root)["items"]
    assert any(d["duplicate_of"].startswith("inbox:") for d in dups)


def test_search_rejects_unknown_source_and_empty_query(lib_root):
    with pytest.raises(ValueError):
        downloads.search("unknown", "x", root=lib_root)
    with pytest.raises(ValueError):
        downloads.search("wallhaven", "  ", root=lib_root)
