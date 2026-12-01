"""Cloud library: the online catalog, first-launch download and incremental sync.

The maintainer publishes the catalog with tools/cloud.py. This module fetches and
validates it, downloads missing files into the library with checksum verification
and registers them. Only res.cloudinary.com is contacted and only the library
folder is written. An existing local file is never overwritten.

Job state lives in data/sync.db, separate from data/app.db, so a rebuild of the
library database never loses an interrupted download.
"""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import date, datetime
from pathlib import Path, PurePosixPath

from PIL import Image

from . import automation, metadata, migrate
from .paths import locate

CLOUD_NAME = "dk1lvbvab"  # public: it is part of every delivery URL
BASE = f"https://res.cloudinary.com/{CLOUD_NAME}"
# The pointer is 400 bytes of JSON naming the current catalog; it lives in a fixed
# GitHub release asset because Cloudinary raw URLs embed a version segment that
# changes whenever the asset is replaced.
POINTER_URL = ("https://github.com/Balogram-dev/WallpaperCollectionManager/"
               "releases/download/library/catalog-latest.json")
SCHEMA_VERSION = 1
WORKERS = 6
UA = "WallpaperCollectionManager/1.0"

DEVICE_FOLDERS = ("Desktop-Landscape", "Portrait-Mobile", "Ultra-Wide",
                  "Other-Orientations", "Landscape-Converted")
EXTENSIONS = ("jpg", "jpeg", "png", "webp")
# every field migrate_library() reads from a catalog record
CATALOG_FIELDS = ("id", "file", "name", "category", "tags", "resolution", "w", "h",
                  "orientation", "aspect", "aspect_label", "format", "bytes", "title",
                  "source", "pin", "status", "device", "slug")
ITEM_FIELDS = ("id", "kind", "parent_id", "url", "thumb_url", "bytes", "thumb_bytes",
               "sha256", "thumb_sha256", "license", "catalog")

HEX32 = re.compile(r"^[0-9a-f]{32}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
LOCAL_ID = re.compile(r"^[a-z][0-9]{4,}$")
PLAIN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._()-]*$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS sync_jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'running',
  catalog_version INTEGER,
  total INTEGER NOT NULL DEFAULT 0,
  done INTEGER NOT NULL DEFAULT 0,
  failed INTEGER NOT NULL DEFAULT 0,
  registered INTEGER NOT NULL DEFAULT 0,
  bytes_total INTEGER NOT NULL DEFAULT 0,
  bytes_done INTEGER NOT NULL DEFAULT 0,
  error TEXT,
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT
);
CREATE TABLE IF NOT EXISTS sync_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL,
  remote_id TEXT NOT NULL,
  parent_id TEXT,
  kind TEXT NOT NULL,
  local_id TEXT,
  path TEXT NOT NULL,
  url TEXT NOT NULL,
  bytes INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  parts TEXT,
  status TEXT NOT NULL DEFAULT 'pending',
  bytes_done INTEGER NOT NULL DEFAULT 0,
  error TEXT,
  catalog TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS sync_catalog (
  job_id INTEGER NOT NULL,
  remote_id TEXT NOT NULL,
  parent_id TEXT,
  local_id TEXT NOT NULL,
  catalog TEXT NOT NULL,
  PRIMARY KEY (job_id, remote_id)
);
CREATE INDEX IF NOT EXISTS idx_sync_items_job ON sync_items(job_id, kind, status);
"""

_ACTIVE: dict[int, dict] = {}
_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def safe_rel_path(rel) -> bool:
    """True for a plain relative path built only from the library's known folders."""
    if not isinstance(rel, str):
        return False
    p = PurePosixPath(rel)
    if "\\" in rel or ":" in rel or p.is_absolute() or not 2 <= len(p.parts) <= 3:
        return False
    if p.parts[0] not in DEVICE_FOLDERS or p.suffix.lower()[1:] not in EXTENSIONS:
        return False
    return all(PLAIN.match(c) and not c.endswith((".", " ")) for c in p.parts)


