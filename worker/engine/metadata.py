"""Phase 6: classification, categories/subcategories and metadata management.

Existing classifications are preserved. Suggestions are advisory: a manual
change always wins (`category_source='manual'`) and is recorded in history.
Unknown metadata is never invented — no keyword hit means no suggestion.
"""
import json
import re
import sqlite3
from datetime import datetime

from .paths import locate

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  parent_id INTEGER,
  color TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS metadata_results (
  wallpaper_id TEXT PRIMARY KEY,
  confidence REAL NOT NULL,
  suggested TEXT,
  reasons TEXT,
  needs_review INTEGER NOT NULL,
  computed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS metadata_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  wallpaper_id TEXT NOT NULL, field TEXT NOT NULL,
  old_value TEXT, new_value TEXT, changed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_meta_review ON metadata_results(needs_review);
"""

RULES = [
    ("Anime", ["anime", "manga", "naruto", "one piece", "demon slayer", "goku", "dragon ball",
               "jujutsu", "attack on titan", "aot", "chainsaw man", "luffy", "zoro", "gojo",
               "evangelion", "ghibli", "waifu", "sasuke", "kakashi", "tanjiro", "levi",
               "sukuna", "nezuko", "hinata", "itachi", "madara", "eren", "mikasa",
               "solo leveling", "blue lock", "hunter x hunter", "dandadan"]),
    ("Gaming", ["gaming", "game", "gamer", "cyberpunk", "minecraft", "valorant", "witcher",
                "elden ring", "god of war", "assassin", "pubg", "fortnite", "league of legends",
                "gta", "call of duty", "sekiro", "horizon forbidden", "doom", "halo",
                "resident evil", "controller", "ps5", "xbox", "steam", "rpg", "nintendo",
                "gamepad", "rgb", "battle royale", "fps", "open world", "ghost of tsushima"]),
    ("Cars", ["car", "cars", "porsche", "ferrari", "lamborghini", "bmw", "mercedes", "audi",
              "jdm", "supra", "gtr", "bugatti", "mclaren", "dodge", "mustang", "tesla",
              "motorcycle", "bike", "automobile", "vehicle", "supercar", "challenger"]),
    ("Space", ["space", "galaxy", "nebula", "astronaut", "planet", "moon", "cosmos", "solar",
               "saturn", "jupiter", "mars", "universe", "black hole", "stars", "milky way", "nasa"]),
    ("Technology", ["technology", "tech", "cyber", "futuristic", "robot", "circuit", "neon",
                    "hacker", "artificial intelligence", "matrix", "digital", "hologram"]),
    ("Architecture", ["architecture", "building", "skyscraper", "interior", "house", "cathedral",
                      "temple", "bridge", "tower", "monument", "library"]),
    ("Cityscapes", ["city", "cityscape", "urban", "street", "tokyo", "new york", "skyline",
                    "downtown", "metropolis", "hong kong"]),
    ("Nature", ["nature", "mountain", "forest", "ocean", "sea", "beach", "sunset", "sunrise",
                "lake", "river", "waterfall", "tree", "snow", "desert", "clouds", "island",
                "volcano", "aurora", "flower", "field", "canyon", "jungle", "autumn", "winter",
                "landscape", "sky", "tropical", "grass", "hill", "valley", "glacier"]),
    ("Animals", ["animal", "cat", "dog", "lion", "tiger", "wolf", "bird", "eagle", "horse",
                 "shark", "whale", "bear", "fox", "deer", "snake", "panda", "leopard", "owl"]),
    ("Fantasy", ["fantasy", "dragon", "wizard", "magic", "elf", "kingdom", "castle", "mythical",
                 "lord of the rings", "sci-fi", "scifi", "alien", "medieval", "knight"]),
    ("Abstract", ["abstract", "pattern", "geometric", "gradient", "fluid", "digital art",
                  "render", "3d", "wave", "shape", "liquid", "smoke", "fractal"]),
    ("Minimalist", ["minimal", "minimalist", "simple", "clean", "plain"]),
    ("Luxury", ["luxury", "gold", "mansion", "private jet", "rolex", "rich", "premium",
                "elegant", "marble"]),
    ("Sports", ["sport", "football", "soccer", "basketball", "nba", "formula", "motogp",
                "cricket", "tennis", "boxing", "ufc", "messi", "ronaldo"]),
    ("Quotes", ["quote", "quotes", "motivational", "typography", "saying", "mindset",
                "inspirational", "caption", "words of"]),
]
DARK_WORDS = ["dark", "black", "amoled", "oled", "midnight", "noir", "shadow"]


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
        for (name,) in con.execute(
                "SELECT DISTINCT category FROM wallpapers WHERE TRIM(COALESCE(category,''))<>''"):
            con.execute("INSERT OR IGNORE INTO categories(name, created_at) VALUES (?,?)",
                        (name, _now()))
        con.commit()
    finally:
        con.close()


def classify(text: str) -> tuple[str | None, float, list[str]]:
    low = " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()) + " "
    scores = {}
    hits = {}
    for cat, words in RULES:
        found = [w for w in words if f" {w.strip()} " in low]
        if found:
            scores[cat] = len(found)
            hits[cat] = found[:4]
    dark = [w for w in DARK_WORDS if f" {w} " in low]
    if dark and not scores.get("Dark"):
        scores["Dark"] = len(dark)
        hits["Dark"] = dark[:4]
    if not scores:
        return None, 0.0, []
    best = max(scores, key=lambda c: scores[c])
    total = sum(scores.values())
    confidence = min(0.95, 0.30 + 0.12 * scores[best] + 0.20 * (scores[best] / total))
    return best, round(confidence, 2), hits[best]


def scan(root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT id, name, title, tags, category, category_source FROM wallpapers").fetchall()
    out = []
    for r in rows:
        text = " ".join([r["name"] or "", r["title"] or "", r["tags"] or ""])
        suggested, conf, hits = classify(text)
        reasons = ",".join(hits) if hits else ""
        manual = (r["category_source"] or "") == "manual"
        needs = 0 if manual else int(
            conf < 0.5 or not (r["category"] or "").strip()
            or (r["category"] or "") == "Uncategorized")
        out.append((r["id"], conf, suggested, reasons, needs, _now()))
    con.executemany("INSERT OR REPLACE INTO metadata_results VALUES (?,?,?,?,?,?)", out)
    con.commit()
    con.close()
    return stats(root)


def stats(root=None) -> dict:
    ensure(root)
    con = _rw(root)
    q = lambda sql: con.execute(sql).fetchone()[0]
    out = {
        "categories": q("SELECT COUNT(*) FROM categories WHERE parent_id IS NULL"),
        "subcategories": q("SELECT COUNT(*) FROM categories WHERE parent_id IS NOT NULL"),
        "scanned": q("SELECT COUNT(*) FROM metadata_results"),
        "low_confidence": q("SELECT COUNT(*) FROM metadata_results WHERE confidence<0.5"),
        "queue": q("SELECT COUNT(*) FROM metadata_results WHERE needs_review=1"),
        "uncategorized": q("SELECT COUNT(*) FROM wallpapers WHERE category='Uncategorized'"),
        "missing_titles": q("SELECT COUNT(*) FROM wallpapers WHERE TRIM(COALESCE(title,''))=''"),
        "manual": q("SELECT COUNT(*) FROM wallpapers WHERE category_source='manual'"),
    }
    con.close()
    return out


def categories(root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT c.id, c.name, c.parent_id, c.color, p.name parent, "
        "(SELECT COUNT(*) FROM wallpapers w WHERE w.category=c.name) count "
        "FROM categories c LEFT JOIN categories p ON p.id=c.parent_id "
        "ORDER BY COALESCE(p.name, c.name), c.parent_id IS NOT NULL, c.name").fetchall()
    con.close()
    return {"categories": [dict(r) for r in rows]}


def category_create(name: str, parent_id: int | None = None, root=None) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("category name is required")
    con = _rw(root)
    try:
        if parent_id:
            if not con.execute("SELECT 1 FROM categories WHERE id=?", (int(parent_id),)).fetchone():
                raise LookupError(f"no category with id {parent_id}")
            pname = con.execute("SELECT name FROM categories WHERE id=?",
                                (int(parent_id),)).fetchone()[0]
            if pname == name:
                raise ValueError("a subcategory needs a different name")
        try:
            cur = con.execute("INSERT INTO categories(name,parent_id,created_at) VALUES (?,?,?)",
                              (name, int(parent_id) if parent_id else None, _now()))
        except sqlite3.IntegrityError:
            raise ValueError(f"category '{name}' already exists") from None
        con.commit()
        row = con.execute("SELECT id,name,parent_id FROM categories WHERE id=?",
                          (cur.lastrowid,)).fetchone()
    finally:
        con.close()
    return {"id": row[0], "name": row[1], "parent_id": row[2]}


def category_delete(cid: int, root=None) -> dict:
    con = _rw(root)
    try:
        row = con.execute("SELECT name FROM categories WHERE id=?", (int(cid),)).fetchone()
        if not row:
            raise LookupError(f"no category with id {cid}")
        name = row[0]
        if con.execute("SELECT 1 FROM categories WHERE parent_id=?", (int(cid),)).fetchone():
            raise ValueError("remove subcategories first")
        used = con.execute("SELECT COUNT(*) FROM wallpapers WHERE category=?", (name,)).fetchone()[0]
        if used:
            raise ValueError(f"category is in use by {used} wallpapers")
        con.execute("DELETE FROM categories WHERE id=?", (int(cid),))
        con.commit()
    finally:
        con.close()
    return {"deleted": True, "id": int(cid)}


def queue(params: dict | None = None, root=None) -> dict:
    ensure(root)
    p = params or {}
    where, args = ["m.needs_review=1"], []
    if p.get("max_confidence") is not None:
        where.append("m.confidence<=?")
        args.append(float(p["max_confidence"]))
    limit = max(1, min(int(p.get("limit", 200)), 1000))
    offset = max(0, int(p.get("offset", 0)))
    sql = ("SELECT m.*, w.name, w.title, w.tags, w.category, w.category_source, w.thumb, "
           "w.w, w.h FROM metadata_results m JOIN wallpapers w ON w.id=m.wallpaper_id "
           "WHERE " + " AND ".join(where))
    con = _rw(root)
    con.row_factory = sqlite3.Row
    total = con.execute(f"SELECT COUNT(*) FROM ({sql})", args).fetchone()[0]
    items = [dict(r) for r in con.execute(
        f"{sql} ORDER BY m.confidence ASC, w.name LIMIT ? OFFSET ?", args + [limit, offset])]
    con.close()
    return {"total": total, "count": len(items), "offset": offset, "items": items}


def update(wid: str, fields: dict, root=None) -> dict:
    """Manual metadata edit. Category changes become authoritative (manual)."""
    allowed = {"category", "title", "tags"}
    con = _rw(root)
    con.row_factory = sqlite3.Row
    try:
        row = con.execute("SELECT category,title,tags FROM wallpapers WHERE id=?", (wid,)).fetchone()
        if not row:
            raise LookupError(f"no wallpaper with id {wid}")
        sets, args = [], []
        for key in allowed:
            if key in fields and fields[key] is not None:
                new = str(fields[key]).strip()
                if new == (row[key] or ""):
                    continue
                sets.append(f"{key}=?")
                args.append(new)
                con.execute("INSERT INTO metadata_history(wallpaper_id,field,old_value,new_value,"
                            "changed_at) VALUES (?,?,?,?,?)", (wid, key, row[key], new, _now()))
                if key == "category":
                    sets.append("category_source=?")
                    args.append("manual")
        if sets:
            con.execute(f"UPDATE wallpapers SET {', '.join(sets)} WHERE id=?", args + [wid])
            con.execute("UPDATE metadata_results SET needs_review=0 WHERE wallpaper_id=?", (wid,))
        con.commit()
        out = dict(con.execute(
            "SELECT id, category, category_source, title, tags FROM wallpapers WHERE id=?",
            (wid,)).fetchone())
    finally:
        con.close()
    return out


def history(wid: str, root=None) -> dict:
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "SELECT * FROM metadata_history WHERE wallpaper_id=? ORDER BY id DESC", (wid,))]
    con.close()
    return {"history": rows}
