"""Administer the public wallpaper library on Cloudinary (maintainer machine only).

  python tools/cloud.py status                 what is published, what is missing, credits
  python tools/cloud.py upload [--limit N]     upload missing originals (raw) + thumbnails (image)
  python tools/cloud.py verify                 download every published file, compare SHA-256
  python tools/cloud.py publish                build catalog-v<N>.json + catalog-latest.json
  python tools/cloud.py remove MD5 [MD5 ...]   unpublish wallpapers (then publish again)
  python tools/cloud.py delete-ids [--raw|--image] ID [ID ...]   delete assets by public id

Credentials come from .env (CLOUDINARY_CLOUD_NAME / API_KEY / API_SECRET) which is
gitignored and never ships with the app. The app only knows the public cloud name.
"""
import argparse
import base64
import hashlib
import json
import mimetypes
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

REPO = "Balogram-dev/WallpaperCollectionManager"
POINTER_RELEASE = "library"   # fixed release tag: a stable URL for the pointer file
ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "Wallpapers"
CATALOG = LIB / "Wallpaper-Catalog" / "catalog.json"
CLOUD_DIR = ROOT / "data" / "cloud"
FIELD_FOLDERS = ("Desktop-Landscape", "Portrait-Mobile", "Ultra-Wide",
                 "Other-Orientations", "Landscape-Converted")
RAW = "raw"
IMAGE = "image"


def load_env() -> dict:
    env = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


ENV = load_env()
CLOUD = ENV.get("CLOUDINARY_CLOUD_NAME", "")
KEY = ENV.get("CLOUDINARY_API_KEY", "")
SECRET = ENV.get("CLOUDINARY_API_SECRET", "")
API = f"https://api.cloudinary.com/v1_1/{CLOUD}"
DELIVERY = f"https://res.cloudinary.com/{CLOUD}"


def fail(msg: str):
    raise SystemExit(f"error: {msg}")


def api(method: str, path: str, params: dict | None = None, body: bytes | None = None,
        headers: dict | None = None, timeout: int = 180) -> dict:
    url = f"{API}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    auth = base64.b64encode(f"{KEY}:{SECRET}".encode()).decode()
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={"Authorization": f"Basic {auth}",
                                          "User-Agent": "WCM-admin/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def list_assets(resource_type: str, prefix: str = "wallpapers/") -> dict[str, dict]:
    out, cursor = {}, None
    while True:
        params = {"max_results": 500, "prefix": prefix, "type": "upload"}
        if cursor:
            params["next_cursor"] = cursor
        res = api("GET", f"resources/{resource_type}", params)
        for r in res.get("resources", []):
            out[r["public_id"]] = r
        cursor = res.get("next_cursor")
        if not cursor:
            return out


def upload(data: bytes, filename: str, resource_type: str, public_id: str,
           overwrite: bool = False, invalidate: bool = False) -> dict:
    ts = str(int(time.time()))
    params = {"public_id": public_id, "timestamp": ts,
              "overwrite": "true" if overwrite else "false"}
    if invalidate:
        params["invalidate"] = "true"
    sig = hashlib.sha1(("&".join(f"{k}={params[k]}" for k in sorted(params)) + SECRET)
                       .encode()).hexdigest()
    fields = {**params, "api_key": KEY, "signature": sig}
    boundary = f"----wcm{ts}{time.time_ns()}"
    chunks = []
    for k, v in fields.items():
        chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n"
                      .encode())
    ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
                  f"filename=\"{filename}\"\r\nContent-Type: {ctype}\r\n\r\n".encode())
    chunks.append(data + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return api("POST", f"{resource_type}/upload", body=b"".join(chunks),
               headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})