def validate_manifest(obj) -> dict:
    """Raise ValueError unless `obj` is a complete, internally consistent catalog."""
    if not isinstance(obj, dict) or obj.get("schema") != SCHEMA_VERSION:
        raise ValueError(f"unsupported catalog schema (expected {SCHEMA_VERSION})")
    items = obj.get("items")
    version = obj.get("catalog_version")
    if not isinstance(items, list) or not items or not isinstance(version, int) or version < 1:
        raise ValueError("catalog is missing its version or items")
    if obj.get("count") != len(items):
        raise ValueError("catalog count does not match its items")
    total, seen = 0, set()
    for it in items:
        if not isinstance(it, dict):
            raise ValueError("catalog item is not an object")
        missing = [k for k in ITEM_FIELDS if k not in it]
        if missing:
            raise ValueError(f"catalog item is missing fields: {', '.join(missing)}")
        i = it["id"]
        if not isinstance(i, str) or not HEX32.match(i) or i in seen:
            raise ValueError(f"bad or repeated catalog id: {i}")
        seen.add(i)
        cat = it["catalog"]
        if not isinstance(cat, dict) or not all(k in cat for k in CATALOG_FIELDS):
            raise ValueError(f"catalog record for {i} is incomplete")
        if it["kind"] not in ("original", "converted") or not safe_rel_path(cat["file"]):
            raise ValueError(f"unsafe path or kind for {i}")
        for key in ("url", "thumb_url"):
            if not str(it.get(key)).startswith(f"{BASE}/raw/upload/") and \
                    not str(it.get(key)).startswith(f"{BASE}/image/upload/"):
                raise ValueError(f"{key} for {i} is not on the expected host")
        for key in ("sha256", "thumb_sha256"):
            if not isinstance(it[key], str) or not HEX64.match(it[key]):
                raise ValueError(f"bad {key} for {i}")
        for key in ("bytes", "thumb_bytes"):
            if not isinstance(it[key], int) or it[key] <= 0:
                raise ValueError(f"bad {key} for {i}")
        parts = it.get("parts")
        if parts is not None:
            # files above the hosting plan's per-file limit are stored as ordered parts
            if not isinstance(parts, list) or not 2 <= len(parts) <= 64:
                raise ValueError(f"bad parts for {i}")
            got = 0
            for p in parts:
                if not isinstance(p, dict) or not all(k in p for k in ("url", "bytes", "sha256")):
                    raise ValueError(f"bad part for {i}")
                if not str(p["url"]).startswith(BASE + "/"):
                    raise ValueError(f"part url for {i} is not on the expected host")
                if not isinstance(p["bytes"], int) or p["bytes"] <= 0 \
                        or not HEX64.match(str(p["sha256"])):
                    raise ValueError(f"bad part size or checksum for {i}")
                got += p["bytes"]
            if got != it["bytes"] or parts[0]["url"] != it["url"]:
                raise ValueError(f"parts of {i} do not add up to the whole file")
        lic = it["license"]
        if not isinstance(lic, dict) or lic.get("class") not in (
                "approved", "approved-attribution", "link-only", "unknown", "blocked"):
            raise ValueError(f"bad license for {i}")
        if cat["bytes"] != it["bytes"]:
            raise ValueError(f"catalog record for {i} contradicts the item")
        if not isinstance(cat["id"], str) or not LOCAL_ID.match(cat["id"]):
            raise ValueError(f"bad local id for {i}")
        if (cat["status"] == "Converted") != (it["kind"] == "converted"):
            raise ValueError(f"status and kind disagree for {i}")
        total += it["bytes"]
    if total != obj.get("bytes"):
        raise ValueError("catalog total bytes do not match its items")
    return obj


# ---- HTTP ------------------------------------------------------------------

def _cache_bust(url: str) -> str:
    return url + ("&" if "?" in url else "?") + f"_={int(time.time() * 1000)}"


