"""Read queries over data/app.db (dashboard stats, library browsing, item detail)."""
import json
import sqlite3
from .paths import locate

SORTS = {"name": "name", "pixels": "(w*h)", "kb": "bytes", "cat": "category"}


def _con(root=None):
    p = locate(root)["db"]
    if not p.exists():
        raise FileNotFoundError("library not migrated yet — run migrate_library first")
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def dashboard_stats(root=None) -> dict:
    con = _con(root)
    q1 = lambda sql: con.execute(sql).fetchone()[0]
    stats = {
        "total": q1("SELECT COUNT(*) FROM wallpapers"),
        "originals": q1("SELECT COUNT(*) FROM wallpapers WHERE status='Original'"),
        "converted": q1("SELECT COUNT(*) FROM wallpapers WHERE status='Converted'"),
        "by_resolution": dict(con.execute(
            "SELECT resolution, COUNT(*) FROM wallpapers GROUP BY 1 ORDER BY 2 DESC").fetchall()),
        "by_orientation": dict(con.execute(
            "SELECT orientation, COUNT(*) FROM wallpapers GROUP BY 1 ORDER BY 2 DESC").fetchall()),
        "by_device": dict(con.execute(
            "SELECT device, COUNT(*) FROM wallpapers GROUP BY 1 ORDER BY 2 DESC").fetchall()),
        "by_category": dict(con.execute(
            "SELECT category, COUNT(*) FROM wallpapers GROUP BY 1 ORDER BY 2 DESC").fetchall()),
        "by_format": dict(con.execute(
            "SELECT format, COUNT(*) FROM wallpapers GROUP BY 1 ORDER BY 2 DESC").fetchall()),
        "storage_bytes": q1("SELECT COALESCE(SUM(bytes),0) FROM wallpapers"),
        "categories": q1("SELECT COUNT(DISTINCT category) FROM wallpapers"),
        "manual_categories": q1("SELECT COUNT(*) FROM wallpapers WHERE category_source='manual'"),
        "favorites": 0, "collections": 0,
        "duplicate_candidates": q1("SELECT COUNT(*) FROM dup_groups"),
        "missing_titles": q1("SELECT COUNT(*) FROM wallpapers WHERE TRIM(COALESCE(title,''))=''"),
        "review_queue": q1("SELECT COUNT(*) FROM wallpapers WHERE category='Uncategorized'"),
    }
    con.close()
    return stats


def library_query(params: dict, root=None) -> dict:
    where, args = [], []
    if params.get("q"):
        where.append("(name LIKE ? OR title LIKE ? OR category LIKE ? OR tags LIKE ?)")
        like = f"%{params['q']}%"
        args += [like, like, like, like]
    for col, key in (("category", "category"), ("status", "status"),
                     ("resolution", "resolution"), ("orientation", "orientation"),
                     ("device", "device")):
        if params.get(key):
            where.append(f"{col} = ?")
            args.append(params[key])
    sort = SORTS.get(params.get("sort"), "name")
    order = "DESC" if params.get("order") == "desc" else "ASC"
    limit = max(1, min(int(params.get("limit", 200)), 1000))
    offset = max(0, int(params.get("offset", 0)))
    sql = "SELECT * FROM wallpapers" + (" WHERE " + " AND ".join(where) if where else "")
    total = _con(root).execute(
        f"SELECT COUNT(*) FROM ({sql})", args).fetchone()[0]  # noqa: S608 (whitelisted bits only)
    con = _con(root)
    cur = con.execute(f"{sql} ORDER BY {sort} {order}, name ASC LIMIT ? OFFSET ?",
                      args + [limit, offset])
    cols = [d[0] for d in cur.description]
    items = [dict(zip(cols, r)) for r in cur.fetchall()]
    con.close()
    return {"total": total, "count": len(items), "offset": offset, "items": items}


def library_item(wid: str, root=None) -> dict:
    con = _con(root)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT * FROM wallpapers WHERE id=?", (wid,)).fetchone()
    if not row:
        con.close()
        raise LookupError(f"no wallpaper with id {wid}")
    item = dict(row)
    item["derivatives"] = [dict(r) for r in con.execute(
        "SELECT w.* FROM relationships r JOIN wallpapers w ON w.id=r.derivative_id "
        "WHERE r.original_id=?", (wid,))]
    item["originals"] = [dict(r) for r in con.execute(
        "SELECT w.* FROM relationships r JOIN wallpapers w ON w.id=r.original_id "
        "WHERE r.derivative_id=?", (wid,))]
    con.close()
    return item


def migration_report(root=None) -> dict:
    p = locate(root)["data"] / "migration-report.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"migrated": False}
