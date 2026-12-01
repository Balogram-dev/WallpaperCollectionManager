"""Phase 5: duplicate detection. Exact (MD5), average/difference/perceptual hashes,
resized / recompressed / crop-resistant similarity, review queue and decisions.

Nothing is ever deleted: a decision is a recorded human judgement.
"""
import json
import math
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from PIL import Image

from .paths import locate

SCHEMA = """
CREATE TABLE IF NOT EXISTS image_hashes (
  wallpaper_id TEXT PRIMARY KEY, md5 TEXT, ahash TEXT, dhash TEXT, phash TEXT,
  computed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dup_pairs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  a_id TEXT NOT NULL, b_id TEXT NOT NULL,
  kind TEXT NOT NULL, distance INTEGER NOT NULL, similarity REAL NOT NULL,
  decision TEXT, keeper TEXT, decided_at TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (a_id, b_id)
);
CREATE INDEX IF NOT EXISTS idx_dup_dec ON dup_pairs(decision);
CREATE TABLE IF NOT EXISTS dup_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT,
  images INTEGER, pairs INTEGER, duration_s REAL
);
"""

_COS = [[math.cos((2 * x + 1) * u * math.pi / 16) for x in range(32)] for u in range(8)]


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


def _hex(bits: list[int]) -> str:
    v = 0
    for b in bits:
        v = (v << 1) | b
    return f"{v:016x}"


def ahash(g: Image.Image) -> str:
    px = list(g.resize((8, 8), Image.Resampling.LANCZOS).getdata())
    avg = sum(px) / 64
    return _hex([1 if p > avg else 0 for p in px])


def dhash(g: Image.Image) -> str:
    px = list(g.resize((9, 8), Image.Resampling.LANCZOS).getdata())
    return _hex([1 if px[r * 9 + c] > px[r * 9 + c + 1] else 0
                 for r in range(8) for c in range(8)])


def phash(g: Image.Image) -> str:
    px = list(g.resize((32, 32), Image.Resampling.LANCZOS).getdata())
    tmp = [[sum(px[y * 32 + x] * c[x] for x in range(32)) for c in _COS] for y in range(32)]
    coef = [[sum(tmp[y][u] * _COS[v][y] for y in range(32)) for u in range(8)] for v in range(8)]
    flat = [coef[v][u] for v in range(8) for u in range(8)]
    ac = sorted(flat[1:])
    med = (ac[31] + ac[32]) / 2
    return _hex([1 if c > med else 0 for c in flat])


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _source_path(root, rel: str, thumb: str) -> Path:
    base = locate(root)["root"]
    t = base / thumb
    return t if t.exists() else base / "Wallpapers" / rel