def delete(resource_type: str, public_ids: list[str]) -> dict:
    body = urllib.parse.urlencode([("public_ids[]", pid) for pid in public_ids]).encode()
    return api("DELETE", f"resources/{resource_type}/upload",
               params={"invalidate": "true"}, body=body,
               headers={"Content-Type": "application/x-www-form-urlencoded"})


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md5_file(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_catalog() -> dict:
    if not CATALOG.exists():
        fail(f"{CATALOG} is missing")
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def items_with_digest() -> list[dict]:
    """Catalog items plus the content MD5 the public id is derived from."""
    cat = load_catalog()
    out = []
    for it in cat["wallpapers"]:
        p = LIB / it["file"]
        if not p.exists():
            fail(f"missing local file: {it['file']}")
        it = dict(it)
        it["_path"] = p
        it["_md5"] = md5_file(p)
        out.append(it)
    return out


def public_id(it: dict) -> str:
    suffix = it["_path"].suffix.lower()
    return f"wallpapers/originals/{it['_md5']}{suffix}"


def thumb_id(it: dict) -> str:
    return f"wallpapers/thumbs/{it['_md5']}"


def thumb_path(it: dict) -> Path:
    return LIB / "Previews" / "Thumbs" / f"{it['id']}.jpg"


PARTS_CHUNK = 9_000_000   # below the plan's 10 MiB per-asset limit


def raw_targets(it: dict) -> list[dict]:
    """Where the original lives on the host: one asset, or ordered parts if oversized."""
    size = it["_path"].stat().st_size
    count = max(1, -(-size // PARTS_CHUNK))
    if count == 1:
        return [{"public_id": public_id(it), "offset": 0, "size": size, "part": None}]
    # Cloudinary appends the upload's format to a raw public id, so the id carries
    # the real extension; the delivered URL then ends with ".p<n>.<ext>"
    ext = it["_path"].suffix.lower()
    return [{"public_id": f"wallpapers/parts/{it['_md5']}.p{i}{ext}", "offset": i * PARTS_CHUNK,
             "size": min(PARTS_CHUNK, size - i * PARTS_CHUNK), "part": i}
            for i in range(count)]


def uploaded(it: dict, raws: dict) -> bool:
    return all(t["public_id"] in raws for t in raw_targets(it))


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1000 or unit == "TB":
            return f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def usage() -> dict:
    return api("GET", "usage")


# ---- commands --------------------------------------------------------------

def cmd_status(args):
    u = usage()
    storage = u.get("storage", {}).get("usage", 0)
    credits = u.get("credits", {})
    items = items_with_digest()
    raws = list_assets(RAW)
    imgs = list_assets(IMAGE)
    missing_raw = [it for it in items if not uploaded(it, raws)]
    missing_thumb = [it for it in items if thumb_id(it) not in imgs]
    local_bytes = sum(it["_path"].stat().st_size for it in items)
    pending_bytes = sum(it["_path"].stat().st_size for it in missing_raw)
    print(f"cloud          {CLOUD}")
    print(f"plan           {u.get('plan', '?')} — credits {credits.get('usage', 0)}/"
          f"{credits.get('limit', 0)} ({credits.get('used_percent', 0)}%)")
    print(f"storage used   {human(storage)} ({u.get('objects', {}).get('usage', 0)} objects)")
    print(f"local library  {len(items)} wallpapers, {human(local_bytes)}")
    print(f"uploaded       {len(items) - len(missing_raw)}/{len(items)} originals, "
          f"{len(items) - len(missing_thumb)}/{len(items)} thumbnails")
    if missing_raw:
        print(f"missing        {len(missing_raw)} originals ({human(pending_bytes)})")
        for it in missing_raw[:10]:
            print(f"                 {it['file']}")
    limit = u.get("media_limits", {}).get("raw_max_size_bytes")
    if limit:
        parted = [it for it in items if it["_path"].stat().st_size > limit]
        if parted:
            print(f"{len(parted)} files exceed {human(limit)} and are stored in "
                  f"{len(raw_targets(parted[0]))}+ parts:")
    extra = [pid for pid in raws if pid.split("/")[-1].split(".")[0] not in
             {it["_md5"] for it in items}]
    if extra:
        print(f"not in local catalog: {len(extra)} raw assets (run status --extra to list)")
        if args.extra:
            for pid in extra:
                print(f"                 {pid}")


def cmd_upload(args):
    u = usage()
    limit = u.get("media_limits", {}).get("raw_max_size_bytes", 10_000_000)
    items = items_with_digest()
    raws = list_assets(RAW)
    imgs = list_assets(IMAGE)
    todo = []
    for it in items:
        for t in raw_targets(it):
            if t["public_id"] not in raws:
                todo.append(("raw", it, t))
        if thumb_id(it) not in imgs:
            todo.append(("thumb", it, None))
    if args.limit:
        todo = todo[:args.limit]
    if args.dry_run:
        size = sum(j[2]["size"] if j[0] == "raw" else thumb_path(j[1]).stat().st_size
                   for j in todo)
        print(f"{len(todo)} uploads would be sent ({human(size)})")
        return
    print(f"uploading {len(todo)} files with {args.jobs} workers")
    done = failed = 0
    errors = []
    t0 = time.time()

    def send(job):
        kind, it, target = job
        if kind == "raw":
            data = it["_path"].read_bytes()
            chunk = data[target["offset"]:target["offset"] + target["size"]]
            return upload(chunk, Path(target["public_id"]).name, RAW, target["public_id"],
                          overwrite=True)
        return upload(thumb_path(it).read_bytes(), f"{it['_md5']}.jpg", IMAGE,
                      thumb_id(it), overwrite=True)

    def one(job):
        """Transient TLS/read timeouts happen on busy connections: retry twice."""
        last = None
        for attempt in (1, 2, 3):
            try:
                return job[0], job[1], send(job)
            except Exception as e:  # noqa: BLE001
                last = e
                if attempt < 3:
                    time.sleep(2 * attempt)
        raise last

    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        futures = [ex.submit(one, j) for j in todo]
        for n, fut in enumerate(futures, 1):
            try:
                kind, it, res = fut.result()
                done += 1
                if n % 25 == 0 or n == len(todo):
                    rate = n / max(time.time() - t0, 1e-6)
                    print(f"  {n}/{len(todo)}  {rate:.1f} files/s")
            except Exception as e:  # noqa: BLE001
                failed += 1
                errors.append(str(e)[:200])
    print(f"uploaded {done}, failed {failed} in {time.time() - t0:.0f}s")
    for e in errors[:10]:
        print(f"  {e}")


def cmd_verify(args):
    items = items_with_digest()
    raws = list_assets(RAW)
    imgs = list_assets(IMAGE)
    bad, checked = [], 0
    todo = items[:args.limit] if args.limit else items

    def fetch(url: str) -> bytes:
        req = urllib.request.Request(url + f"?_={int(time.time())}",
                                     headers={"User-Agent": "WCM-admin/1.0",
                                              "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()

    for it in todo:
        local = it["_path"].read_bytes()
        for target in raw_targets(it):
            checked += 1
            asset = raws.get(target["public_id"])
            if not asset:
                bad.append(f"original part {target['part']} not uploaded: {it['file']}")
                continue
            try:
                remote = fetch(asset["secure_url"])
            except Exception as e:  # noqa: BLE001
                bad.append(f"original download failed: {it['file']}: {e}")
                continue
            want = local[target["offset"]:target["offset"] + target["size"]]
            if remote != want:
                bad.append(f"original differs: {it['file']} (part {target['part']})")
        checked += 1
        asset = imgs.get(thumb_id(it))
        if not asset:
            bad.append(f"thumbnail not uploaded: {it['file']}")
            continue
        try:
            remote = fetch(asset["secure_url"])
        except Exception as e:  # noqa: BLE001
            bad.append(f"thumbnail download failed: {it['file']}: {e}")
            continue
        if hashlib.sha256(remote).hexdigest() != sha256_file(thumb_path(it)):
            bad.append(f"thumbnail checksum differs: {it['file']}")
    print(f"checked {checked} files, {len(bad)} problems")
    for b in bad[:20]:
        print(f"  {b}")
    if bad:
        raise SystemExit(1)


def parents(items: list[dict]) -> dict[str, str]:
    """converted md5 -> original md5, derived exactly like the worker migration."""
    originals = {}
    for it in items:
        if it["status"] != "Original":
            continue
        originals.setdefault((it.get("slug"), it.get("source"), it.get("pin")), []).append(it)
    out = {}
    for it in items:
        if it["status"] != "Converted":
            continue
        cands = originals.get((it.get("slug"), it.get("source"), it.get("pin")), [])
        if len(cands) == 1:
            out[it["_md5"]] = cands[0]["_md5"]
    return out


def latest_version() -> int:
    try:
        req = urllib.request.Request(
            f"{DELIVERY}/raw/upload/wallpapers/catalog/catalog-latest.json"
            f"?_={int(time.time())}", headers={"User-Agent": "WCM-admin/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return int(json.loads(r.read())["catalog_version"])
    except Exception:  # noqa: BLE001 — first publish, or nothing published yet
        return 0


def cmd_publish(args):
    items = items_with_digest()
    raws = list_assets(RAW)
    imgs = list_assets(IMAGE)
    missing = [it for it in items if not uploaded(it, raws)]
    missing_thumbs = [it for it in items if thumb_id(it) not in imgs]
    if missing or missing_thumbs:
        print(f"{len(missing)} originals and {len(missing_thumbs)} thumbnails are not uploaded yet")
        if not args.allow_partial:
            fail("run `upload` first, or pass --allow-partial")
        keep = {it["_md5"] for it in items if it not in missing and it not in missing_thumbs}
        items = [it for it in items if it["_md5"] in keep]
    parent = parents(items)
    version = args.version or latest_version() + 1
    entries, total = [], 0
    for it in items:
        data = it["_path"].read_bytes()
        targets = raw_targets(it)
        parts = [{"url": raws[t["public_id"]]["secure_url"], "bytes": t["size"],
                  "sha256": hashlib.sha256(
                      data[t["offset"]:t["offset"] + t["size"]]).hexdigest()}
                 for t in targets] if len(targets) > 1 else None
        thumb = imgs[thumb_id(it)]
        cat = {k: v for k, v in it.items() if not k.startswith("_")}
        entry = {
            "id": it["_md5"],
            "kind": "converted" if it["status"] == "Converted" else "original",
            "parent_id": parent.get(it["_md5"]),
            "url": (parts[0]["url"] if parts else raws[targets[0]["public_id"]]["secure_url"]),
            "thumb_url": thumb["secure_url"],
            "bytes": len(data),
            "thumb_bytes": thumb_path(it).stat().st_size,
            "sha256": hashlib.sha256(data).hexdigest(),
            "thumb_sha256": sha256_file(thumb_path(it)),
            "license": {"class": "unknown", "name": "Unverified — check the source before reuse",
                        "url": it.get("pin") or it.get("source") or ""},
            "catalog": cat,
        }
        if parts:
            entry["parts"] = parts
        entries.append(entry)
        total += entry["bytes"]
    manifest = {"schema": 1, "catalog_version": version,
                "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "count": len(entries), "bytes": total, "items": entries}
    body = json.dumps(manifest, ensure_ascii=False).encode()
    CLOUD_DIR.mkdir(parents=True, exist_ok=True)
    (CLOUD_DIR / f"catalog-v{version}.json").write_bytes(body)
    immutable = upload(body, f"catalog-v{version}.json", RAW,
                       f"wallpapers/catalog/catalog-v{version}.json")
    pointer = json.dumps({"schema": 1, "catalog_version": version,
                          "catalog_url": immutable["secure_url"],
                          "sha256": hashlib.sha256(body).hexdigest(),
                          "count": len(entries), "bytes": total,
                          "generated": manifest["generated"]}).encode()
    (CLOUD_DIR / "catalog-latest.json").write_bytes(pointer)
    # Cloudinary raw delivery URLs carry a version segment that changes on every
    # upload, so the stable "what is current" pointer lives in a fixed GitHub
    # release asset; the catalog itself stays on Cloudinary.
    upload(pointer, "catalog-latest.json", RAW, "wallpapers/catalog/catalog-latest.json",
           overwrite=True, invalidate=True)
    push_pointer(CLOUD_DIR / "catalog-latest.json")
    print(f"published catalog v{version}: {len(entries)} wallpapers, {human(total)}, "
          f"sha256 {hashlib.sha256(body).hexdigest()[:16]}…")


def push_pointer(path: Path):
    """Publish the pointer as the `library` release asset (stable URL, no version)."""
    gh = shutil.which("gh")
    if not gh:
        fail("the GitHub CLI (gh) is required to publish the catalog pointer")
    view = subprocess.run([gh, "release", "view", POINTER_RELEASE, "--repo", REPO],
                          capture_output=True, text=True)
    if view.returncode != 0:
        run = subprocess.run([gh, "release", "create", POINTER_RELEASE, "--repo", REPO,
                              "--title", "Library catalog", "--latest=false",
                              "--notes", "Current library catalog pointer (published by "
                              "tools/cloud.py; the catalog itself is on Cloudinary)."],
                             capture_output=True, text=True)
        if run.returncode != 0:
            fail(f"gh release create failed: {run.stderr.strip()[:300]}")
    up = subprocess.run([gh, "release", "upload", POINTER_RELEASE, "--repo", REPO,
                         "--clobber", str(path)], capture_output=True, text=True)
    if up.returncode != 0:
        fail(f"gh release upload failed: {up.stderr.strip()[:300]}")
    print(f"pointer -> https://github.com/{REPO}/releases/download/{POINTER_RELEASE}/"
          f"{path.name}")


def cmd_remove(args):
    raws = list_assets(RAW)
    imgs = list_assets(IMAGE)
    raw_ids = [pid for pid in raws if pid.split("/")[-1].split(".")[0] in set(args.md5)]
    img_ids = [pid for pid in imgs if pid.split("/")[-1] in set(args.md5)]
    if not raw_ids and not img_ids:
        fail("nothing found for those MD5s")
    print(f"deleting {len(raw_ids)} raw and {len(img_ids)} image assets")
    if raw_ids:
        print(delete(RAW, raw_ids).get("deleted", {}))
    if img_ids:
        print(delete(IMAGE, img_ids).get("deleted", {}))
    if args.republish:
        cmd_publish(argparse.Namespace(version=None, allow_partial=False))


def cmd_delete_ids(args):
    if not args.yes:
        fail("deletion is permanent — pass --yes to confirm")
    print(delete(args.type, args.ids).get("deleted", {}))


def main():
    if not (CLOUD and KEY and SECRET):
        fail("CLOUDINARY_CLOUD_NAME / API_KEY / API_SECRET missing from .env")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("status", help="what is uploaded and what is missing")
    s.add_argument("--extra", action="store_true", help="list remote assets not in the catalog")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("upload", help="upload missing originals and thumbnails")
    s.add_argument("--limit", type=int)
    s.add_argument("--jobs", type=int, default=4)
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_upload)

    s = sub.add_parser("verify", help="download everything and compare checksums")
    s.add_argument("--limit", type=int)
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("publish", help="build and upload a new catalog version")
    s.add_argument("--version", type=int)
    s.add_argument("--allow-partial", action="store_true")
    s.set_defaults(fn=cmd_publish)

    s = sub.add_parser("remove", help="unpublish wallpapers by MD5")
    s.add_argument("md5", nargs="+")
    s.add_argument("--republish", action="store_true")
    s.add_argument("--yes", action="store_true")
    s.set_defaults(fn=cmd_remove)

    s = sub.add_parser("delete-ids", help="delete assets by public id")
    s.add_argument("ids", nargs="+")
    s.add_argument("--type", choices=[RAW, IMAGE], default=RAW)
    s.add_argument("--yes", action="store_true")
    s.set_defaults(fn=cmd_delete_ids)

    args = p.parse_args()
    if args.cmd == "remove" and not args.yes:
        fail("deletion is permanent — pass --yes to confirm")
    args.fn(args)


if __name__ == "__main__":
    main()
