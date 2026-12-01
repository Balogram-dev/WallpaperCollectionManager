"""Phase 2: import the existing catalog into SQLite with stable identity.

Identity = content MD5, computed fresh from the files (the catalog has no md5
column). Original↔derivative relationships are derived from slug+source+pin and
verified strictly: every Converted row must match exactly one Original.

The library itself is only ever READ here — the migration writes data/app.db
and data/migration-report.json and nothing else.
"""
import hashlib
import json
import sqlite3
import time
from datetime import date
from pathlib import Path

from .paths import locate
from .quality import SCHEMA as QUALITY_SCHEMA

SCHEMA = """
CREATE TABLE wallpapers (
  id TEXT PRIMARY KEY, md5 TEXT NOT NULL, file TEXT NOT NULL, name TEXT NOT NULL,
  category TEXT, category_source TEXT, tags TEXT, resolution TEXT,
  w INTEGER, h INTEGER, orientation TEXT, aspect REAL, aspect_label TEXT,
  format TEXT, bytes INTEGER, title TEXT, source TEXT, pin TEXT,
  status TEXT, device TEXT, slug TEXT, thumb TEXT
);
CREATE INDEX idx_wall_md5 ON wallpapers(md5);
CREATE INDEX idx_wall_cat ON wallpapers(category);
CREATE INDEX idx_wall_status ON wallpapers(status);
CREATE TABLE relationships (
  original_id TEXT NOT NULL, derivative_id TEXT NOT NULL, kind TEXT NOT NULL,
  PRIMARY KEY (original_id, derivative_id, kind)
);
CREATE TABLE dup_groups (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kept_id TEXT, kept_path TEXT, dropped TEXT
);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS favorites (
  wallpaper_id TEXT PRIMARY KEY, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS collections (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS collection_items (
  collection_id INTEGER NOT NULL, wallpaper_id TEXT NOT NULL, added_at TEXT NOT NULL,
  PRIMARY KEY (collection_id, wallpaper_id)
);
CREATE INDEX IF NOT EXISTS idx_ci_wall ON collection_items(wallpaper_id);
"""


