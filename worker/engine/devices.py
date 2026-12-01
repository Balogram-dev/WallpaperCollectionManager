"""Phase 7: device / multi-monitor profiles, suitability and previews.

Suitability is computed from real pixel dimensions and the profile's bounding
layout. Previews are generated copies under data/previews — originals are never
resized, stretched or modified.
"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps

from .paths import locate

SCHEMA = """
CREATE TABLE IF NOT EXISTS device_profiles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  monitors TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""

DEFAULTS = [
    ("1080p Desktop", [{"w": 1920, "h": 1080, "x": 0, "y": 0}]),
    ("1440p Desktop", [{"w": 2560, "h": 1440, "x": 0, "y": 0}]),
    ("4K Desktop", [{"w": 3840, "h": 2160, "x": 0, "y": 0}]),
    ("Ultrawide 21:9", [{"w": 3440, "h": 1440, "x": 0, "y": 0}]),
    ("Dual 1440p", [{"w": 2560, "h": 1440, "x": 0, "y": 0},
                    {"w": 2560, "h": 1440, "x": 2560, "y": 0}]),
    ("Phone 1080×1920", [{"w": 1080, "h": 1920, "x": 0, "y": 0}]),
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _rw(root=None):
    return sqlite3.connect(locate(root)["db"])


def _bbox(monitors: list[dict]) -> tuple[int, int, int, int]:
    x0 = min(m.get("x", 0) for m in monitors)
    y0 = min(m.get("y", 0) for m in monitors)
    x1 = max(m.get("x", 0) + m["w"] for m in monitors)
    y1 = max(m.get("y", 0) + m["h"] for m in monitors)
    return x0, y0, x1 - x0, y1 - y0


def ensure(root=None):
    p = locate(root)["db"]
    if not p.exists():
        raise FileNotFoundError("library not migrated yet — run migrate_library first")
    con = _rw(root)
    try:
        con.executescript(SCHEMA)
        for name, monitors in DEFAULTS:
            con.execute("INSERT OR IGNORE INTO device_profiles(name,monitors,created_at) VALUES (?,?,?)",
                        (name, json.dumps(monitors), _now()))
        con.commit()
    finally:
        con.close()


def _row(con, r) -> dict:
    monitors = json.loads(r["monitors"])
    _, _, W, H = _bbox(monitors)
    return {"id": r["id"], "name": r["name"], "monitors": monitors,
            "width": W, "height": H, "aspect": round(W / H, 3),
            "count": len(monitors), "created_at": r["created_at"]}


def profiles(root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute("SELECT * FROM device_profiles ORDER BY id")]
    con.close()
    return {"profiles": [_row(None, r) for r in rows]}


def create(name: str, monitors: list[dict], root=None) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("profile name is required")
    clean = []
    for m in monitors or []:
        w, h = int(m.get("w", 0)), int(m.get("h", 0))
        if w < 100 or h < 100:
            raise ValueError("each monitor needs a width and height of at least 100")
        clean.append({"w": w, "h": h, "x": int(m.get("x", 0)), "y": int(m.get("y", 0))})
    if not clean:
        raise ValueError("a profile needs at least one monitor")
    con = _rw(root)
    try:
        try:
            cur = con.execute("INSERT INTO device_profiles(name,monitors,created_at) VALUES (?,?,?)",
                              (name, json.dumps(clean), _now()))
        except sqlite3.IntegrityError:
            raise ValueError(f"a profile named '{name}' already exists") from None
        con.commit()
    finally:
        con.close()
    return {"id": cur.lastrowid, "name": name, "monitors": clean}


def update(pid: int, name: str | None, monitors: list[dict] | None, root=None) -> dict:
    con = _rw(root)
    try:
        row = con.execute("SELECT * FROM device_profiles WHERE id=?", (int(pid),)).fetchone()
        if not row:
            raise LookupError(f"no profile with id {pid}")
        new_name = (name or row[1]).strip()
        if monitors:
            clean = []
            for m in monitors:
                w, h = int(m.get("w", 0)), int(m.get("h", 0))
                if w < 100 or h < 100:
                    raise ValueError("each monitor needs a width and height of at least 100")
                clean.append({"w": w, "h": h, "x": int(m.get("x", 0)), "y": int(m.get("y", 0))})
            mon = json.dumps(clean)
        else:
            mon = row[2]
        con.execute("UPDATE device_profiles SET name=?, monitors=? WHERE id=?",
                    (new_name, mon, int(pid)))
        con.commit()
    finally:
        con.close()
    return {"id": int(pid), "name": new_name, "monitors": json.loads(mon)}


def delete(pid: int, root=None) -> dict:
    con = _rw(root)
    cur = con.execute("DELETE FROM device_profiles WHERE id=?", (int(pid),))
    con.commit()
    con.close()
    if cur.rowcount == 0:
        raise LookupError(f"no profile with id {pid}")
    return {"deleted": True, "id": int(pid)}


def suitability(pid: int, limit: int = 24, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    prow = con.execute("SELECT * FROM device_profiles WHERE id=?", (int(pid),)).fetchone()
    if not prow:
        con.close()
        raise LookupError(f"no profile with id {pid}")
    prof = _row(con, prow)
    _, _, W, H = _bbox(prof["monitors"])
    target = W / H
    items = []
    for r in con.execute("SELECT id,name,thumb,w,h,category FROM wallpapers"):
        if not r["w"] or not r["h"]:
            continue
        aspect = r["w"] / r["h"]
        aspect_score = max(0.0, 1 - abs(aspect - target) / target)
        pixel_score = min(1.0, (r["w"] * r["h"]) / (W * H))
        score = round(100 * (0.65 * aspect_score + 0.35 * pixel_score), 1)
        compatible = aspect_score >= 0.95 and r["w"] >= W * 0.98 and r["h"] >= H * 0.98
        items.append({"id": r["id"], "name": r["name"], "thumb": r["thumb"],
                      "w": r["w"], "h": r["h"], "category": r["category"],
                      "aspect": round(aspect, 3), "score": score,
                      "compatible": int(compatible)})
    con.close()
    items.sort(key=lambda x: (-x["compatible"], -x["score"]))
    return {"profile": prof, "total": len(items), "items": items[:max(1, min(limit, 200))]}


def preview(pid: int, wid: str, root=None) -> dict:
    ensure(root)
    paths = locate(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    prow = con.execute("SELECT * FROM device_profiles WHERE id=?", (int(pid),)).fetchone()
    wrow = con.execute("SELECT id,file,name FROM wallpapers WHERE id=?", (wid,)).fetchone()
    con.close()
    if not prow or not wrow:
        raise LookupError("unknown profile or wallpaper")
    prof = _row(con, prow)
    monitors = prof["monitors"]
    x0, y0, W, H = _bbox(monitors)
    scale = min(1.0, 1600 / W)
    canvas = Image.new("RGB", (max(1, int(W * scale)), max(1, int(H * scale))), (12, 12, 14))
    src_path = paths["library"] / wrow["file"]
    with Image.open(src_path) as im:
        src = im.convert("RGB")
        for m in monitors:
            mw, mh = max(1, int(m["w"] * scale)), max(1, int(m["h"] * scale))
            # center-crop for the preview only; the original is untouched
            tile = ImageOps.fit(src, (mw, mh), method=Image.Resampling.LANCZOS)
            canvas.paste(tile, (int((m.get("x", 0) - x0) * scale),
                                int((m.get("y", 0) - y0) * scale)))
    out = paths["data"] / "previews" / "devices"
    out.mkdir(parents=True, exist_ok=True)
    name = f"profile-{pid}-{wid}.jpg"
    canvas.save(out / name, "JPEG", quality=88)
    return {"path": f"data/previews/devices/{name}", "width": canvas.width,
            "height": canvas.height, "profile": prof["name"]}
