"""Phase 9: discovery, download queue and validated inbox.

Adapters only use public, permitted endpoints. Pinterest and Magnific are marked
restricted (login/bot walls) and are never bypassed. Everything downloaded lands
in data/inbox and stays there until the user approves it; duplicates are
detected by MD5 before and after download.
"""
import hashlib
import json
import re
import shutil
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from PIL import Image

from .paths import locate

UA = "WallpaperCollectionManager/0.9 (personal collection)"
SCHEMA = """
CREATE TABLE IF NOT EXISTS download_jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT, query TEXT, status TEXT NOT NULL DEFAULT 'running',
  total INTEGER NOT NULL DEFAULT 0, done INTEGER NOT NULL DEFAULT 0,
  failed INTEGER NOT NULL DEFAULT 0, error TEXT,
  created_at TEXT NOT NULL, finished_at TEXT
);
CREATE TABLE IF NOT EXISTS download_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL, url TEXT NOT NULL, title TEXT, page TEXT, license TEXT,
  status TEXT NOT NULL DEFAULT 'pending', path TEXT, error TEXT, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dl_items_job ON download_items(job_id);
CREATE TABLE IF NOT EXISTS inbox_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  path TEXT NOT NULL, name TEXT, md5 TEXT, source TEXT, page TEXT, license TEXT,
  w INTEGER, h INTEGER, bytes INTEGER, status TEXT NOT NULL DEFAULT 'pending',
  duplicate_of TEXT, wallpaper_id TEXT, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inbox_status ON inbox_items(status);
"""

LICENSES = {
    "wallhaven": "Wallhaven — check each wallpaper's license on its page",
    "hdqwalls": "HDQwalls — free for personal desktop use",
    "pinterest": "Pinterest — original author retains all rights; personal use",
    "magnific": "Magnific — free-license photos; site blocks automated access",
    "unsplash": "Unsplash License — free to use",
    "pexels": "Pexels License — free to use",
    "manual": "User-provided file — verify rights before importing",
}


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
        con.commit()
    finally:
        con.close()


def _rw(root=None):
    # schema is idempotent: keep direct engine calls working outside the server
    ensure(root)
    return _con(root)