def md5_file(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def row_from_catalog(it: dict, digest: str, category: str | None = None) -> dict:
    """A `wallpapers` row from one catalog record (shared with the cloud sync)."""
    return {
        "id": it["id"], "md5": digest, "file": it["file"], "name": it["name"],
        # manual overrides are the latest human judgement; catalog reflects build-time value
        "category": category or it["category"],
        "category_source": "manual" if category else "auto",
        "tags": it.get("tags", ""), "resolution": it["resolution"],
        "w": it["w"], "h": it["h"], "orientation": it["orientation"],
        "aspect": it["aspect"], "aspect_label": it.get("aspect_label", ""),
        "format": it["format"], "bytes": it["bytes"], "title": it.get("title", ""),
        "source": it.get("source", ""), "pin": it.get("pin", ""),
        "status": it["status"], "device": it["device"], "slug": it.get("slug", ""),
        "thumb": f"Wallpapers/Previews/Thumbs/{it['id']}.jpg",
    }


def migrate_library(root: Path | None = None) -> dict:
    """Rebuild data/app.db from the existing catalog. Returns the migration report."""
    paths = locate(root)
    t0 = time.time()
    cat = json.loads(paths["catalog"].read_text(encoding="utf-8"))
    items = cat["wallpapers"]

    overrides = {}
    if paths["overrides"].exists():
        overrides = json.loads(paths["overrides"].read_text(encoding="utf-8"))

    paths["data"].mkdir(parents=True, exist_ok=True)
    # user data survives a re-import: stash it before the DB is rebuilt
    kept_user = {"favorites": [], "collections": [], "collection_items": []}
    if paths["db"].exists():
        old = sqlite3.connect(paths["db"])
        try:
            for table in kept_user:
                if old.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                               (table,)).fetchone():
                    kept_user[table] = old.execute(f"SELECT * FROM {table}").fetchall()
        finally:
            old.close()
        paths["db"].unlink()
    con = sqlite3.connect(paths["db"])
    con.executescript(SCHEMA + QUALITY_SCHEMA)

    problems, missing_thumbs, rows, by_file = [], [], [], {}
    for it in items:
        p = paths["library"] / it["file"]
        if not p.exists():
            problems.append(f"MISSING {it['file']}")
            continue
        if p.stat().st_size != it["bytes"]:
            problems.append(f"SIZE MISMATCH {it['file']}")
        digest = md5_file(p)
        thumb_rel = f"Wallpapers/Previews/Thumbs/{it['id']}.jpg"
        if not (paths["root"] / thumb_rel).exists():
            missing_thumbs.append(it["id"])
        row = row_from_catalog(it, digest, overrides.get(digest))
        rows.append(row)
        by_file[it["file"]] = row

    cols = list(rows[0].keys()) if rows else []
    con.executemany(
        f"INSERT INTO wallpapers ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
        [[r[c] for c in cols] for r in rows])

    # relationships: a Converted row must match exactly one Original by slug+source+pin
    originals = [r for r in rows if r["status"] == "Original"]
    rel_index = {}
    for r in originals:
        rel_index.setdefault((r["slug"], r["source"], r["pin"]), []).append(r)
    relationships, unmatched = [], []
    for conv in [r for r in rows if r["status"] == "Converted"]:
        cands = rel_index.get((conv["slug"], conv["source"], conv["pin"]), [])
        if len(cands) != 1:
            unmatched.append({"id": conv["id"], "matches": len(cands)})
            continue
        relationships.append((cands[0]["id"], conv["id"], "landscape-converted"))
    con.executemany("INSERT INTO relationships VALUES (?,?,?)", relationships)

    # duplicate records from the catalog (kept path -> kept id, dropped listed as-is)
    for g in cat.get("duplicate_groups", []):
        kept = by_file.get(g.get("kept", ""))
        con.execute("INSERT INTO dup_groups (kept_id, kept_path, dropped) VALUES (?,?,?)",
                    (kept["id"] if kept else None, g.get("kept", ""), json.dumps(g.get("dropped", []))))

    # manual category overrides applied at build time are recorded for the app
    manual = sum(1 for r in rows if r["category_source"] == "manual")

    con.executemany("INSERT INTO meta VALUES (?,?)", [
        ("generated", date.today().isoformat()),
        ("catalog_rows", str(cat.get("count", len(items)))),
        ("registered", str(len(rows))),
        ("identity", "content-md5"),
    ])

    # restore favorites/collections, keeping only wallpapers that still exist
    valid = {r["id"] for r in rows}
    con.executemany("INSERT OR IGNORE INTO favorites(wallpaper_id, created_at) VALUES (?,?)",
                    [(w, c) for (w, c) in kept_user["favorites"] if w in valid])
    kept_cids = set()
    for cid, name, created in kept_user["collections"]:
        con.execute("INSERT OR IGNORE INTO collections(id, name, created_at) VALUES (?,?,?)",
                    (cid, name, created))
        kept_cids.add(cid)
    con.executemany(
        "INSERT OR IGNORE INTO collection_items(collection_id, wallpaper_id, added_at) VALUES (?,?,?)",
        [(c, w, a) for (c, w, a) in kept_user["collection_items"]
         if c in kept_cids and w in valid])

    con.commit()
    con.close()

    report = {
        "catalog_rows": len(items),
        "registered": len(rows),
        "problems": problems[:30],
        "problem_count": len(problems),
        "relationships": len(relationships),
        "converted_rows": sum(1 for r in rows if r["status"] == "Converted"),
        "unmatched_converted": unmatched[:10],
        "overrides_applied": manual,
        "missing_thumbnails": missing_thumbs[:10],
        "duplicate_groups": len(cat.get("duplicate_groups", [])),
        "db": str(paths["db"]),
        "duration_s": round(time.time() - t0, 1),
        "ok": (not problems and not unmatched
               and len(rows) == len(items)
               and len(relationships) == sum(1 for r in rows if r["status"] == "Converted")),
    }
    report_path = paths["data"] / "migration-report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
