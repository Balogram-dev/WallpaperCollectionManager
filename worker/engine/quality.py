"""Phase 4: read-only image scanning and quality analysis.

Measures real dimensions, EXIF orientation, format and quality metrics for every
wallpaper, then stores the results in data/app.db for the review queue. Library
files are opened read-only and never modified.
"""
import json
import math
import sqlite3
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

from .paths import locate

SCHEMA = """
CREATE TABLE IF NOT EXISTS scan_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  scanned INTEGER NOT NULL DEFAULT 0,
  invalid INTEGER NOT NULL DEFAULT 0,
  duration_s REAL,
  status TEXT NOT NULL DEFAULT 'running'
);
CREATE TABLE IF NOT EXISTS scan_results (
  wallpaper_id TEXT PRIMARY KEY,
  width INTEGER, height INTEGER,
  effective_width INTEGER, effective_height INTEGER,
  format TEXT, mode TEXT,
  exif_orientation INTEGER, exif_present INTEGER,
  megapixels REAL, aspect REAL,
  catalog_resolution TEXT, measured_resolution TEXT, resolution_match INTEGER,
  bytes INTEGER,
  mean_luma REAL, contrast REAL, sharpness REAL,
  clipping_low REAL, clipping_high REAL,
  quality_score REAL, device_fit TEXT,
  issues TEXT NOT NULL DEFAULT '[]',
  review INTEGER NOT NULL DEFAULT 0,
  error TEXT,
  scanned_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scan_score ON scan_results(quality_score);
"""

# Issues that put a file in the review queue. Dark/low-key art, <1080p sources
# and EXIF rotation are recorded but are not defects by themselves.
REVIEW_ISSUES = {"invalid", "resolution_mismatch", "dimensions_changed",
                 "soft", "bright", "low_contrast", "clipped"}

TIERS = ((7680, 4320, "8K"), (3840, 2160, "4K"), (1920, 1080, "Full-HD"))


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _rw(root=None) -> sqlite3.Connection:
    return sqlite3.connect(locate(root)["db"])


def ensure(root=None) -> None:
    p = locate(root)["db"]
    if not p.exists():
        raise FileNotFoundError("library not migrated yet — run migrate_library first")
    con = _rw(root)
    try:
        con.executescript(SCHEMA)
        cols = {r[1] for r in con.execute("PRAGMA table_info(scan_results)")}
        if "review" not in cols:
            con.execute("ALTER TABLE scan_results ADD COLUMN review INTEGER NOT NULL DEFAULT 0")
        con.execute("CREATE INDEX IF NOT EXISTS idx_scan_review ON scan_results(review)")
        con.commit()
    finally:
        con.close()


def tier_of(w: int, h: int) -> str:
    mx, mn = max(w, h), min(w, h)
    for long_edge, short_edge, name in TIERS:
        if mx >= long_edge or mn >= short_edge:
            return name
    return "Other-Resolutions"


def device_fit(w: int, h: int) -> str:
    aspect = w / h if h else 1
    if aspect >= 3.2:
        shape = "dual-monitor"
    elif aspect >= 2.0:
        shape = "ultrawide"
    elif aspect <= 0.8:
        shape = "phone"
    else:
        shape = "desktop"
    if shape == "phone":
        tier = "1440p" if h >= 2560 else "1080p" if h >= 1920 else "below-1080p"
    else:
        tier = "4K" if (w >= 3840 or h >= 2160) else "1440p" if w >= 2560 else \
               "1080p" if w >= 1920 else "below-1080p"
    return f"{shape} {tier}"


def _metrics(img: Image.Image) -> dict:
    g = ImageOps.grayscale(img)
    g.thumbnail((1024, 1024))
    stat = ImageStat.Stat(g)
    mean, std = stat.mean[0], stat.stddev[0]
    hist = g.histogram()
    total = sum(hist) or 1
    clip_low = sum(hist[:8]) / total * 100
    clip_high = sum(hist[248:]) / total * 100
    edges = g.filter(ImageFilter.FIND_EDGES)
    sharp = ImageStat.Stat(edges).var[0]
    return {
        "mean_luma": round(mean, 1), "contrast": round(std, 1),
        "sharpness": round(sharp, 1),
        "clipping_low": round(clip_low, 1), "clipping_high": round(clip_high, 1),
    }