def _get_bytes(url: str, timeout: int = 30, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _get_json(url: str, timeout: int = 30) -> dict:
    try:
        return json.loads(_get_bytes(url, timeout).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError) as e:
        raise RuntimeError(f"could not reach the online catalog — check the internet "
                           f"connection ({e})") from e


def remote_catalog() -> dict:
    """Fetch and validate the newest catalog."""
    ptr = _get_json(_cache_bust(POINTER_URL), timeout=20)
    url = str(ptr.get("catalog_url") or "")
    digest = str(ptr.get("sha256") or "")
    if not url.startswith(f"{BASE}/raw/upload/v") or not HEX64.match(digest):
        raise ValueError("catalog pointer is invalid")
    raw = _get_bytes(url, timeout=60)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("catalog checksum mismatch — the download was corrupted")
    try:
        return validate_manifest(json.loads(raw.decode("utf-8")))
    except json.JSONDecodeError as e:
        raise ValueError(f"catalog is not valid JSON: {e}") from e


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---- local state -----------------------------------------------------------

def ensure(root=None):
    p = locate(root)["data"] / "sync.db"
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    try:
        con.executescript(SCHEMA)
        con.commit()
    finally:
        con.close()


def _con(root=None) -> sqlite3.Connection:
    ensure(root)
    con = sqlite3.connect(locate(root)["data"] / "sync.db", timeout=30)
    con.row_factory = sqlite3.Row
    return con


def recover(root=None) -> dict:
    """Mark jobs a dead worker left behind so they can be resumed."""
    con = _con(root)
    try:
        n = con.execute("UPDATE sync_jobs SET status='interrupted' "
                        "WHERE status='running'").rowcount
        con.execute("UPDATE sync_items SET status='pending' WHERE status='downloading'")
        con.commit()
    finally:
        con.close()
    return {"recovered": n}


def _local_state(root=None) -> tuple[int | None, dict[str, str]]:
    """(catalog version, md5 -> local id) of the library database, empty when absent."""
    p = locate(root)["db"]
    if not p.exists():
        return None, {}
    con = sqlite3.connect(p, timeout=30)
    try:
        has = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                          ("meta",)).fetchone()
        row = con.execute("SELECT value FROM meta WHERE key='catalog_version'").fetchone() if has else None
        has = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                          ("wallpapers",)).fetchone()
        ids = {r[1]: r[0] for r in con.execute("SELECT id, md5 FROM wallpapers")} if has else {}
        return (int(row[0]) if row else None), ids
    except sqlite3.DatabaseError:
        return None, {}
    finally:
        con.close()


def _set_version(version: int | None, root=None):
    p = locate(root)["db"]
    if not version or not p.exists():
        return
    con = sqlite3.connect(p, timeout=30)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES ('catalog_version',?)",
                    (str(version),))
        con.commit()
    finally:
        con.close()


def _free_id(prefix: str, used: set[str]) -> str:
    n = 1
    while f"{prefix}{n:04d}" in used:
        n += 1
    wid = f"{prefix}{n:04d}"
    used.add(wid)
    return wid


# ---- planning --------------------------------------------------------------

def plan(manifest: dict, root=None) -> dict:
    """Everything that has to be downloaded to bring this library up to the catalog.
    Pure read: no files and no database rows are touched. `items` covers the whole
    catalog with resolved local ids; `tasks` is the subset of files still missing."""
    paths = locate(root)
    _, existing = _local_state(root)
    used = set(existing.values())
    items, tasks, mismatches = [], [], 0
    for it in manifest["items"]:
        cat = it["catalog"]
        local_id = existing.get(it["id"])
        if local_id is None:
            local_id = cat["id"] if cat["id"] not in used else _free_id(cat["id"][0], used)
        used.add(local_id)
        items.append({"remote_id": it["id"], "parent_id": it["parent_id"],
                      "local_id": local_id, "catalog": cat})
        dest = paths["library"].joinpath(*PurePosixPath(cat["file"]).parts)
        if not dest.exists():
            tasks.append({"remote_id": it["id"], "parent_id": it["parent_id"],
                          "kind": "original", "local_id": local_id, "path": cat["file"],
                          "url": it["url"], "bytes": it["bytes"], "sha256": it["sha256"],
                          "parts": it.get("parts"), "catalog": cat})
        elif dest.stat().st_size != it["bytes"]:
            mismatches += 1
        thumb = f"Previews/Thumbs/{local_id}.jpg"
        if not (paths["library"] / thumb).exists():
            tasks.append({"remote_id": it["id"], "parent_id": it["parent_id"],
                          "kind": "thumb", "local_id": local_id, "path": thumb,
                          "url": it["thumb_url"], "bytes": it["thumb_bytes"],
                          "sha256": it["thumb_sha256"], "parts": None, "catalog": cat})
    return {"items": items, "tasks": tasks,
            "wallpapers": len({t["remote_id"] for t in tasks if t["kind"] == "original"}),
            "files": len(tasks),
            "bytes": sum(t["bytes"] for t in tasks),
            "size_mismatches": mismatches}