def _get(url: str, timeout=25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ---- adapters (search only; downloads are separate) -------------------------

def _wallhaven(query: str, limit: int) -> list[dict]:
    url = ("https://wallhaven.cc/api/v1/search?q=" + urllib.parse.quote(query)
           + f"&sorting=relevance&purity=100&per_page={min(limit, 24)}")
    data = json.loads(_get(url).decode("utf-8"))
    out = []
    for w in data.get("data", []):
        out.append({"url": w["path"], "page": w["url"], "title": w.get("id", ""),
                    "w": w.get("dimension_x"), "h": w.get("dimension_y"),
                    "license": LICENSES["wallhaven"]})
    return out


def _hdqwalls(query: str, limit: int) -> list[dict]:
    html = _get("https://www.hdqwalls.com/?s=" + urllib.parse.quote(query)).decode("utf-8", "ignore")
    seen, out = set(), []
    for m in re.finditer(r'https://images\.hdqwalls\.com/download/[^"\'\s]+?\.jpg', html):
        u = m.group(0)
        if u in seen:
            continue
        seen.add(u)
        out.append({"url": u, "page": "https://www.hdqwalls.com/", "title": "",
                    "license": LICENSES["hdqwalls"]})
        if len(out) >= limit:
            break
    return out


def _restricted(name: str):
    def adapter(query: str, limit: int):
        raise RuntimeError(
            f"{name} blocks automated access (login or bot wall). Use manual import "
            f"for files you obtained legitimately.")
    return adapter


def _unsplash(query: str, limit: int) -> list[dict]:
    key = __import__("engine.settings", fromlist=["get_settings"]).get_settings().get("unsplash_key", "")
    if not key:
        raise RuntimeError("Unsplash needs an API key (Settings → unsplash_key)")
    data = json.loads(_get("https://api.unsplash.com/search/photos?query="
                           + urllib.parse.quote(query) + f"&per_page={min(limit, 30)}"
                           "&client_id=" + urllib.parse.quote(key)).decode())
    return [{"url": p["urls"]["full"], "page": p["links"]["html"],
             "title": p.get("alt_description") or "", "w": p["width"], "h": p["height"],
             "license": LICENSES["unsplash"]} for p in data.get("results", [])]


def _pexels(query: str, limit: int) -> list[dict]:
    key = __import__("engine.settings", fromlist=["get_settings"]).get_settings().get("pexels_key", "")
    if not key:
        raise RuntimeError("Pexels needs an API key (Settings → pexels_key)")
    req = urllib.request.Request(
        "https://api.pexels.com/v1/search?query=" + urllib.parse.quote(query)
        + f"&per_page={min(limit, 30)}", headers={"Authorization": key, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = json.loads(r.read().decode())
    return [{"url": p["src"]["original"], "page": p["url"], "title": p.get("alt") or "",
             "w": p["width"], "h": p["height"], "license": LICENSES["pexels"]}
            for p in data.get("photos", [])]


ADAPTERS = {
    "wallhaven": _wallhaven,
    "hdqwalls": _hdqwalls,
    "unsplash": _unsplash,
    "pexels": _pexels,
    "pinterest": _restricted("Pinterest"),
    "magnific": _restricted("Magnific"),
}

# shown in Discover but never used automatically: there is no permitted way to
# search them, and nothing here scrapes a site or bypasses a login wall
DISABLED_SOURCES = {
    "reddit": {"license": "Reddit — posts belong to their authors; no public search API",
               "reason": "No permitted automated access."},
    "google": {"license": "Google Images — results point at third-party pages",
               "reason": "Paid API; terms forbid automated collection."},
}
RESTRICTED = {"pinterest", "magnific"}


def _settings(root=None) -> dict:
    from .settings import get_settings
    return get_settings(root)


KNOWN_SOURCES = frozenset(ADAPTERS) | frozenset(DISABLED_SOURCES)


def _source_enabled(source: str, root=None) -> bool:
    """Switched sources are off unless enabled; adapters registered at runtime
    (tests, future plugins) are not governed by the toggle."""
    if source not in KNOWN_SOURCES:
        return True
    return bool((_settings(root).get("downloadSources") or {}).get(source, False))


def sources(root=None) -> dict:
    enabled = _settings(root).get("downloadSources") or {}
    out = [{"id": k, "license": LICENSES.get(k, ""), "restricted": k in RESTRICTED,
            "needs_key": k in ("unsplash", "pexels"),
            "enabled": bool(enabled.get(k, False)), "reason": None}
           for k in ADAPTERS]
    out += [{"id": k, "license": meta["license"], "restricted": True, "needs_key": False,
             "enabled": bool(enabled.get(k, False)), "reason": meta["reason"]}
            for k, meta in DISABLED_SOURCES.items()]
    return {"sources": out}


def search(source: str, query: str, limit: int = 12, root=None) -> dict:
    if source in DISABLED_SOURCES and not _source_enabled(source, root):
        raise ValueError(f"{source} is disabled — {DISABLED_SOURCES[source]['reason']} "
                         f"Enable it in Settings → Discovery if you accept that.")
    if source not in ADAPTERS:
        raise ValueError(f"unknown source: {source}")
    if not _source_enabled(source, root):
        raise ValueError(f"{source} is disabled in Settings → Discovery")
    if not (query or "").strip():
        raise ValueError("a search query is required")
    items = ADAPTERS[source](query.strip(), max(1, min(int(limit), 30)))
    return {"source": source, "query": query, "items": items,
            "license": LICENSES.get(source, "")}


# ---- download queue --------------------------------------------------------

def _md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _download(url: str) -> bytes:
    return _get(url, timeout=60)


def enqueue(source: str, query: str, limit: int = 6, root=None) -> dict:
    out = search(source, query, limit, root=root)
    items = out["items"][:limit]
    if not items:
        raise ValueError("no results to download")
    con = _rw(root)
    cur = con.execute("INSERT INTO download_jobs(source,query,status,total,created_at) "
                      "VALUES (?,?,'running',?,?)", (source, query, len(items), _now()))
    job_id = cur.lastrowid
    for it in items:
        con.execute("INSERT INTO download_items(job_id,url,title,page,license,status,created_at) "
                    "VALUES (?,?,?,?,?,'pending',?)",
                    (job_id, it["url"], it.get("title", ""), it.get("page", ""),
                     it.get("license", ""), _now()))
    con.commit()
    con.close()
    threading.Thread(target=_run, args=(job_id, root), daemon=True,
                     name=f"download-job-{job_id}").start()
    return {"job_id": job_id, "total": len(items)}


def _run(job_id: int, root=None):
    paths = locate(root)
    inbox = paths["data"] / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    done = failed = 0
    try:
        items = con.execute("SELECT * FROM download_items WHERE job_id=? AND status='pending' "
                            "ORDER BY id", (job_id,)).fetchall()
        for it in items:
            status = con.execute("SELECT status FROM download_jobs WHERE id=?", (job_id,)).fetchone()
            if not status or status[0] == "cancel_requested":
                break
            err = None
            for attempt in (1, 2):
                try:
                    data = _download(it["url"])
                    break
                except Exception as e:  # noqa: BLE001 — retry once, then record
                    data, err = None, str(e)
                    if attempt == 1:
                        time.sleep(0.5)
            if not data:
                failed += 1
                con.execute("UPDATE download_items SET status='failed',error=? WHERE id=?",
                            (err, it["id"]))
            else:
                try:
                    from io import BytesIO
                    with Image.open(BytesIO(data)) as im:
                        im.verify()
                    md5 = _md5_bytes(data)
                    dup = con.execute("SELECT id FROM wallpapers WHERE md5=?", (md5,)).fetchone()
                    dup2 = con.execute("SELECT id FROM inbox_items WHERE md5=? AND status<>'rejected'",
                                       (md5,)).fetchone() if not dup else None
                    name = f"{md5[:12]}.jpg"
                    (inbox / name).write_bytes(data)
                    if dup or dup2:
                        target = f"w:{dup[0]}" if dup else f"inbox:{dup2[0]}"
                        con.execute("UPDATE download_items SET status='duplicate',path=? WHERE id=?",
                                    (str(inbox / name), it["id"]))
                        con.execute(
                            "INSERT INTO inbox_items(path,name,md5,source,page,license,status,"
                            "duplicate_of,created_at) VALUES (?,?,?,?,?,?,'duplicate',?,?)",
                            (str(inbox / name), name, md5, it["url"], it["page"], it["license"],
                             target, _now()))
                    else:
                        with Image.open(inbox / name) as im2:
                            w, h = im2.size
                        con.execute("UPDATE download_items SET status='ok',path=? WHERE id=?",
                                    (str(inbox / name), it["id"]))
                        con.execute(
                            "INSERT INTO inbox_items(path,name,md5,source,page,license,w,h,bytes,"
                            "status,created_at) VALUES (?,?,?,?,?,?,?,?,?,'pending',?)",
                            (str(inbox / name), name, md5, it["url"], it["page"], it["license"],
                             w, h, len(data), _now()))
                    done += 1
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    con.execute("UPDATE download_items SET status='failed',error=? WHERE id=?",
                                (str(e), it["id"]))
            con.execute("UPDATE download_jobs SET done=?,failed=? WHERE id=?",
                        (done, failed, job_id))
            con.commit()
        con.execute("UPDATE download_jobs SET status='done',finished_at=? WHERE id=?",
                    (_now(), job_id))
        final = con.execute("SELECT status FROM download_jobs WHERE id=?", (job_id,)).fetchone()[0]
        if final == "cancel_requested":
            con.execute("UPDATE download_jobs SET status='cancelled' WHERE id=?", (job_id,))
        con.commit()
    finally:
        con.close()


def status(job_id: int, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    job = con.execute("SELECT * FROM download_jobs WHERE id=?", (int(job_id),)).fetchone()
    if not job:
        con.close()
        raise LookupError(f"no job with id {job_id}")
    items = [dict(r) for r in con.execute(
        "SELECT * FROM download_items WHERE job_id=? ORDER BY id", (int(job_id),))]
    con.close()
    return {"job": dict(job), "items": items}


def jobs(limit: int = 20, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "SELECT * FROM download_jobs ORDER BY id DESC LIMIT ?", (max(1, min(limit, 100)),))]
    con.close()
    return {"jobs": rows}


def cancel(job_id: int, root=None) -> dict:
    con = _rw(root)
    cur = con.execute("UPDATE download_jobs SET status='cancel_requested' "
                      "WHERE id=? AND status='running'", (int(job_id),))
    con.commit()
    con.close()
    if cur.rowcount == 0:
        raise ValueError("job is not running")
    return {"cancelled": True, "job_id": int(job_id)}


def resume(job_id: int, root=None) -> dict:
    con = _rw(root)
    job = con.execute("SELECT status FROM download_jobs WHERE id=?", (int(job_id),)).fetchone()
    if not job:
        con.close()
        raise LookupError(f"no job with id {job_id}")
    con.execute("UPDATE download_items SET status='pending',error=NULL "
                "WHERE job_id=? AND status IN ('failed','pending')", (int(job_id),))
    con.execute("UPDATE download_jobs SET status='running',finished_at=NULL WHERE id=?",
                (int(job_id),))
    con.commit()
    con.close()
    threading.Thread(target=_run, args=(job_id, root), daemon=True).start()
    return {"job_id": int(job_id)}


# ---- inbox / import --------------------------------------------------------

def inbox(params: dict | None = None, root=None) -> dict:
    ensure(root)
    p = params or {}
    where, args = ["1=1"], []
    if p.get("status"):
        where.append("status=?")
        args.append(p["status"])
    con = _rw(root)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "SELECT * FROM inbox_items WHERE " + " AND ".join(where) + " ORDER BY id DESC LIMIT 500",
        args)]
    con.close()
    return {"total": len(rows), "items": rows}


def manual_import(path: str, root=None) -> dict:
    ensure(root)
    p = Path(path)
    if not p.exists() or not p.is_file():
        raise ValueError(f"file not found: {path}")
    if p.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValueError("only JPG, PNG or WEBP images can be imported")
    data = p.read_bytes()
    try:
        from io import BytesIO
        with Image.open(BytesIO(data)) as im:
            w, h = im.size
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"not a readable image: {e}") from None
    md5 = hashlib.md5(data).hexdigest()
    paths = locate(root)
    inbox_dir = paths["data"] / "inbox"
    inbox_dir.mkdir(parents=True, exist_ok=True)
    dest = inbox_dir / p.name if not (inbox_dir / p.name).exists() else inbox_dir / f"{md5[:10]}-{p.name}"
    shutil.copy2(p, dest)
    con = _rw(root)
    dup = con.execute("SELECT id FROM wallpapers WHERE md5=?", (md5,)).fetchone()
    dup2 = con.execute("SELECT id FROM inbox_items WHERE md5=? AND status<>'rejected'",
                       (md5,)).fetchone() if not dup else None
    status = "duplicate" if (dup or dup2) else "pending"
    duplicate_of = f"w:{dup[0]}" if dup else f"inbox:{dup2[0]}" if dup2 else None
    cur = con.execute(
        "INSERT INTO inbox_items(path,name,md5,source,license,w,h,bytes,status,duplicate_of,"
        "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (str(dest), dest.name, md5, "manual", LICENSES["manual"], w, h, len(data),
         status, duplicate_of, _now()))
    con.commit()
    con.close()
    return {"id": cur.lastrowid, "status": status, "duplicate_of": duplicate_of,
            "w": w, "h": h}


