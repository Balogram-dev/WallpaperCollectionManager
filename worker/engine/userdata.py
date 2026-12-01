"""Phase 3: user-owned data (favorites, collections).

Kept in the same data/app.db as the catalog import, but in separate tables that
the migration preserves across re-imports (see migrate.py). The library files
are never touched here.
"""
import sqlite3
from datetime import datetime
from .paths import locate

USER_SCHEMA = """
CREATE TABLE IF NOT EXISTS favorites (
  wallpaper_id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS collections (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS collection_items (
  collection_id INTEGER NOT NULL,
  wallpaper_id TEXT NOT NULL,
  added_at TEXT NOT NULL,
  PRIMARY KEY (collection_id, wallpaper_id)
);
CREATE INDEX IF NOT EXISTS idx_ci_wall ON collection_items(wallpaper_id);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def ensure(root=None) -> None:
    """Create the user tables on an already-migrated database (idempotent)."""
    p = locate(root)["db"]
    if not p.exists():
        raise FileNotFoundError("library not migrated yet — run migrate_library first")
    con = sqlite3.connect(p)
    try:
        con.executescript(USER_SCHEMA)
        con.commit()
    finally:
        con.close()


def _rw(root=None) -> sqlite3.Connection:
    con = sqlite3.connect(locate(root)["db"])
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _ids(ids) -> list[str]:
    if isinstance(ids, str):
        ids = [ids]
    return [str(i) for i in (ids or [])]


def favorites_set(ids, on: bool = True, root=None) -> dict:
    ids = _ids(ids)
    con = _rw(root)
    try:
        if on:
            con.executemany(
                "INSERT OR IGNORE INTO favorites(wallpaper_id, created_at) VALUES (?,?)",
                [(i, _now()) for i in ids])
        else:
            con.executemany("DELETE FROM favorites WHERE wallpaper_id=?", [(i,) for i in ids])
        con.commit()
        total = con.execute("SELECT COUNT(*) FROM favorites").fetchone()[0]
    finally:
        con.close()
    return {"updated": len(ids), "favorites": total}


def favorites_toggle(wid: str, root=None) -> dict:
    con = _rw(root)
    try:
        exists = con.execute(
            "SELECT 1 FROM favorites WHERE wallpaper_id=?", (wid,)).fetchone() is not None
        if exists:
            con.execute("DELETE FROM favorites WHERE wallpaper_id=?", (wid,))
        else:
            con.execute("INSERT INTO favorites(wallpaper_id, created_at) VALUES (?,?)",
                        (wid, _now()))
        con.commit()
        total = con.execute("SELECT COUNT(*) FROM favorites").fetchone()[0]
    finally:
        con.close()
    return {"id": wid, "favorite": not exists, "favorites": total}


def collections_list(root=None) -> dict:
    con = _rw(root)
    try:
        rows = con.execute(
            "SELECT c.id, c.name, c.created_at, COUNT(ci.wallpaper_id) "
            "FROM collections c LEFT JOIN collection_items ci ON ci.collection_id=c.id "
            "GROUP BY c.id ORDER BY c.name COLLATE NOCASE").fetchall()
    finally:
        con.close()
    return {"collections": [
        {"id": r[0], "name": r[1], "created_at": r[2], "count": r[3]} for r in rows]}


def collections_create(name: str, root=None) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("collection name is required")
    con = _rw(root)
    try:
        try:
            cur = con.execute("INSERT INTO collections(name, created_at) VALUES (?,?)",
                              (name, _now()))
        except sqlite3.IntegrityError:
            raise ValueError(f"a collection named '{name}' already exists") from None
        con.commit()
        row = con.execute("SELECT id, name, created_at FROM collections WHERE id=?",
                          (cur.lastrowid,)).fetchone()
    finally:
        con.close()
    return {"id": row[0], "name": row[1], "created_at": row[2], "count": 0}


def collections_rename(cid: int, name: str, root=None) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("collection name is required")
    con = _rw(root)
    try:
        try:
            cur = con.execute("UPDATE collections SET name=? WHERE id=?", (name, int(cid)))
        except sqlite3.IntegrityError:
            raise ValueError(f"a collection named '{name}' already exists") from None
        if cur.rowcount == 0:
            raise LookupError(f"no collection with id {cid}")
        con.commit()
    finally:
        con.close()
    return {"id": int(cid), "name": name}


def collections_delete(cid: int, root=None) -> dict:
    con = _rw(root)
    try:
        con.execute("DELETE FROM collection_items WHERE collection_id=?", (int(cid),))
        cur = con.execute("DELETE FROM collections WHERE id=?", (int(cid),))
        con.commit()
        deleted = cur.rowcount > 0
    finally:
        con.close()
    if not deleted:
        raise LookupError(f"no collection with id {cid}")
    return {"deleted": True, "id": int(cid)}


def _require_collection(con, cid: int) -> None:
    if not con.execute("SELECT 1 FROM collections WHERE id=?", (int(cid),)).fetchone():
        raise LookupError(f"no collection with id {cid}")


def collections_add(cid: int, ids, root=None) -> dict:
    ids = _ids(ids)
    con = _rw(root)
    try:
        _require_collection(con, cid)
        con.executemany(
            "INSERT OR IGNORE INTO collection_items(collection_id, wallpaper_id, added_at) "
            "VALUES (?,?,?)", [(int(cid), i, _now()) for i in ids])
        con.commit()
        total = con.execute(
            "SELECT COUNT(*) FROM collection_items WHERE collection_id=?", (int(cid),)).fetchone()[0]
    finally:
        con.close()
    return {"collection_id": int(cid), "added": len(ids), "count": total}


def collections_remove(cid: int, ids, root=None) -> dict:
    ids = _ids(ids)
    con = _rw(root)
    try:
        _require_collection(con, cid)
        con.executemany(
            "DELETE FROM collection_items WHERE collection_id=? AND wallpaper_id=?",
            [(int(cid), i) for i in ids])
        con.commit()
        total = con.execute(
            "SELECT COUNT(*) FROM collection_items WHERE collection_id=?", (int(cid),)).fetchone()[0]
    finally:
        con.close()
    return {"collection_id": int(cid), "removed": len(ids), "count": total}