def catalog_info(root=None) -> dict:
    """Summary for the setup screen: what the download would fetch and whether it fits."""
    manifest = remote_catalog()
    p = plan(manifest, root)
    free = shutil.disk_usage(locate(root)["root"]).free
    local, _ = _local_state(root)
    return {"version": manifest["catalog_version"],
            "generated": manifest.get("generated", ""),
            "count": manifest["count"], "bytes": manifest["bytes"],
            "local_version": local,
            "to_download": p["files"], "wallpapers_missing": p["wallpapers"],
            "bytes_to_download": p["bytes"],
            "free_bytes": free, "required_bytes": 2 * p["bytes"],
            "enough_space": free >= 2 * p["bytes"],
            "size_mismatches": p["size_mismatches"]}


def check(root=None) -> dict:
    """Cheap version check: the pointer file only, no full catalog download."""
    ptr = _get_json(_cache_bust(POINTER_URL), timeout=20)
    remote = int(ptr.get("catalog_version") or 0)
    local, _ = _local_state(root)
    return {"local_version": local, "remote_version": remote,
            "update_available": remote > (local or 0),
            "count": int(ptr.get("count") or 0), "bytes": int(ptr.get("bytes") or 0)}


# ---- downloading -----------------------------------------------------------

def _progress(con, job_id: int, ctl: dict):
    base = con.execute("SELECT COALESCE(SUM(bytes_done),0) FROM sync_items WHERE job_id=?",
                       (job_id,)).fetchone()[0]
    total = base + sum(ctl["progress"].values())
    con.execute("UPDATE sync_jobs SET bytes_done=? WHERE id=?", (total, job_id))
    con.commit()


def _settle(con, job_id: int, item_id: int, err: Exception | None):
    if err is None:
        con.execute("UPDATE sync_items SET status='done', bytes_done=bytes, error=NULL "
                    "WHERE id=?", (item_id,))
        con.execute("UPDATE sync_jobs SET done=done+1 WHERE id=?", (job_id,))
    else:
        con.execute("UPDATE sync_items SET status='failed', bytes_done=0, error=? "
                    "WHERE id=?", (str(err)[:300], item_id))
        con.execute("UPDATE sync_jobs SET failed=failed+1 WHERE id=?", (job_id,))


def _fetch(url: str, dest: Path, size: int, sha256: str, progress=None,
           image: bool = True) -> None:
    """Download one file into `<dest>.part`, verify it, then move it into place.
    `image=False` is used for parts of a larger file, which are not valid images
    on their own (the assembled file is checked instead)."""
    part = dest.with_name(dest.name + ".part")
    part.parent.mkdir(parents=True, exist_ok=True)
    offset = part.stat().st_size if part.exists() else 0
    if offset >= size:
        offset = 0
        part.unlink()
    for _ in (1, 2):  # a stale partial can force exactly one restart
        headers = {"User-Agent": UA, "Accept": "*/*"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                       timeout=60)
        except urllib.error.HTTPError as e:
            if e.code == 416 and offset:
                offset = 0
                part.unlink()
                continue
            raise
        with r:
            if offset and getattr(r, "status", None) != 206:
                offset = 0  # server ignored the range: start over
            written = offset
            with open(part, "ab" if offset else "wb") as f:
                for chunk in iter(lambda: r.read(1 << 16), b""):
                    f.write(chunk)
                    written += len(chunk)
                    if progress:
                        progress(written)
        break
    got = part.stat().st_size
    if got != size:
        part.unlink(missing_ok=True)
        raise ValueError(f"size mismatch: expected {size}, got {got} bytes")
    if _sha256_file(part) != sha256:
        part.unlink()
        raise ValueError("checksum mismatch — the downloaded file is corrupted")
    if image:
        try:
            with Image.open(part) as im:
                im.verify()
        except Exception as e:  # noqa: BLE001
            part.unlink(missing_ok=True)
            raise ValueError(f"downloaded file is not a readable image: {e}")
    os.replace(part, dest)