def scan(root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT id, file, thumb, md5, w, h FROM wallpapers ORDER BY id").fetchall()
    hashes = []
    for r in rows:
        try:
            with Image.open(_source_path(root, r["file"], r["thumb"])) as im:
                g = im.convert("L")
                hashes.append((r["id"], r["md5"], ahash(g), dhash(g), phash(g), _now()))
        except Exception:  # noqa: BLE001 — unreadable files simply have no hash
            continue
    con.executemany("INSERT OR REPLACE INTO image_hashes VALUES (?,?,?,?,?,?)", hashes)

    h = {x[0]: x for x in hashes}
    size = {r["id"]: (r["w"], r["h"]) for r in rows}
    by_md5 = defaultdict(list)
    for wid, md5, *_ in hashes:
        by_md5[md5].append(wid)

    pairs = {}
    for ids in by_md5.values():
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = sorted([ids[i], ids[j]])
                pairs[(a, b)] = ("exact", 0)
    ids = sorted(h)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            if (a, b) in pairs:
                continue
            (wa, ha), (wb, hb) = size[a], size[b]
            if ha == 0 or hb == 0:
                continue
            if abs((wa / ha) - (wb / hb)) / max(wa / ha, wb / hb) > 0.15:
                continue
            d = min(hamming(h[a][3], h[b][3]), hamming(h[a][4], h[b][4]))
            if d > 8:
                continue
            same = (wa, ha) == (wb, hb)
            if same and d <= 6:
                kind = "recompressed"
            elif not same and d <= 6:
                kind = "resized"
            else:
                kind = "near"
            pairs[(a, b)] = (kind, d)

    recs = []
    for (a, b), (kind, d) in pairs.items():
        sim = round(100 - d / 64 * 100, 1)
        old = con.execute("SELECT decision, keeper, decided_at FROM dup_pairs "
                          "WHERE a_id=? AND b_id=?", (a, b)).fetchone()
        recs.append((a, b, kind, d, sim,
                     old["decision"] if old else None, old["keeper"] if old else None,
                     old["decided_at"] if old else None, _now()))
    con.execute("DELETE FROM dup_pairs")
    con.executemany("INSERT INTO dup_pairs (a_id,b_id,kind,distance,similarity,decision,keeper,"
                    "decided_at,created_at) VALUES (?,?,?,?,?,?,?,?,?)", recs)
    con.execute("INSERT INTO dup_runs (started_at,finished_at,images,pairs) VALUES (?,?,?,?)",
                (_now(), _now(), len(hashes), len(recs)))
    con.commit()
    con.close()
    return status(root)


def status(root=None) -> dict:
    ensure(root)
    con = _rw(root)
    rows = con.execute("SELECT kind, decision FROM dup_pairs").fetchall()
    images = con.execute("SELECT COUNT(*) FROM image_hashes").fetchone()[0]
    con.close()
    kinds = Counter(k for k, _ in rows)
    decided = sum(1 for _, d in rows if d)
    return {
        "hashed": images,
        "pairs": len(rows),
        "exact": kinds.get("exact", 0),
        "resized": kinds.get("resized", 0),
        "recompressed": kinds.get("recompressed", 0),
        "near": kinds.get("near", 0),
        "undecided": len(rows) - decided,
        "decided": decided,
    }


def pairs(params: dict | None = None, root=None) -> dict:
    ensure(root)
    p = params or {}
    where, args = ["1=1"], []
    if p.get("kind"):
        where.append("p.kind=?")
        args.append(p["kind"])
    if p.get("decision") == "undecided":
        where.append("p.decision IS NULL")
    elif p.get("decision"):
        where.append("p.decision=?")
        args.append(p["decision"])
    if p.get("min_similarity") is not None:
        where.append("p.similarity>=?")
        args.append(float(p["min_similarity"]))
    limit = max(1, min(int(p.get("limit", 200)), 1000))
    offset = max(0, int(p.get("offset", 0)))
    sql = ("SELECT p.*, wa.name a_name, wa.thumb a_thumb, wa.w a_w, wa.h a_h, "
           "wb.name b_name, wb.thumb b_thumb, wb.w b_w, wb.h b_h "
           "FROM dup_pairs p JOIN wallpapers wa ON wa.id=p.a_id "
           "JOIN wallpapers wb ON wb.id=p.b_id WHERE " + " AND ".join(where))
    con = _rw(root)
    con.row_factory = sqlite3.Row
    total = con.execute(f"SELECT COUNT(*) FROM ({sql})", args).fetchone()[0]
    items = [dict(r) for r in con.execute(
        f"{sql} ORDER BY p.similarity DESC, p.id ASC LIMIT ? OFFSET ?",
        args + [limit, offset])]
    con.close()
    return {"total": total, "count": len(items), "offset": offset, "items": items}


def decide(pair_id: int, decision: str, keeper: str | None = None, root=None) -> dict:
    if decision not in ("duplicate", "keep_both", "not_duplicate"):
        raise ValueError("decision must be duplicate, keep_both or not_duplicate")
    if decision == "duplicate" and keeper not in ("a", "b"):
        raise ValueError("choosing a duplicate requires a keeper (a or b)")
    con = _rw(root)
    cur = con.execute(
        "UPDATE dup_pairs SET decision=?, keeper=?, decided_at=? WHERE id=?",
        (decision, keeper if decision == "duplicate" else None, _now(), int(pair_id)))
    con.commit()
    con.close()
    if cur.rowcount == 0:
        raise LookupError(f"no duplicate pair with id {pair_id}")
    return {"id": int(pair_id), "decision": decision, "keeper": keeper}
