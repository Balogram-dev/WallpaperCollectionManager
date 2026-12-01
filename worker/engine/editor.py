"""Phase 8: shared image engine + individual/batch editing jobs.

Originals are opened read-only. Every derivative is written to Wallpapers/Edited/
under a new id, verified after save, and linked to its source in relationships.
Batch jobs run on a background thread with progress, cancellation and recovery.
"""
import json
import math
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

from .paths import locate

SCHEMA = """
CREATE TABLE IF NOT EXISTS edit_jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL DEFAULT 'queued',
  total INTEGER NOT NULL DEFAULT 0,
  done INTEGER NOT NULL DEFAULT 0,
  failed INTEGER NOT NULL DEFAULT 0,
  ops TEXT NOT NULL,
  sources TEXT NOT NULL DEFAULT '[]',
  preset TEXT,
  error TEXT,
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT
);
CREATE TABLE IF NOT EXISTS edit_outputs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL,
  source_id TEXT NOT NULL,
  output_id TEXT,
  status TEXT NOT NULL,
  error TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_edit_out_job ON edit_outputs(job_id);
CREATE TABLE IF NOT EXISTS edit_presets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  ops TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""

TIERS = ((7680, 4320, "8K"), (3840, 2160, "4K"), (1920, 1080, "Full-HD"))


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _rw(root=None):
    return sqlite3.connect(locate(root)["db"])


def ensure(root=None):
    p = locate(root)["db"]
    if not p.exists():
        raise FileNotFoundError("library not migrated yet — run migrate_library first")
    con = _rw(root)
    try:
        con.executescript(SCHEMA)
        con.commit()
    finally:
        con.close()


def recover(root=None):
    """Mark jobs that were running when the worker died as interrupted."""
    ensure(root)
    con = _rw(root)
    cur = con.execute("UPDATE edit_jobs SET status='interrupted' "
                      "WHERE status IN ('running','cancel_requested')")
    con.commit()
    con.close()
    return {"recovered": cur.rowcount}


def tier_of(w: int, h: int) -> str:
    mx, mn = max(w, h), min(w, h)
    for long_edge, short_edge, name in TIERS:
        if mx >= long_edge or mn >= short_edge:
            return name
    return "Other-Resolutions"


def device_of(w: int, h: int) -> str:
    a = w / h if h else 1
    if a >= 3.2:
        return "Dual-Monitor"
    if a >= 2.0:
        return "Ultra-Wide"
    if a < 0.75:
        return "Portrait-Mobile"
    return "Desktop-Landscape"


def _extend_blur(im: Image.Image, w: int, h: int) -> Image.Image:
    bg = ImageOps.fit(im, (w, h), method=Image.Resampling.LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(radius=max(8, min(w, h) // 28)))
    fg = ImageOps.contain(im, (w, h), method=Image.Resampling.LANCZOS)
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    return bg


def apply_ops(im: Image.Image, ops: list[dict]) -> Image.Image:
    im = im.convert("RGB")
    for op in ops or []:
        kind = op.get("op")
        if kind == "exif_transpose":
            im = ImageOps.exif_transpose(im).convert("RGB")
        elif kind == "rotate":
            im = im.rotate(int(op.get("angle", 90)) % 360, expand=True)
        elif kind == "flip":
            im = (ImageOps.mirror(im) if op.get("axis", "h") == "h" else ImageOps.flip(im))
        elif kind == "crop":
            l, t, r, b = [float(x) for x in op.get("box", [0, 0, 1, 1])]
            im = im.crop((int(l * im.width), int(t * im.height),
                          int(r * im.width), int(b * im.height)))
        elif kind == "resize":
            w, h = int(op["w"]), int(op["h"])
            if op.get("fit", "cover") == "contain":
                canvas = Image.new("RGB", (w, h), tuple(op.get("color", [0, 0, 0])))
                fg = ImageOps.contain(im, (w, h), method=Image.Resampling.LANCZOS)
                canvas.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
                im = canvas
            else:
                im = ImageOps.fit(im, (w, h), method=Image.Resampling.LANCZOS)
        elif kind in ("to_aspect", "canvas"):
            if kind == "to_aspect":
                aspect = float(op.get("aspect", 16 / 9))
                if im.width / im.height >= aspect:
                    w, h = im.width, int(im.width / aspect)
                else:
                    w, h = int(im.height * aspect), im.height
            else:
                w, h = int(op["w"]), int(op["h"])
            mode = op.get("mode", "blur")
            if mode == "crop":
                im = ImageOps.fit(im, (w, h), method=Image.Resampling.LANCZOS)
            elif mode == "extend":
                canvas = Image.new("RGB", (w, h), tuple(op.get("color", [0, 0, 0])))
                fg = ImageOps.contain(im, (w, h), method=Image.Resampling.LANCZOS)
                canvas.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
                im = canvas
            else:
                im = _extend_blur(im, w, h)
        elif kind == "blur_extend":
            im = _extend_blur(im, int(op["w"]), int(op["h"]))
        elif kind == "portrait_to_landscape":
            im = _extend_blur(im, int(op.get("w", 3840)), int(op.get("h", 2160)))
        else:
            raise ValueError(f"unknown operation: {kind}")
    return im


def preview(wid: str, ops: list[dict], root=None) -> dict:
    ensure(root)
    paths = locate(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT id,file FROM wallpapers WHERE id=?", (wid,)).fetchone()
    con.close()
    if not row:
        raise LookupError(f"no wallpaper with id {wid}")
    with Image.open(paths["library"] / row["file"]) as im:
        out = apply_ops(im, ops)
    out.thumbnail((1400, 1400))
    folder = paths["data"] / "previews" / "editor"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{wid}-{int(time.time() * 1000)}.jpg"
    out.save(folder / name, "JPEG", quality=88)
    return {"path": f"data/previews/editor/{name}", "width": out.width, "height": out.height}


def portrait_candidates(limit: int = 100, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT id,name,thumb,w,h,aspect FROM wallpapers "
        "WHERE h>w AND (h*1.0/w)>=1.2 ORDER BY h DESC, w DESC").fetchall()
    con.close()
    items = []
    for r in rows:
        recommended = int(r["h"] >= 1920 and r["w"] >= 1000)
        items.append({**dict(r), "recommended": recommended,
                      "reason": "enough pixels for a 4K landscape" if recommended
                      else "below 1920px height — conversion would upscale"})
    return {"total": len(items), "items": items[:max(1, min(limit, 500))]}


def _slug(text: str) -> str:
    out = "".join(c if c.isalnum() else "-" for c in (text or "").lower()).strip("-")
    return "-".join(p for p in out.split("-") if p)[:60] or "image"


def _register(con, root, src, img, ops_summary: str) -> str:
    paths = locate(root)
    last = con.execute("SELECT id FROM wallpapers WHERE id LIKE 'e%' ORDER BY id DESC LIMIT 1").fetchone()
    next_n = int(last[0][1:]) + 1 if last else 1
    eid = f"e{next_n:04d}"
    rel = f"Edited/{eid}-{_slug(src['slug'] or src['name'])}.jpg"
    out_path = paths["library"] / rel
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "JPEG", quality=92, optimize=True)
    with Image.open(out_path) as check:
        if check.size != img.size:
            raise RuntimeError("output dimension verification failed")
    w, h = img.size
    thumb_rel = f"Previews/Thumbs/{eid}.jpg"
    img.resize((140, 90), Image.Resampling.LANCZOS).save(paths["library"] / thumb_rel, "JPEG")
    con.execute(
        "INSERT INTO wallpapers (id,md5,file,name,category,category_source,tags,resolution,w,h,"
        "orientation,aspect,aspect_label,format,bytes,title,source,pin,status,device,slug,thumb) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (eid, "", rel, Path(rel).name, src["category"], "manual", src["tags"] or "",
         tier_of(w, h), w, h, "Portrait" if h > w else "Landscape",
         round(w / h, 3) if h else 1, f"{w}:{h}", "JPG", out_path.stat().st_size,
         f"{src['title'] or src['name']} (edited)", src["source"] or "", src["pin"] or "",
         "Edited", device_of(w, h), _slug(f"{src['slug']}-{eid}"), thumb_rel))
    con.execute("INSERT OR IGNORE INTO relationships VALUES (?,?,?)", (src["id"], eid, "edited"))
    return eid


def _process(job_id: int, ids: list[str], ops: list[dict], root=None):
    paths = locate(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    done = failed = 0
    try:
        for wid in ids:
            status = con.execute("SELECT status FROM edit_jobs WHERE id=?", (job_id,)).fetchone()
            if not status or status[0] == "cancel_requested":
                break
            try:
                src = con.execute(
                    "SELECT id,file,name,slug,title,source,pin,category,tags FROM wallpapers "
                    "WHERE id=?", (wid,)).fetchone()
                if not src:
                    raise LookupError(f"missing source {wid}")
                with Image.open(paths["library"] / src["file"]) as im:
                    out = apply_ops(im, ops)
                out_id = _register(con, root, src, out, json.dumps(ops)[:200])
                con.execute("INSERT INTO edit_outputs(job_id,source_id,output_id,status,created_at) "
                            "VALUES (?,?,?,'ok',?)", (job_id, wid, out_id, _now()))
                done += 1
            except Exception as e:  # noqa: BLE001 — one bad file must not kill the batch
                failed += 1
                con.execute("INSERT INTO edit_outputs(job_id,source_id,status,error,created_at) "
                            "VALUES (?,?,'failed',?,?)", (job_id, wid, str(e), _now()))
            con.execute("UPDATE edit_jobs SET done=?,failed=? WHERE id=?",
                        (done, failed, job_id))
            con.commit()
        final = con.execute("SELECT status FROM edit_jobs WHERE id=?", (job_id,)).fetchone()[0]
        status = "cancelled" if final == "cancel_requested" else "done"
        con.execute("UPDATE edit_jobs SET status=?,finished_at=? WHERE id=?",
                    (status, _now(), job_id))
        con.commit()
    finally:
        con.close()


def start(ids, ops, preset: str | None = None, root=None) -> dict:
    ensure(root)
    ids = [str(i) for i in (ids or [])][:500]
    if not ids:
        raise ValueError("select at least one wallpaper")
    if not ops:
        raise ValueError("at least one operation is required")
    con = _rw(root)
    cur = con.execute(
        "INSERT INTO edit_jobs(status,total,ops,sources,preset,created_at,started_at) "
        "VALUES ('running',?,?,?,?,?,?)",
        (len(ids), json.dumps(ops), json.dumps(ids), preset, _now(), _now()))
    job_id = cur.lastrowid
    con.commit()
    con.close()
    t = threading.Thread(target=_process, args=(job_id, ids, ops, root), daemon=True,
                         name=f"edit-job-{job_id}")
    t.start()
    return {"job_id": job_id, "total": len(ids)}


def status(job_id: int, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    job = con.execute("SELECT * FROM edit_jobs WHERE id=?", (int(job_id),)).fetchone()
    if not job:
        con.close()
        raise LookupError(f"no job with id {job_id}")
    outputs = [dict(r) for r in con.execute(
        "SELECT * FROM edit_outputs WHERE job_id=? ORDER BY id", (int(job_id),))]
    con.close()
    return {"job": dict(job), "outputs": outputs}


def jobs(limit: int = 20, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "SELECT * FROM edit_jobs ORDER BY id DESC LIMIT ?", (max(1, min(limit, 100)),))]
    con.close()
    return {"jobs": rows}


def cancel(job_id: int, root=None) -> dict:
    con = _rw(root)
    cur = con.execute("UPDATE edit_jobs SET status='cancel_requested' "
                      "WHERE id=? AND status IN ('queued','running')", (int(job_id),))
    con.commit()
    con.close()
    if cur.rowcount == 0:
        raise ValueError("job is not running")
    return {"cancelled": True, "job_id": int(job_id)}


def resume(job_id: int, root=None) -> dict:
    """Start a new job for every source of an interrupted/cancelled job that has no output."""
    con = _rw(root)
    con.row_factory = sqlite3.Row
    job = con.execute("SELECT * FROM edit_jobs WHERE id=?", (int(job_id),)).fetchone()
    if not job:
        con.close()
        raise LookupError(f"no job with id {job_id}")
    done_ids = {r[0] for r in con.execute(
        "SELECT source_id FROM edit_outputs WHERE job_id=? AND status='ok'", (int(job_id),))}
    all_ids = json.loads(job["sources"] or "[]")
    con.close()
    if not all_ids:
        raise ValueError("nothing to resume — the job never recorded sources")
    pending = [i for i in all_ids if i not in done_ids]
    if not pending:
        raise ValueError("all sources already processed")
    return start(pending, json.loads(job["ops"]), job["preset"], root=root)


def presets(root=None) -> dict:
    ensure(root)
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute("SELECT * FROM edit_presets ORDER BY name")]
    con.close()
    for r in rows:
        r["ops"] = json.loads(r["ops"])
    return {"presets": rows}


def preset_create(name: str, ops: list[dict], root=None) -> dict:
    ensure(root)
    name = (name or "").strip()
    if not name or not ops:
        raise ValueError("preset needs a name and operations")
    con = _rw(root)
    try:
        try:
            cur = con.execute("INSERT INTO edit_presets(name,ops,created_at) VALUES (?,?,?)",
                              (name, json.dumps(ops), _now()))
        except sqlite3.IntegrityError:
            raise ValueError(f"preset '{name}' already exists") from None
        con.commit()
    finally:
        con.close()
    return {"id": cur.lastrowid, "name": name, "ops": ops}


def preset_delete(pid: int, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    cur = con.execute("DELETE FROM edit_presets WHERE id=?", (int(pid),))
    con.commit()
    con.close()
    if cur.rowcount == 0:
        raise LookupError(f"no preset with id {pid}")
    return {"deleted": True, "id": int(pid)}