def _fetch_item(item_id: int, root, ctl: dict) -> None:
    con = _con(root)
    it = con.execute("SELECT * FROM sync_items WHERE id=?", (item_id,)).fetchone()
    con.close()
    if not it:
        raise LookupError(f"sync item {item_id} vanished")
    dest = locate(root)["library"].joinpath(*PurePosixPath(it["path"]).parts)
    parts = json.loads(it["parts"]) if it["parts"] else None
    last: Exception | None = None
    for attempt in (1, 2):
        try:
            if parts:
                _fetch_parts(parts, dest, it["bytes"], it["sha256"], item_id, ctl)
            else:
                _fetch(it["url"], dest, it["bytes"], it["sha256"],
                       progress=lambda n, i=item_id: ctl["progress"].__setitem__(i, n))
            return
        except Exception as e:  # noqa: BLE001 — retried once, then recorded
            last = e
            time.sleep(0.5 * attempt)
    raise last


def _fetch_parts(parts: list, dest: Path, size: int, sha256: str, item_id: int, ctl: dict):
    """Download the parts of an oversized file, assemble it and verify the whole file."""
    scratch, done_bytes = [], 0
    for n, part in enumerate(parts):
        p = dest.with_name(f"{dest.name}.p{n}")
        scratch.append(p)
        base = done_bytes
        _fetch(part["url"], p, part["bytes"], part["sha256"], image=False,
               progress=lambda w, b=base, i=item_id: ctl["progress"].__setitem__(i, b + w))
        done_bytes += part["bytes"]
    assembled = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    with open(assembled, "wb") as out:
        for p in scratch:
            with open(p, "rb") as src:
                for chunk in iter(lambda: src.read(1 << 20), b""):
                    digest.update(chunk)
                    out.write(chunk)
    if assembled.stat().st_size != size or digest.hexdigest() != sha256:
        _unlink_all(assembled, scratch)
        raise ValueError("the reassembled file does not match its checksum")
    try:
        with Image.open(assembled) as im:
            im.verify()
    except Exception as e:  # noqa: BLE001
        _unlink_all(assembled, scratch)
        raise ValueError(f"downloaded file is not a readable image: {e}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    os.replace(assembled, dest)
    _unlink_all(None, scratch)


def _unlink_all(*paths):
    for p in paths:
        if p is None:
            continue
        if isinstance(p, (list, tuple)):
            for q in p:
                q.unlink(missing_ok=True)
        else:
            p.unlink(missing_ok=True)


def _run(job_id: int, root, ctl: dict) -> None:
    root = locate(root)["root"]
    con = _con(root)
    con.execute("UPDATE sync_jobs SET status='running', started_at=COALESCE(started_at,?), "
                "finished_at=NULL WHERE id=?", (_now(), job_id))
    con.commit()
    pending = deque(r[0] for r in con.execute(
        "SELECT id FROM sync_items WHERE job_id=? AND status='pending' ORDER BY id", (job_id,)))
    stopped = None
    error = None
    try:
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            running = {}
            while pending or running:
                if stopped is None and (ctl["pause"] or ctl["cancel"]):
                    stopped = "paused" if ctl["pause"] else "cancelled"
                while stopped is None and pending and len(running) < WORKERS:
                    iid = pending.popleft()
                    con.execute("UPDATE sync_items SET status='downloading', bytes_done=0, "
                                "error=NULL WHERE id=?", (iid,))
                    running[ex.submit(_fetch_item, iid, root, ctl)] = iid
                con.commit()
                if not running:
                    break
                finished, _ = wait(running, return_when=FIRST_COMPLETED)
                for fut in finished:
                    iid = running.pop(fut)
                    _settle(con, job_id, iid, fut.exception())
                    ctl["progress"].pop(iid, None)
                _progress(con, job_id, ctl)
        final = stopped or "done"
        try:
            _register(job_id, root)
        except Exception as e:  # noqa: BLE001
            final, error = "failed", f"registration failed: {e}"
        left = con.execute("SELECT COUNT(*) FROM sync_items WHERE job_id=? AND "
                           "status IN ('pending','downloading')", (job_id,)).fetchone()[0]
        failed = con.execute("SELECT COUNT(*) FROM sync_items WHERE job_id=? AND "
                             "status='failed'", (job_id,)).fetchone()[0]
        if final == "done" and (left or failed):
            final = "done-with-errors"
        con.execute("UPDATE sync_jobs SET status=?, error=?, finished_at=? WHERE id=?",
                    (final, error, _now(), job_id))
        con.commit()
    finally:
        con.close()
        with _LOCK:
            _ACTIVE.pop(job_id, None)


def start(root=None) -> dict:
    """Download everything missing and register it. Creates a new job."""
    root = locate(root)["root"]
    with _LOCK:
        if _ACTIVE:
            raise ValueError("a library download is already running")
    manifest = remote_catalog()
    p = plan(manifest, root)
    free = shutil.disk_usage(locate(root)["root"]).free
    if 2 * p["bytes"] > free:
        raise RuntimeError(f"not enough free disk space: the download needs about "
                           f"{2 * p['bytes'] / 1e9:.1f} GB, this drive has {free / 1e9:.1f} GB free")
    local, _ = _local_state(root)
    con = _con(root)
    cur = con.execute(
        "INSERT INTO sync_jobs(kind,status,catalog_version,total,bytes_total,created_at,started_at) "
        "VALUES (?,?,?,?,?,?,?)",
        ("sync" if local else "download", "running", manifest["catalog_version"],
         len(p["tasks"]), p["bytes"], _now(), _now()))
    job_id = cur.lastrowid
    con.executemany(
        "INSERT INTO sync_catalog(job_id,remote_id,parent_id,local_id,catalog) "
        "VALUES (?,?,?,?,?)",
        [(job_id, i["remote_id"], i["parent_id"], i["local_id"],
          json.dumps(i["catalog"], ensure_ascii=False)) for i in p["items"]])
    con.executemany(
        "INSERT INTO sync_items(job_id,remote_id,parent_id,kind,local_id,path,url,bytes,"
        "sha256,parts,catalog) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [(job_id, t["remote_id"], t["parent_id"], t["kind"], t["local_id"], t["path"],
          t["url"], t["bytes"], t["sha256"],
          json.dumps(t["parts"]) if t.get("parts") else None,
          json.dumps(t["catalog"], ensure_ascii=False)) for t in p["tasks"]])
    # keep the last few jobs for the UI; older detail rows would only grow the file
    con.execute("DELETE FROM sync_items WHERE job_id NOT IN "
                "(SELECT id FROM sync_jobs ORDER BY id DESC LIMIT 5)")
    con.execute("DELETE FROM sync_catalog WHERE job_id NOT IN "
                "(SELECT id FROM sync_jobs ORDER BY id DESC LIMIT 5)")
    con.commit()
    con.close()
    if not p["tasks"]:
        _finish_quiet(job_id, root)
        _set_version(manifest["catalog_version"], root)
        return {"job_id": job_id, "total": 0, "bytes": 0,
                "catalog_version": manifest["catalog_version"]}
    ctl = {"pause": False, "cancel": False, "progress": {}}
    with _LOCK:
        _ACTIVE[job_id] = ctl
    threading.Thread(target=_run, args=(job_id, root, ctl), daemon=True,
                     name=f"cloud-job-{job_id}").start()
    return {"job_id": job_id, "total": len(p["tasks"]), "bytes": p["bytes"],
            "catalog_version": manifest["catalog_version"]}