def _score(w: int, h: int, m: dict) -> float:
    sharp_norm = min(1.0, math.log10(1 + m["sharpness"]) / 3)
    contrast_norm = min(1.0, m["contrast"] / 60)
    exposure_norm = max(0.0, 1 - abs(m["mean_luma"] - 128) / 128)
    res_norm = min(1.0, max(0.0, math.log2(max(w, h) / 1280) / 2)) if max(w, h) else 0
    return round(100 * (0.40 * sharp_norm + 0.25 * contrast_norm
                        + 0.20 * exposure_norm + 0.15 * res_norm), 1)


def _measure(path: Path) -> dict:
    """Read one file. Returns measurement fields or an invalid record."""
    try:
        with Image.open(path) as im:
            fmt, mode = im.format, im.mode
            width, height = im.size
            exif = im.getexif()
            exif_orientation = int(exif.get(274, 1) or 1)
            exif_present = bool(exif)
            im.draft("RGB", (1024, 1024))
            img = im.convert("RGB")
    except Exception as e:  # noqa: BLE001 — every broken file becomes a review row
        return {"invalid": True, "error": f"{type(e).__name__}: {e}"}

    rotated = exif_orientation in (5, 6, 7, 8)
    eff_w, eff_h = (height, width) if rotated else (width, height)
    m = _metrics(img)
    return {
        "invalid": False, "width": width, "height": height,
        "effective_width": eff_w, "effective_height": eff_h,
        "format": fmt, "mode": mode,
        "exif_orientation": exif_orientation, "exif_present": int(exif_present),
        "megapixels": round(width * height / 1e6, 2),
        "aspect": round(eff_w / eff_h, 3) if eff_h else None,
        "mean_luma": m["mean_luma"], "contrast": m["contrast"], "sharpness": m["sharpness"],
        "clipping_low": m["clipping_low"], "clipping_high": m["clipping_high"],
    }


def scan_library(root=None, limit: int | None = None) -> dict:
    paths = locate(root)
    ensure(root)
    con = _rw(root)
    t0 = time.time()
    started = _now()
    cur = con.execute("INSERT INTO scan_runs(started_at,status) VALUES (?,?)",
                      (started, "running"))
    run_id = cur.lastrowid
    con.commit()

    rows = con.execute(
        "SELECT id, file, resolution, w, h, bytes FROM wallpapers ORDER BY id").fetchall()
    if limit:
        rows = rows[:int(limit)]

    results, invalid = [], 0
    for wid, rel, cat_res, cat_w, cat_h, nbytes in rows:
        path = paths["library"] / rel
        rec = _measure(path) if path.exists() else {
            "invalid": True, "error": "missing file"}
        if rec.get("invalid"):
            invalid += 1
            rec = {
                "width": None, "height": None, "effective_width": None,
                "effective_height": None, "format": None, "mode": None,
                "exif_orientation": None, "exif_present": None,
                "megapixels": None, "aspect": None,
                "mean_luma": None, "contrast": None, "sharpness": None,
                "clipping_low": None, "clipping_high": None,
                "issues": ["invalid"], "score": None, "review": 1,
                "measured_resolution": None, "resolution_match": 0,
            }
        else:
            measured = tier_of(rec["effective_width"], rec["effective_height"])
            issues = []
            if measured != cat_res:
                issues.append("resolution_mismatch")
            if rec["effective_width"] != cat_w or rec["effective_height"] != cat_h:
                issues.append("dimensions_changed")
            if max(rec["effective_width"], rec["effective_height"]) < 1920:
                issues.append("below_1080p")
            # a dark minimal image has few edges; only call it soft when there is
            # enough contrast for sharpness to be meaningful
            if rec["sharpness"] < 120 and rec["contrast"] >= 25:
                issues.append("soft")
            if rec["mean_luma"] < 15:
                issues.append("dark")
            elif rec["mean_luma"] > 235:
                issues.append("bright")
            if rec["contrast"] < 15:
                issues.append("low_contrast")
            if rec["clipping_high"] > 20:
                issues.append("clipped")
            if rec["exif_orientation"] in (5, 6, 7, 8):
                issues.append("rotated")
            rec.update({
                "measured_resolution": measured,
                "resolution_match": int(measured == cat_res),
                "issues": issues,
                "review": int(any(i in REVIEW_ISSUES for i in issues)),
                "score": _score(rec["effective_width"], rec["effective_height"], rec),
            })
        results.append((
            wid, rec["width"], rec["height"], rec["effective_width"],
            rec["effective_height"], rec["format"], rec["mode"],
            rec["exif_orientation"], rec["exif_present"], rec["megapixels"], rec["aspect"],
            cat_res, rec.get("measured_resolution"), rec.get("resolution_match", 0), nbytes,
            rec["mean_luma"], rec["contrast"], rec["sharpness"],
            rec["clipping_low"], rec["clipping_high"], rec.get("score"),
            device_fit(rec["effective_width"], rec["effective_height"])
            if rec["effective_width"] else None,
            json.dumps(rec["issues"]), rec.get("review", 0), rec.get("error"), _now(),
        ))

    con.execute("DELETE FROM scan_results")
    con.executemany(
        "INSERT INTO scan_results (wallpaper_id,width,height,effective_width,effective_height,"
        "format,mode,exif_orientation,exif_present,megapixels,aspect,catalog_resolution,"
        "measured_resolution,resolution_match,bytes,mean_luma,contrast,sharpness,"
        "clipping_low,clipping_high,quality_score,device_fit,issues,review,error,scanned_at) "
        "VALUES (" + ",".join("?" * 26) + ")", results)
    con.execute(
        "UPDATE scan_runs SET finished_at=?,scanned=?,invalid=?,duration_s=?,status='done' "
        "WHERE id=?", (_now(), len(results), invalid, round(time.time() - t0, 1), run_id))
    con.commit()
    con.close()
    return status(root)


