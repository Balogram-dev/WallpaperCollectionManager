"""Phase 11: automation and maintenance jobs.

Incremental inbox validation, missing-thumbnail repair and catalog sync run as
recorded jobs. Interrupted jobs are marked on startup; every failure is logged.
"""
import csv
import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from PIL import Image

from . import metadata, quality
from .paths import locate

SCHEMA = """
CREATE TABLE IF NOT EXISTS maintenance_jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'running', total INTEGER NOT NULL DEFAULT 0,
  done INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0,
  error TEXT, created_at TEXT NOT NULL, finished_at TEXT
);
CREATE TABLE IF NOT EXISTS job_errors (
  id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER NOT NULL,
  item TEXT, error TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_job_errors ON job_errors(job_id);
"""

CSV_COLUMNS = ["ID", "File", "Name", "Category", "CategorySource", "Tags", "Resolution",
               "Width", "Height", "Orientation", "Aspect", "Format", "Bytes", "Title",
               "Source", "Pin", "Status", "Device", "Slug", "Thumb"]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _con(root=None):
    return sqlite3.connect(locate(root)["db"])


def ensure(root=None):
    p = locate(root)["db"]
    if not p.exists():
        raise FileNotFoundError("library not migrated yet — run migrate_library first")
    con = _con(root)
    try:
        con.executescript(SCHEMA)
        cols = {r[1] for r in con.execute("PRAGMA table_info(inbox_items)")}
        if cols:
            if "suggested" not in cols:
                con.execute("ALTER TABLE inbox_items ADD COLUMN suggested TEXT")
            if "quality_score" not in cols:
                con.execute("ALTER TABLE inbox_items ADD COLUMN quality_score REAL")
        con.commit()
    finally:
        con.close()


def _rw(root=None):
    # schema is idempotent: keep direct engine calls working outside the server
    ensure(root)
    return _con(root)


def recover(root=None):
    ensure(root)
    con = _rw(root)
    cur = con.execute("UPDATE maintenance_jobs SET status='interrupted' "
                      "WHERE status='running'")
    con.commit()
    con.close()
    return {"recovered": cur.rowcount}


def _log(con, job_id, item, error):
    con.execute("INSERT INTO job_errors(job_id,item,error,created_at) VALUES (?,?,?,?)",
                (job_id, str(item), str(error), _now()))