def _finish_quiet(job_id: int, root=None):
    con = _con(root)
    con.execute("UPDATE sync_jobs SET status='done', done=total, finished_at=? WHERE id=?",
                (_now(), job_id))
    con.commit()
    con.close()


def _latest_job(root=None):
    con = _con(root)
    try:
        return con.execute("SELECT * FROM sync_jobs ORDER BY id DESC LIMIT 1").fetchone()
    finally:
        con.close()


def pause(job_id: int | None = None, root=None) -> dict:
    row = _latest_job(root) if job_id is None else None
    jid = int(job_id) if job_id is not None else (row["id"] if row else 0)
    ctl = _ACTIVE.get(jid)
    if not ctl:
        raise ValueError("the download is not running")
    ctl["pause"] = True
    return {"job_id": jid, "pause_requested": True}


def cancel(job_id: int | None = None, root=None) -> dict:
    row = _latest_job(root) if job_id is None else None
    jid = int(job_id) if job_id is not None else (row["id"] if row else 0)
    ctl = _ACTIVE.get(jid)
    if not ctl:
        raise ValueError("the download is not running")
    ctl["cancel"] = True
    return {"job_id": jid, "cancel_requested": True}


def resume(job_id: int | None = None, root=None) -> dict:
    root = locate(root)["root"]
    con = _con(root)
    try:
        row = (con.execute("SELECT * FROM sync_jobs WHERE id=?", (int(job_id),)).fetchone()
               if job_id is not None
               else con.execute("SELECT * FROM sync_jobs ORDER BY id DESC LIMIT 1").fetchone())
        if not row:
            raise LookupError("no download job to resume")
        jid = row["id"]
        with _LOCK:
            if _ACTIVE.get(jid):
                raise ValueError("the download is already running")
        con.execute("UPDATE sync_items SET status='pending', error=NULL "
                    "WHERE job_id=? AND status IN ('failed','downloading')", (jid,))
        done = con.execute("SELECT COUNT(*) FROM sync_items WHERE job_id=? AND status='done'",
                           (jid,)).fetchone()[0]
        con.execute("UPDATE sync_jobs SET status='running', done=?, failed=0, "
                    "finished_at=NULL, error=NULL WHERE id=?", (done, jid))
        con.commit()
        pending = con.execute("SELECT COUNT(*) FROM sync_items WHERE job_id=? AND "
                              "status='pending'", (jid,)).fetchone()[0]
    finally:
        con.close()
    if not pending:
        _register(jid, root)
        _finish_quiet(jid, root)
        return {"job_id": jid, "pending": 0}
    ctl = {"pause": False, "cancel": False, "progress": {}}
    with _LOCK:
        _ACTIVE[jid] = ctl
    threading.Thread(target=_run, args=(jid, root, ctl), daemon=True,
                     name=f"cloud-job-{jid}").start()
    return {"job_id": jid, "pending": pending}


