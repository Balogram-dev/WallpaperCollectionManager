"""Phase 12: reports, analytics and exports."""
import csv
import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from .paths import locate


def _rw(root=None):
    return sqlite3.connect(locate(root)["db"])


def _one(con, sql, args=()):
    return con.execute(sql, args).fetchone()[0]


def overview(root=None) -> dict:
    con = _rw(root)
    try:
        total = _one(con, "SELECT COUNT(*) FROM wallpapers")
        size = _one(con, "SELECT COALESCE(SUM(bytes),0) FROM wallpapers")
        tiers = dict(con.execute("SELECT resolution,COUNT(*) FROM wallpapers GROUP BY 1"))
        status = dict(con.execute("SELECT status,COUNT(*) FROM wallpapers GROUP BY 1"))
        orientation = dict(con.execute("SELECT orientation,COUNT(*) FROM wallpapers GROUP BY 1"))
        cat = dict(con.execute("SELECT category,COUNT(*) FROM wallpapers GROUP BY 1 ORDER BY 2 DESC"))
        dup_total = _one(con, "SELECT COUNT(*) FROM dup_pairs") if _table(con, "dup_pairs") else 0
        dup_decided = _one(con, "SELECT COUNT(*) FROM dup_pairs WHERE decision IS NOT NULL") if _table(con, "dup_pairs") else 0
        reclaim = 0
        if _table(con, "dup_pairs"):
            reclaim = _one(con, """SELECT COALESCE(SUM(wb.bytes),0) FROM dup_pairs p
                JOIN wallpapers wa ON wa.id=p.a_id JOIN wallpapers wb ON wb.id=p.b_id
                WHERE p.decision='duplicate' AND p.keeper='a'""")
            reclaim += _one(con, """SELECT COALESCE(SUM(wa.bytes),0) FROM dup_pairs p
                JOIN wallpapers wa ON wa.id=p.a_id JOIN wallpapers wb ON wb.id=p.b_id
                WHERE p.decision='duplicate' AND p.keeper='b'""")
        quality = {}
        if _table(con, "scan_results"):
            quality = {
                "scanned": _one(con, "SELECT COUNT(*) FROM scan_results"),
                "avg_score": _one(con, "SELECT ROUND(AVG(quality_score),1) FROM scan_results"),
                "review": _one(con, "SELECT COUNT(*) FROM scan_results WHERE review=1"),
                "invalid": _one(con, "SELECT COUNT(*) FROM scan_results WHERE issues LIKE '%invalid%'"),
            }
        meta = {}
        if _table(con, "metadata_results"):
            meta = {
                "queue": _one(con, "SELECT COUNT(*) FROM metadata_results WHERE needs_review=1"),
                "low_confidence": _one(con, "SELECT COUNT(*) FROM metadata_results WHERE confidence<0.5"),
            }
        jobs = {}
        if _table(con, "edit_jobs"):
            jobs["edit_jobs"] = _one(con, "SELECT COUNT(*) FROM edit_jobs")
        if _table(con, "download_jobs"):
            jobs["download_jobs"] = _one(con, "SELECT COUNT(*) FROM download_jobs")
        inbox = _one(con, "SELECT COUNT(*) FROM inbox_items WHERE status='pending'") if _table(con, "inbox_items") else 0
        return {
            "generated": datetime.now().isoformat(timespec="seconds"),
            "library": {"total": total, "bytes": size, "gb": round(size / 1073741824, 2),
                        "tiers": tiers, "status": status, "orientation": orientation},
            "categories": cat,
            "duplicates": {"pairs": dup_total, "decided": dup_decided,
                            "reclaimable_bytes": reclaim},
            "quality": quality, "metadata": meta, "processing": jobs, "inbox_pending": inbox,
        }
    finally:
        con.close()


def _table(con, name: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                       (name,)).fetchone() is not None


def rows_for(kind: str, root=None) -> list[dict]:
    con = _rw(root)
    con.row_factory = sqlite3.Row
    try:
        if kind == "library":
            return [dict(r) for r in con.execute(
                "SELECT id,name,category,resolution,w,h,bytes,status,device,file "
                "FROM wallpapers ORDER BY id")]
        if kind == "categories":
            return [dict(r) for r in con.execute(
                "SELECT category,COUNT(*) count,COALESCE(SUM(bytes),0) bytes "
                "FROM wallpapers GROUP BY category ORDER BY count DESC")]
        if kind == "storage":
            return [dict(r) for r in con.execute(
                "SELECT device,resolution,COUNT(*) count,COALESCE(SUM(bytes),0) bytes "
                "FROM wallpapers GROUP BY device,resolution ORDER BY bytes DESC")]
        if kind == "duplicates":
            if not _table(con, "dup_pairs"):
                return []
            return [dict(r) for r in con.execute(
                "SELECT p.id,p.a_id,wa.name a_name,p.b_id,wb.name b_name,p.kind,"
                "p.distance,p.similarity,p.decision,p.keeper FROM dup_pairs p "
                "JOIN wallpapers wa ON wa.id=p.a_id JOIN wallpapers wb ON wb.id=p.b_id "
                "ORDER BY p.similarity DESC")]
        if kind == "quality":
            if not _table(con, "scan_results"):
                return []
            return [dict(r) for r in con.execute(
                "SELECT wallpaper_id,width,height,format,quality_score,issues,review "
                "FROM scan_results ORDER BY quality_score ASC")]
        if kind == "metadata":
            return [dict(r) for r in con.execute(
                "SELECT category,COUNT(*) count,"
                "SUM(CASE WHEN category_source='manual' THEN 1 ELSE 0 END) manual,"
                "SUM(CASE WHEN TRIM(COALESCE(title,''))='' THEN 1 ELSE 0 END) missing_title "
                "FROM wallpapers GROUP BY category ORDER BY count DESC")]
        if kind == "processing":
            out = []
            if _table(con, "edit_jobs"):
                out += [{"kind": "edit", **dict(r)} for r in con.execute(
                    "SELECT id,status,total,done,failed,created_at,finished_at FROM edit_jobs")]
            if _table(con, "download_jobs"):
                out += [{"kind": "download", **dict(r)} for r in con.execute(
                    "SELECT id,status,total,done,failed,created_at,finished_at FROM download_jobs")]
            return out
        raise ValueError(f"unknown report: {kind}")
    finally:
        con.close()


REPORTS = ["library", "categories", "storage", "duplicates", "quality", "metadata", "processing"]


def export(kind: str, fmt: str = "csv", root=None) -> dict:
    rows = rows_for(kind, root)
    if fmt not in ("csv", "json"):
        raise ValueError("format must be csv or json")
    paths = locate(root)
    out_dir = paths["data"] / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{kind}-{date.today().isoformat()}.{fmt}"
    if fmt == "json":
        path.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    else:
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            if rows:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)
            else:
                f.write("")
    return {"path": str(path), "rows": len(rows), "format": fmt, "kind": kind}


def exports_list(root=None) -> dict:
    paths = locate(root)
    out_dir = paths["data"] / "exports"
    if not out_dir.exists():
        return {"exports": []}
    files = sorted(out_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)[:50]
    return {"exports": [{"name": p.name, "bytes": p.stat().st_size,
                         "modified": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")}
                        for p in files]}
