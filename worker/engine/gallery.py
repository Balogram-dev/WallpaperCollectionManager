"""Phase 10: similar / random discovery and original export."""
import shutil
import sqlite3
from pathlib import Path

from PIL import Image

from . import duplicates
from .paths import locate


def _rw(root=None):
    return sqlite3.connect(locate(root)["db"])


def _target_hash(con, root, wid):
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT * FROM image_hashes WHERE wallpaper_id=?", (wid,)).fetchone()
    if row:
        return row["phash"], row["dhash"]
    w = con.execute("SELECT file,thumb FROM wallpapers WHERE id=?", (wid,)).fetchone()
    if not w:
        raise LookupError(f"no wallpaper with id {wid}")
    with Image.open(duplicates._source_path(root, w["file"], w["thumb"])) as im:
        g = im.convert("L")
        return duplicates.phash(g), duplicates.dhash(g)


def similar(wid: str, limit: int = 24, root=None) -> dict:
    con = _rw(root)
    try:
        target_p, target_d = _target_hash(con, root, wid)
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT w.id,w.name,w.thumb,w.file,w.w,w.h,w.category,w.resolution,h.md5,"
            "h.phash,h.dhash FROM wallpapers w LEFT JOIN image_hashes h ON h.wallpaper_id=w.id "
            "WHERE w.id<>?", (wid,)).fetchall()
        scored = []
        for r in rows:
            if not r["phash"]:
                continue
            d = min(duplicates.hamming(target_p, r["phash"]),
                    duplicates.hamming(target_d, r["dhash"]))
            scored.append({**dict(r), "distance": d,
                           "similarity": round(100 - d / 64 * 100, 1)})
        scored.sort(key=lambda x: (x["distance"], x["name"]))
        items = scored[:max(1, min(int(limit), 100))]
        return {"items": items, "total": len(scored)}
    finally:
        con.close()


def random_pick(count: int = 24, params: dict | None = None, root=None) -> dict:
    p = params or {}
    where, args = ["1=1"], []
    if p.get("category"):
        where.append("category=?")
        args.append(p["category"])
    if p.get("resolution"):
        where.append("resolution=?")
        args.append(p["resolution"])
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "SELECT id,name,thumb,file,w,h,category,resolution FROM wallpapers WHERE "
        + " AND ".join(where) + " ORDER BY RANDOM() LIMIT ?",
        args + [max(1, min(int(count), 100))])]
    con.close()
    return {"items": rows}


def export_original(wid: str, dest_dir: str | None = None, root=None) -> dict:
    paths = locate(root)
    con = _rw(root)
    row = con.execute("SELECT file,name FROM wallpapers WHERE id=?", (wid,)).fetchone()
    con.close()
    if not row:
        raise LookupError(f"no wallpaper with id {wid}")
    src = paths["library"] / row[0]
    if not src.exists():
        raise FileNotFoundError(f"missing file: {row[0]}")
    out_dir = Path(dest_dir) if dest_dir else (Path.home() / "Downloads")
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / src.name
    n = 1
    while dest.exists():
        dest = out_dir / f"{src.stem}-{n}{src.suffix}"
        n += 1
    shutil.copy2(src, dest)          # copy only, never move or modify
    return {"path": str(dest), "bytes": dest.stat().st_size, "name": dest.name}