def status(job_id: int | None = None, root=None) -> dict:
    con = _con(root)
    try:
        if job_id is None:
            job = con.execute("SELECT * FROM sync_jobs ORDER BY id DESC LIMIT 1").fetchone()
        else:
            job = con.execute("SELECT * FROM sync_jobs WHERE id=?", (int(job_id),)).fetchone()
        if not job:
            return {"job": None, "counts": {}, "active": [], "failed_items": [],
                    "errors_total": 0, "registered": 0}
        ctl = _ACTIVE.get(job["id"]) or {}
        counts = {r["status"]: r["n"] for r in con.execute(
            "SELECT status, COUNT(*) n FROM sync_items WHERE job_id=? GROUP BY status",
            (job["id"],))}
        active = [{"path": r["path"], "bytes": r["bytes"],
                   "bytes_done": ctl.get("progress", {}).get(r["id"], 0)}
                  for r in con.execute("SELECT id, path, bytes FROM sync_items WHERE job_id=? "
                                       "AND status='downloading' ORDER BY id", (job["id"],))]
        failed = [dict(r) for r in con.execute(
            "SELECT path, error FROM sync_items WHERE job_id=? AND status='failed' "
            "ORDER BY id LIMIT 20", (job["id"],))]
        errors_total = con.execute("SELECT COUNT(*) FROM sync_items WHERE job_id=? AND "
                                   "status='failed'", (job["id"],)).fetchone()[0]
        return {"job": dict(job), "counts": counts, "active": active,
                "failed_items": failed, "errors_total": errors_total,
                "registered": job["registered"]}
    finally:
        con.close()