def approve(inbox_id: int, root=None) -> dict:
    ensure(root)
    paths = locate(root)
    con = _rw(root)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT * FROM inbox_items WHERE id=?", (int(inbox_id),)).fetchone()
    if not row:
        con.close()
        raise LookupError(f"no inbox item with id {inbox_id}")
    if row["status"] == "duplicate":
        con.close()
        raise ValueError("duplicate items cannot be imported")
    if con.execute("SELECT 1 FROM wallpapers WHERE md5=?", (row["md5"],)).fetchone():
        con.close()
        raise ValueError("this file is already in the library")
    w, h = row["w"], row["h"]
    if not w or not h:
        con.close()
        raise ValueError("missing dimensions — re-download the file")
    aspect = w / h
    if h > w and h / w >= 1.2:
        rel_dir = "Portrait-Mobile/4K" if max(w, h) >= 3840 else "Portrait-Mobile/Full-HD"
    elif aspect >= 2.0:
        rel_dir = "Ultra-Wide"
    elif w >= 3840 or h >= 2160:
        rel_dir = "Desktop-Landscape/4K"
    elif w >= 1920:
        rel_dir = "Desktop-Landscape/Full-HD"
    else:
        rel_dir = "Desktop-Landscape/Other"
    last = con.execute("SELECT id FROM wallpapers WHERE id LIKE 'i%' ORDER BY id DESC LIMIT 1").fetchone()
    wid = f"i{(int(last[0][1:]) + 1) if last else 1:04d}"
    stem = re.sub(r"[^a-z0-9]+", "-", (row["name"] or "import").lower()).strip("-")[:50]
    rel = f"{rel_dir}/{wid}-{stem}.jpg"
    dest = paths["library"] / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(row["path"], dest)
    from . import metadata
    suggested, conf, _ = metadata.classify(row["name"] or "")
    category = suggested or "Uncategorized"
    tier = "8K" if max(w, h) >= 7680 else "4K" if max(w, h) >= 3840 else \
           "Full-HD" if max(w, h) >= 1920 else "Other-Resolutions"
    device = "Portrait-Mobile" if h > w else "Dual-Monitor" if aspect >= 3.2 else \
             "Ultra-Wide" if aspect >= 2.0 else "Desktop-Landscape"
    thumb_rel = f"Previews/Thumbs/{wid}.jpg"
    with Image.open(dest) as im:
        im.convert("RGB").resize((140, 90)).save(paths["library"] / thumb_rel, "JPEG")
    con.execute(
        "INSERT INTO wallpapers (id,md5,file,name,category,category_source,tags,resolution,w,h,"
        "orientation,aspect,aspect_label,format,bytes,title,source,pin,status,device,slug,thumb) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (wid, row["md5"], rel, Path(rel).name, category, "auto", "", tier, w, h,
         "Portrait" if h > w else "Landscape", round(aspect, 3), f"{w}:{h}", "JPG",
         dest.stat().st_size, Path(row["name"] or "").stem, row["source"] or "",
         row["page"] or "", "Imported", device, stem, thumb_rel))
    con.execute("UPDATE inbox_items SET status='approved',wallpaper_id=? WHERE id=?",
                (wid, int(inbox_id)))
    con.commit()
    con.close()
    return {"id": int(inbox_id), "wallpaper_id": wid, "file": rel}


def reject(inbox_id: int, root=None) -> dict:
    ensure(root)
    con = _rw(root)
    row = con.execute("SELECT path FROM inbox_items WHERE id=?", (int(inbox_id),)).fetchone()
    if not row:
        con.close()
        raise LookupError(f"no inbox item with id {inbox_id}")
    try:
        Path(row[0]).unlink(missing_ok=True)
    except OSError:
        pass
    con.execute("UPDATE inbox_items SET status='rejected' WHERE id=?", (int(inbox_id),))
    con.commit()
    con.close()
    return {"id": int(inbox_id), "rejected": True}