def status(root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    run = con.execute("SELECT * FROM scan_runs ORDER BY id DESC LIMIT 1").fetchone()
    total = con.execute("SELECT COUNT(*) FROM wallpapers").fetchone()[0]
    scanned = con.execute("SELECT COUNT(*) FROM scan_results").fetchone()[0]
    invalid = con.execute(
        "SELECT COUNT(*) FROM scan_results WHERE issues LIKE '%invalid%'").fetchone()[0]
    mismatches = con.execute(
        "SELECT COUNT(*) FROM scan_results WHERE resolution_match=0 AND issues NOT LIKE '%invalid%'"
    ).fetchone()[0]
    review = con.execute(
        "SELECT COUNT(*) FROM scan_results WHERE review=1").fetchone()[0]
    avg = con.execute(
        "SELECT AVG(quality_score) FROM scan_results WHERE quality_score IS NOT NULL").fetchone()[0]
    issues = Counter()
    for (raw,) in con.execute("SELECT issues FROM scan_results"):
        for i in json.loads(raw or "[]"):
            issues[i] += 1
    con.close()
    return {
        "last_run": dict(run) if run else None,
        "counts": {
            "total": total, "scanned": scanned, "invalid": invalid,
            "mismatches": mismatches, "review": review,
            "avg_score": round(avg, 1) if avg is not None else None,
        },
        "by_issue": dict(issues.most_common()),
    }


SORTS = {"score": "s.quality_score", "name": "w.name", "pixels": "(s.width*s.height)"}


def results(params: dict, root=None) -> dict:
    ensure(root)
    where, args = ["s.wallpaper_id IS NOT NULL"], []
    if params.get("issue"):
        where.append("s.issues LIKE ?")
        args.append(f'%"{params["issue"]}"%')
    if params.get("review"):
        where.append("s.review=1")
    if params.get("invalid"):
        where.append("s.issues LIKE '%invalid%'")
    if params.get("min_score") is not None:
        where.append("s.quality_score >= ?")
        args.append(float(params["min_score"]))
    if params.get("max_score") is not None:
        where.append("s.quality_score <= ?")
        args.append(float(params["max_score"]))
    sort = SORTS.get(params.get("sort"), "s.quality_score")
    order = "DESC" if params.get("order", "asc") == "desc" else "ASC"
    limit = max(1, min(int(params.get("limit", 200)), 1000))
    offset = max(0, int(params.get("offset", 0)))
    sql = ("SELECT s.*, w.name, w.thumb, w.category, w.file FROM scan_results s "
           "JOIN wallpapers w ON w.id=s.wallpaper_id WHERE " + " AND ".join(where))
    con = _rw(root)
    total = con.execute(f"SELECT COUNT(*) FROM ({sql})", args).fetchone()[0]
    cur = con.execute(f"{sql} ORDER BY {sort} {order}, w.name ASC LIMIT ? OFFSET ?",
                      args + [limit, offset])
    cols = [d[0] for d in cur.description]
    items = []
    for row in cur.fetchall():
        item = dict(zip(cols, row))
        item["issues"] = json.loads(item.get("issues") or "[]")
        items.append(item)
    con.close()
    return {"total": total, "count": len(items), "offset": offset, "items": items}