def run_sync(kind: str, root=None, job_id: int | None = None) -> dict:
    """Synchronous worker used by the thread and by tests."""
    paths = locate(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    done = failed = 0
    errors = []
    try:
        if kind == "inbox":
            rows = con.execute("SELECT * FROM inbox_items WHERE status='pending'").fetchall()
            total = len(rows)
            for r in rows:
                try:
                    p = Path(r["path"])
                    with Image.open(p) as im:
                        im.verify()
                    with Image.open(p) as im:
                        w, h = im.size
                        metrics = quality._metrics(im.convert("RGB"))
                    score = quality._score(w, h, metrics)
                    suggested, conf, _ = metadata.classify(r["name"] or "")
                    con.execute("UPDATE inbox_items SET w=?,h=?,bytes=?,suggested=?,"
                                "quality_score=? WHERE id=?",
                                (w, h, p.stat().st_size if p.exists() else r["bytes"],
                                 suggested, score, r["id"]))
                    done += 1
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    errors.append((r["id"], str(e)))
                    _log(con, job_id or 0, r["id"], e)
                con.commit()
        elif kind == "thumbs":
            rows = con.execute("SELECT id,file,thumb FROM wallpapers").fetchall()
            total = len(rows)
            for r in rows:
                # thumbnails are stored root-relative ("Wallpapers/Previews/…");
                # accept legacy library-relative rows too
                rel = str(r["thumb"] or "")
                as_root = paths["root"] / rel
                thumb = as_root if rel.replace("\\", "/").startswith("Wallpapers/") \
                    else paths["library"] / rel
                if thumb.exists():
                    continue
                try:
                    with Image.open(paths["library"] / r["file"]) as im:
                        thumb.parent.mkdir(parents=True, exist_ok=True)
                        im.convert("RGB").resize((140, 90)).save(thumb, "JPEG")
                    done += 1
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    errors.append((r["id"], str(e)))
                    _log(con, job_id or 0, r["id"], e)
                con.commit()
        elif kind == "catalog":
            rows = con.execute("SELECT * FROM wallpapers ORDER BY id").fetchall()
            total = len(rows)
            cat_dir = paths["library"] / "Wallpaper-Catalog"
            cat_dir.mkdir(parents=True, exist_ok=True)
            js, cs = cat_dir / "catalog.json", cat_dir / "catalog.csv"
            if js.exists():
                (cat_dir / "catalog.backup.json").write_bytes(js.read_bytes())
            old_groups = []
            if js.exists():
                try:
                    old_groups = json.loads(js.read_text(encoding="utf-8")).get("duplicate_groups", [])
                except Exception:  # noqa: BLE001
                    old_groups = []
            items = [{k: r[k] for k in r.keys() if k != "thumb"} for r in rows]
            for it in items:
                it["thumb"] = f"Previews/Thumbs/{it['id']}.jpg"
            js.write_text(json.dumps({
                "generated": _now(), "count": len(items),
                "wallpapers": items, "duplicate_groups": old_groups,
            }, indent=1, ensure_ascii=False), encoding="utf-8")
            with cs.open("w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(CSV_COLUMNS)
                for r in rows:
                    w.writerow([r["id"], r["file"], r["name"], r["category"],
                                r["category_source"], r["tags"], r["resolution"],
                                r["w"], r["h"], r["orientation"], r["aspect"],
                                r["format"], r["bytes"], r["title"], r["source"],
                                r["pin"], r["status"], r["device"], r["slug"],
                                r["thumb"]])
            done = len(rows)
        else:
            raise ValueError(f"unknown maintenance job: {kind}")
        if job_id:
            con.execute("UPDATE maintenance_jobs SET status='done',done=?,failed=?,"
                        "finished_at=? WHERE id=?", (done, failed, _now(), job_id))
            con.commit()
        return {"kind": kind, "total": total, "done": done, "failed": failed,
                "errors": [{"item": i, "error": e} for i, e in errors[:20]]}
    finally:
        con.close()


def run(kind: str, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    cur = con.execute("INSERT INTO maintenance_jobs(kind,status,created_at) "
                      "VALUES (?,'running',?)", (kind, _now()))
    job_id = cur.lastrowid
    con.commit()
    con.close()

    def worker():
        try:
            run_sync(kind, root, job_id)
        except Exception as e:  # noqa: BLE001
            c = _rw(root)
            c.execute("UPDATE maintenance_jobs SET status='failed',error=?,finished_at=? "
                      "WHERE id=?", (str(e), _now(), job_id))
            c.commit()
            c.close()

    threading.Thread(target=worker, daemon=True, name=f"maintenance-{job_id}").start()
    return {"job_id": job_id, "kind": kind}


def jobs(limit: int = 20, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "SELECT * FROM maintenance_jobs ORDER BY id DESC LIMIT ?", (max(1, min(limit, 100)),))]
    con.close()
    return {"jobs": rows}


def errors(job_id: int | None = None, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    if job_id:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM job_errors WHERE job_id=? ORDER BY id DESC LIMIT 200", (int(job_id),))]
    else:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM job_errors ORDER BY id DESC LIMIT 200")]
    con.close()
    return {"errors": rows}


def catalog_status(root=None) -> dict:
    paths = locate(root)
    js = paths["library"] / "Wallpaper-Catalog" / "catalog.json"
    con = _rw(root)
    db_count = con.execute("SELECT COUNT(*) FROM wallpapers").fetchone()[0]
    con.close()
    if not js.exists():
        return {"exists": False, "db_count": db_count, "catalog_count": 0}
    try:
        data = json.loads(js.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"exists": True, "error": str(e), "db_count": db_count}
    return {"exists": True, "db_count": db_count, "catalog_count": data.get("count", 0),
            "generated": data.get("generated"), "synced": data.get("count") == db_count,
            "backup": (js.parent / "catalog.backup.json").exists()}
