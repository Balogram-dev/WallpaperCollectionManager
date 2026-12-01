"""Phase 8: ops engine, derivatives, linkage, portraits, jobs, presets."""
import json
import sqlite3
import sys
import time
from pathlib import Path

import pytest
from PIL import Image

from conftest import file_md5

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import editor  # noqa: E402


def wait(job_id, root, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        out = editor.status(job_id, root=root)
        if out["job"]["status"] in ("done", "cancelled", "interrupted"):
            return out
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_ops_engine_dimensions_and_no_stretch():
    src = Image.new("RGB", (200, 300), (80, 120, 160))
    out = editor.apply_ops(src, [{"op": "rotate", "angle": 90}])
    assert out.size == (300, 200)
    out = editor.apply_ops(src, [{"op": "flip", "axis": "h"}])
    assert out.size == src.size
    out = editor.apply_ops(src, [{"op": "resize", "w": 400, "h": 200, "fit": "cover"}])
    assert out.size == (400, 200)
    out = editor.apply_ops(src, [{"op": "resize", "w": 400, "h": 200, "fit": "contain"}])
    assert out.size == (400, 200)
    out = editor.apply_ops(src, [{"op": "to_aspect", "aspect": 16 / 9, "mode": "blur"}])
    assert out.size == (533, 300)
    out = editor.apply_ops(src, [{"op": "canvas", "w": 500, "h": 500, "mode": "extend",
                                  "color": [10, 20, 30]}])
    assert out.size == (500, 500) and out.getpixel((0, 0)) == (10, 20, 30)
    out = editor.apply_ops(src, [{"op": "portrait_to_landscape", "w": 640, "h": 360}])
    assert out.size == (640, 360)
    with pytest.raises(ValueError):
        editor.apply_ops(src, [{"op": "explode"}])


def test_portrait_detection(lib_root):
    out = editor.portrait_candidates(root=lib_root)
    assert out["total"] >= 1
    phone = next(i for i in out["items"] if i["name"] == "phone.jpg")
    assert phone["recommended"] == 1 and phone["h"] > phone["w"]


def test_batch_registers_derivatives_and_keeps_originals(lib_root):
    src_before = file_md5(lib_root / "Wallpapers/Desktop-Landscape/Full-HD/alpha.jpg")
    out = editor.start(["w0001", "w0002"], [{"op": "portrait_to_landscape", "w": 1280, "h": 720}],
                       root=lib_root)
    res = wait(out["job_id"], lib_root)
    assert res["job"]["status"] == "done"
    assert res["job"]["done"] == 2 and res["job"]["failed"] == 0
    outs = [o for o in res["outputs"] if o["status"] == "ok"]
    assert len(outs) == 2 and all(o["output_id"].startswith("e") for o in outs)

    con = sqlite3.connect(lib_root / "data/app.db")
    for o in outs:
        w, h = con.execute("SELECT w,h FROM wallpapers WHERE id=?", (o["output_id"],)).fetchone()
        assert (w, h) == (1280, 720)
        thumb = con.execute("SELECT thumb FROM wallpapers WHERE id=?", (o["output_id"],)).fetchone()[0]
        assert (lib_root / "Wallpapers" / thumb).exists()
        rel = con.execute("SELECT COUNT(*) FROM relationships WHERE original_id=? AND derivative_id=?",
                          (o["source_id"], o["output_id"])).fetchone()[0]
        assert rel == 1
    con.close()
    assert file_md5(lib_root / "Wallpapers/Desktop-Landscape/Full-HD/alpha.jpg") == src_before


def test_presets_jobs_and_resume(lib_root):
    p = editor.preset_create("Landscape 720", [{"op": "canvas", "w": 1280, "h": 720,
                                               "mode": "blur"}], root=lib_root)
    assert any(x["id"] == p["id"] for x in editor.presets(root=lib_root)["presets"])
    with pytest.raises(ValueError):
        editor.preset_create("Landscape 720", [], root=lib_root)

    job = editor.start(["w0003"], json.loads(json.dumps(p["ops"])), "Landscape 720", root=lib_root)
    res = wait(job["job_id"], lib_root)
    assert res["job"]["status"] == "done"
    assert editor.jobs(root=lib_root)["jobs"]

    # a job whose sources are recorded can be resumed; finished jobs have nothing pending
    with pytest.raises(ValueError):
        editor.resume(job["job_id"], root=lib_root)
    editor.preset_delete(p["id"], root=lib_root)
    with pytest.raises(LookupError):
        editor.preset_delete(p["id"], root=lib_root)