# ---- registration ----------------------------------------------------------

def _ensure_modules(root=None):
    from . import (devices, downloads, duplicates, editor, quality, userdata)
    for m in (userdata, quality, duplicates, metadata, devices, editor, downloads,
              automation):
        try:
            m.ensure(root)
        except Exception:  # noqa: BLE001 — one module failing must not block the rest
            pass


def _register(job_id: int, root=None) -> dict:
    """Import every catalog item whose files are on disk — not only the ones this
    job downloaded, so an interrupted download that is resumed later still results
    in a complete library."""
    root = locate(root)["root"]
    con = _con(root)
    try:
        rows = con.execute("SELECT * FROM sync_catalog WHERE job_id=? ORDER BY rowid",
                           (job_id,)).fetchall()
        version = con.execute("SELECT catalog_version FROM sync_jobs WHERE id=?",
                              (job_id,)).fetchone()[0]
    finally:
        con.close()
    paths = locate(root)
    present = []
    for r in rows:
        cat = dict(json.loads(r["catalog"]), id=r["local_id"])
        if paths["library"].joinpath(*PurePosixPath(cat["file"]).parts).exists():
            present.append((r, cat))
    if not present:
        return {"registered": 0}
    _, have = _local_state(root)
    if not have:
        _write_catalog(present, root)
        report = migrate.migrate_library(root)
        if not report.get("ok"):
            raise RuntimeError(f"library registration failed: {report.get('problems')}")
        _ensure_modules(root)
        registered = report.get("registered", 0)
    else:
        registered = _append(present, root)
    _set_version(version, root)
    con = _con(root)
    con.execute("UPDATE sync_jobs SET registered=? WHERE id=?", (registered, job_id))
    con.commit()
    con.close()
    return {"registered": registered}


def _write_catalog(records, root=None):
    paths = locate(root)
    paths["catalog"].parent.mkdir(parents=True, exist_ok=True)
    paths["catalog"].write_text(json.dumps({
        "generated": date.today().isoformat(),
        "count": len(records),
        "wallpapers": [cat for _, cat in records],
        "duplicate_groups": [],
    }, ensure_ascii=False, indent=1), encoding="utf-8")


def _append(records, root=None) -> int:
    """Add new wallpapers to an existing library without touching anything already there."""
    paths = locate(root)
    con = sqlite3.connect(paths["db"], timeout=30)
    added = []
    try:
        for item, cat in records:
            path = paths["library"].joinpath(*PurePosixPath(cat["file"]).parts)
            digest = migrate.md5_file(path)
            if con.execute("SELECT 1 FROM wallpapers WHERE md5=? OR id=?",
                           (digest, cat["id"])).fetchone():
                continue
            row = migrate.row_from_catalog(cat, digest)
            cols = list(row)
            con.execute(f"INSERT INTO wallpapers ({','.join(cols)}) "
                        f"VALUES ({','.join('?' * len(cols))})", [row[c] for c in cols])
            added.append((item, cat, digest))
        for item, cat, digest in added:
            if cat["status"] != "Converted" or not item["parent_id"]:
                continue
            parent = con.execute("SELECT id FROM wallpapers WHERE md5=?",
                                 (item["parent_id"],)).fetchone()
            if parent:
                con.execute("INSERT OR IGNORE INTO relationships VALUES "
                            "(?,?,'landscape-converted')", (parent[0], digest))
        con.commit()
    finally:
        con.close()
    if added:
        metadata.ensure(root)
        automation.run_sync("catalog", root)  # rebuild catalog.json/csv from the DB
    return len(added)
