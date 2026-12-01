"""Cloud catalog: manifest validation, download, resume, registration, sync."""
import copy
import hashlib
import random
import json
import sqlite3
import threading
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest
from PIL import Image

from conftest import make_library
from engine import cloud


def jpeg(size=(320, 180), seed=1) -> bytes:
    im = Image.new("RGB", size, ((seed * 37) % 255, (seed * 73) % 255, (seed * 11) % 255))
    im.putpixel((0, 0), (seed % 255, (seed * 3) % 255, 7))
    buf = BytesIO()
    im.save(buf, "JPEG", quality=70)
    return buf.getvalue()


def noisy(size=(1200, 1200), seed=9) -> bytes:
    # deterministic on purpose: Image.effect_noise() advances Pillow's C rand()
    # sequence, which other tests' fixtures depend on
    rnd = random.Random(seed)
    im = Image.frombytes("RGB", size, rnd.randbytes(size[0] * size[1] * 3))
    buf = BytesIO()
    im.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def specs():
    return [
        {"file": "Desktop-Landscape/4K/alpha.jpg", "body": jpeg((320, 180), 1),
         "id": "w0001", "status": "Original", "slug": "alpha"},
        {"file": "Desktop-Landscape/Full-HD/beta.jpg", "body": jpeg((300, 169), 2),
         "id": "w0002", "status": "Original", "slug": "beta"},
        {"file": "Landscape-Converted/21-9/alpha-wide.jpg", "body": jpeg((344, 144), 3),
         "id": "c0003", "status": "Converted", "slug": "alpha", "parent": "w0001"},
    ]


class FakeNet:
    """urlopen replacement: serves registered bytes, honours Range, records requests."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.requests: list[tuple[str, str | None]] = []
        self.chunk_delay = 0.0
        self.first_request = threading.Event()

    def serve(self, url: str, body: bytes) -> str:
        self.files[url] = body
        return url

    def __call__(self, req, timeout=0):
        url = urlunsplit(urlsplit(req.full_url)._replace(query=""))
        rng = req.get_header("Range")
        self.requests.append((url, rng))
        if url not in self.files:
            raise AssertionError(f"unexpected request: {url}")
        body = self.files[url]
        net = self

        class Resp:
            def __init__(self):
                self.status = 200
                self.buf = BytesIO(body)
                if rng:
                    self.buf = BytesIO(body[int(rng.split("=")[1].split("-")[0]):])
                    self.status = 206

            def read(self, n=-1):
                if net.chunk_delay:
                    time.sleep(net.chunk_delay)
                return self.buf.read(n)

            def __enter__(self):
                net.first_request.set()
                return self

            def __exit__(self, *a):
                return False

        return Resp()


@pytest.fixture()
def net(monkeypatch):
    n = FakeNet()
    monkeypatch.setattr(cloud.urllib.request, "urlopen", n)
    return n


def build_manifest(net, entries, version=7) -> dict:
    md5 = {e["id"]: hashlib.md5(e["body"]).hexdigest() for e in entries}
    items, total = [], 0
    for e in entries:
        digest = md5[e["id"]]
        raw = net.serve(f"{cloud.BASE}/raw/upload/v1/wallpapers/originals/{digest}.jpg", e["body"])
        thumb_body = jpeg((48, 32), 40)
        thumb = net.serve(f"{cloud.BASE}/image/upload/v1/wallpapers/thumbs/{digest}.jpg", thumb_body)
        w, h = Image.open(BytesIO(e["body"])).size
        cat = {"id": e["id"], "file": e["file"], "name": Path(e["file"]).name,
               "category": "Nature", "tags": "sky", "resolution": "4K", "w": w, "h": h,
               "orientation": "Portrait" if h > w else "Landscape",
               "aspect": round(w / h, 3), "aspect_label": f"{w}:{h}", "format": "JPG",
               "bytes": len(e["body"]), "title": "T",
               "source": "https://example.com/x.jpg", "pin": "https://pinterest.com/pin/1/",
               "status": e["status"], "device": "Desktop-Landscape", "slug": e["slug"]}
        items.append({"id": digest,
                      "kind": "converted" if e["status"] == "Converted" else "original",
                      "parent_id": md5[e["parent"]] if e.get("parent") else None,
                      "url": raw, "thumb_url": thumb, "bytes": len(e["body"]),
                      "thumb_bytes": len(thumb_body), "sha256": hashlib.sha256(e["body"]).hexdigest(),
                      "thumb_sha256": hashlib.sha256(thumb_body).hexdigest(),
                      "license": {"class": "unknown", "name": "Unverified", "url": cat["pin"]},
                      "catalog": cat})
        total += len(e["body"])
    return {"schema": 1, "catalog_version": version, "generated": "test",
            "count": len(items), "bytes": total, "items": items}


def publish(net, manifest, version=None) -> dict:
    version = version or manifest["catalog_version"]
    body = json.dumps(manifest).encode()
    url = net.serve(f"{cloud.BASE}/raw/upload/v{version}/wallpapers/catalog/"
                    f"catalog-v{version}.json", body)
    net.serve(cloud.POINTER_URL, json.dumps({
        "schema": 1, "catalog_version": version, "catalog_url": url,
        "sha256": hashlib.sha256(body).hexdigest(),
        "count": manifest["count"], "bytes": manifest["bytes"]}).encode())
    return manifest


def wait(root, timeout=30) -> dict:
    deadline = time.time() + timeout
    st = cloud.status(root=root)
    while time.time() < deadline:
        st = cloud.status(root=root)
        if not st["job"] or st["job"]["status"] != "running":
            return st
        time.sleep(0.02)
    raise AssertionError(f"job did not finish: {st['job']}")


def app_root(tmp_path) -> Path:
    root = tmp_path / "app"
    (root / "Wallpapers").mkdir(parents=True)
    return root


def count(root, table="wallpapers") -> int:
    con = sqlite3.connect(root / "data" / "app.db")
    try:
        return con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        con.close()


def meta(root, key) -> str | None:
    con = sqlite3.connect(root / "data" / "app.db")
    try:
        row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None
    finally:
        con.close()


# ---- manifest validation ---------------------------------------------------

@pytest.mark.parametrize("rel,ok", [
    ("Desktop-Landscape/4K/x.jpg", True),
    ("Desktop-Landscape/x.jpg", True),
    ("Other-Orientations/8K/a b (1).png", True),
    ("Landscape-Converted/21-9/x.webp", True),
    ("../x.jpg", False),
    ("Desktop-Landscape/4K/../../x.jpg", False),
    ("Desktop-Landscape/4K/x.exe", False),
    ("Desktop-Landscape/4K/x", False),
    ("C:/Desktop-Landscape/x.jpg", False),
    ("Desktop-Landscape/4K/x.jpg/", True),  # normalized by PurePosixPath: same file
    ("Other/x.jpg", False),
    ("Desktop-Landscape/4K/../x.jpg", False),
    ("Desktop-Landscape//x.jpg", True),
    ("desktop-landscape/4K/x.jpg", False),
])
def test_safe_rel_path(rel, ok):
    assert cloud.safe_rel_path(rel) is ok


def test_validator_accepts_the_real_shape(net):
    m = build_manifest(net, specs())
    assert cloud.validate_manifest(m) is m


@pytest.mark.parametrize("mutate", [
    lambda m: m.update(schema=2),
    lambda m: m.update(count=m["count"] + 1),
    lambda m: m.update(bytes=m["bytes"] + 1),
    lambda m: m["items"][0].update(url="https://evil.example/x.jpg"),
    lambda m: m["items"][0]["catalog"].update(file="Desktop-Landscape/../../etc/x.jpg"),
    lambda m: m["items"][1].update(id=m["items"][0]["id"]),
    lambda m: m["items"][0].update(sha256="nope"),
    lambda m: m["items"][0].update(bytes=0),
    lambda m: m["items"][0].update(license={"class": "maybe"}),
    lambda m: m["items"][0]["catalog"].update(bytes=1),
    lambda m: m["items"][0].update(kind="converted"),
    lambda m: m["items"][0].update(id="W0001"),
])
def test_validator_rejects_tampering(net, mutate):
    m = build_manifest(net, specs())
    bad = copy.deepcopy(m)
    mutate(bad)
    with pytest.raises(ValueError):
        cloud.validate_manifest(bad)


def test_remote_catalog_verifies_checksum(net):
    publish(net, build_manifest(net, specs()))
    assert cloud.remote_catalog()["catalog_version"] == 7
    url = next(u for u in net.files if "catalog-v7" in u)
    net.files[url] = b"{}"
    with pytest.raises(ValueError, match="checksum"):
        cloud.remote_catalog()


def test_catalog_info_reports_plan_and_space(tmp_path, net):
    root = app_root(tmp_path)
    publish(net, build_manifest(net, specs(), version=3))
    info = cloud.catalog_info(root=root)
    assert info["to_download"] == 6 and info["wallpapers_missing"] == 3
    assert info["local_version"] is None and info["enough_space"] is True
    assert info["bytes_to_download"] > 0 and info["required_bytes"] > info["bytes_to_download"]


def test_check_uses_pointer_only(tmp_path, net):
    root = app_root(tmp_path)
    publish(net, build_manifest(net, specs(), version=5))
    res = cloud.check(root=root)
    assert res["remote_version"] == 5 and res["update_available"] is True
    assert res["local_version"] is None


# ---- first launch ----------------------------------------------------------

def test_fresh_download_builds_and_registers_library(tmp_path, net, monkeypatch):
    root = app_root(tmp_path)
    m = build_manifest(net, specs())
    monkeypatch.setattr(cloud, "remote_catalog", lambda: m)
    res = cloud.start(root=root)
    st = wait(root)
    assert st["job"]["status"] == "done"
    assert res["total"] == 6 and st["job"]["done"] == 6 and st["job"]["failed"] == 0
    lib = root / "Wallpapers"
    assert (lib / "Desktop-Landscape/4K/alpha.jpg").read_bytes() == specs()[0]["body"]
    assert (lib / "Desktop-Landscape/Full-HD/beta.jpg").read_bytes() == specs()[1]["body"]
    assert (lib / "Previews/Thumbs/w0001.jpg").exists()
    assert (lib / "Previews/Thumbs/c0003.jpg").exists()
    assert not list(lib.rglob("*.part"))
    con = sqlite3.connect(root / "data" / "app.db")
    try:
        ids = [r[0] for r in con.execute("SELECT id FROM wallpapers ORDER BY id")]
        assert ids == ["c0003", "w0001", "w0002"]
        md5s = {r[0]: r[1] for r in con.execute("SELECT id, md5 FROM wallpapers")}
        assert md5s["w0001"] == hashlib.md5(specs()[0]["body"]).hexdigest()
        rels = con.execute("SELECT original_id, derivative_id FROM relationships").fetchall()
        assert rels == [("w0001", "c0003")]
    finally:
        con.close()
    assert meta(root, "catalog_version") == "7"
    assert st["registered"] == 3
    catalog = json.loads((lib / "Wallpaper-Catalog/catalog.json").read_text(encoding="utf-8"))
    assert catalog["count"] == 3
    assert {w["file"] for w in catalog["wallpapers"]} == {e["file"] for e in specs()}


def test_bad_checksum_is_rejected_and_retry_completes(tmp_path, net, monkeypatch):
    root = app_root(tmp_path)
    m = build_manifest(net, specs())
    monkeypatch.setattr(cloud, "remote_catalog", lambda: m)
    target = next(u for u in net.files if hashlib.md5(specs()[1]["body"]).hexdigest() in u
                  and "originals" in u)
    body = net.files[target]
    net.files[target] = b"\xff" * len(body)  # same length, wrong content
    cloud.start(root=root)
    st = wait(root)
    assert st["job"]["status"] == "done-with-errors" and st["job"]["failed"] == 1
    assert st["failed_items"][0]["path"] == "Desktop-Landscape/Full-HD/beta.jpg"
    assert not (root / "Wallpapers/Desktop-Landscape/Full-HD/beta.jpg").exists()
    assert not list((root / "Wallpapers").rglob("*.part"))
    assert count(root) == 2  # the two good wallpapers are registered
    assert meta(root, "catalog_version") == "7"  # reconciled; the failure is tracked by the job

    net.files[target] = body
    cloud.resume(root=root)
    st = wait(root)
    assert st["job"]["status"] == "done" and st["job"]["failed"] == 0
    assert (root / "Wallpapers/Desktop-Landscape/Full-HD/beta.jpg").read_bytes() == body
    assert count(root) == 3
    assert meta(root, "catalog_version") == "7"


def test_partial_file_resumes_with_range(tmp_path, net, monkeypatch):
    root = app_root(tmp_path)
    entry = {"file": "Desktop-Landscape/4K/only.jpg", "body": jpeg((400, 225), 4),
             "id": "w0001", "status": "Original", "slug": "only"}
    m = build_manifest(net, [entry])
    monkeypatch.setattr(cloud, "remote_catalog", lambda: m)
    part = root / "Wallpapers/Desktop-Landscape/4K/only.jpg.part"
    part.parent.mkdir(parents=True, exist_ok=True)
    half = len(entry["body"]) // 2
    part.write_bytes(entry["body"][:half])
    cloud.start(root=root)
    st = wait(root)
    assert st["job"]["status"] == "done"
    assert (f"bytes={half}-", None) in [(rng, None) for _, rng in net.requests]
    assert (root / "Wallpapers/Desktop-Landscape/4K/only.jpg").read_bytes() == entry["body"]


def test_pause_then_resume(tmp_path, net, monkeypatch):
    root = app_root(tmp_path)
    entry = {"file": "Desktop-Landscape/4K/big.jpg", "body": noisy(),
             "id": "w0001", "status": "Original", "slug": "big"}
    m = build_manifest(net, [entry])
    monkeypatch.setattr(cloud, "remote_catalog", lambda: m)
    net.chunk_delay = 0.05
    cloud.start(root=root)
    assert net.first_request.wait(10)
    cloud.pause(root=root)
    deadline = time.time() + 10
    st = cloud.status(root=root)
    while time.time() < deadline and st["job"]["status"] == "running":
        st = cloud.status(root=root)
        time.sleep(0.02)
    assert st["job"]["status"] == "paused"
    assert cloud.status(root=root)["job"]["status"] == "paused"
    with pytest.raises(ValueError):
        cloud.pause(root=root)
    cloud.resume(root=root)
    st = wait(root)
    assert st["job"]["status"] == "done"
    assert (root / "Wallpapers/Desktop-Landscape/4K/big.jpg").read_bytes() == entry["body"]


def test_oversized_file_is_downloaded_in_parts(tmp_path, net, monkeypatch):
    """Files above the host's per-asset limit arrive as ordered parts and are
    reassembled byte-identically."""
    root = app_root(tmp_path)
    body = jpeg((600, 300), 7)
    m = build_manifest(net, [{"file": "Desktop-Landscape/4K/big.jpg", "body": body,
                              "id": "w0001", "status": "Original", "slug": "big"}])
    item = m["items"][0]
    half = len(body) // 2
    p1, p2 = body[:half], body[half:]
    u1 = net.serve(f"{cloud.BASE}/raw/upload/v1/wallpapers/parts/{item['id']}.p0.jpg", p1)
    u2 = net.serve(f"{cloud.BASE}/raw/upload/v1/wallpapers/parts/{item['id']}.p1.jpg", p2)
    item["url"] = u1
    item["parts"] = [
        {"url": u1, "bytes": len(p1), "sha256": hashlib.sha256(p1).hexdigest()},
        {"url": u2, "bytes": len(p2), "sha256": hashlib.sha256(p2).hexdigest()}]
    cloud.validate_manifest(m)
    monkeypatch.setattr(cloud, "remote_catalog", lambda: m)
    cloud.start(root=root)
    st = wait(root)
    assert st["job"]["status"] == "done" and st["job"]["failed"] == 0
    dest = root / "Wallpapers/Desktop-Landscape/4K/big.jpg"
    assert dest.read_bytes() == body
    assert not list(dest.parent.glob("*.p0")) and not list(dest.parent.glob("*.p1"))
    assert not list(dest.parent.glob("*.part"))


def test_validator_rejects_bad_parts(net):
    m = build_manifest(net, specs())
    it = m["items"][0]
    it["parts"] = [{"url": it["url"], "bytes": it["bytes"] - 1, "sha256": it["sha256"]}]
    with pytest.raises(ValueError):
        cloud.validate_manifest(m)
    it["parts"] = [{"url": it["url"], "bytes": it["bytes"], "sha256": it["sha256"]},
                   {"url": "https://evil.example/p1", "bytes": 1, "sha256": it["sha256"]}]
    with pytest.raises(ValueError):
        cloud.validate_manifest(m)


# ---- existing library ------------------------------------------------------

def test_sync_into_existing_library_keeps_user_data(tmp_path, net, monkeypatch):
    root = make_library(tmp_path)
    con = sqlite3.connect(root / "data" / "app.db")
    con.execute("INSERT INTO favorites VALUES ('w0001','2024-01-01T00:00:00')")
    con.commit()
    con.close()
    alpha = next((root / "Wallpapers").rglob("alpha.jpg")).read_bytes()
    entries = [
        {"file": "Desktop-Landscape/Full-HD/alpha.jpg", "body": alpha, "id": "w0001",
         "status": "Original", "slug": "alpha"},
        {"file": "Desktop-Landscape/Full-HD/new-one.jpg", "body": jpeg((240, 135), 5),
         "id": "w0500", "status": "Original", "slug": "new-one"},
    ]
    m = build_manifest(net, entries)
    monkeypatch.setattr(cloud, "remote_catalog", lambda: m)
    cloud.start(root=root)
    st = wait(root)
    assert st["job"]["status"] == "done"
    assert st["job"]["total"] == 2  # new original + its thumb only
    assert all("alpha.jpg" not in url for url, _ in net.requests)
    assert count(root) == 9
    con = sqlite3.connect(root / "data" / "app.db")
    try:
        assert con.execute("SELECT COUNT(*) FROM favorites").fetchone()[0] == 1
        assert con.execute("SELECT file FROM wallpapers WHERE id='w0500'").fetchone()[0] == \
            "Desktop-Landscape/Full-HD/new-one.jpg"
        assert con.execute("SELECT category FROM wallpapers WHERE id='w0500'").fetchone()[0] == "Nature"
    finally:
        con.close()
    assert meta(root, "catalog_version") == "7"
    catalog = json.loads((root / "Wallpapers/Wallpaper-Catalog/catalog.json")
                         .read_text(encoding="utf-8"))
    assert catalog["count"] == 9


# ---- recovery / control surface -------------------------------------------

def test_recover_marks_dead_jobs(tmp_path):
    root = app_root(tmp_path)
    cloud.ensure(root)
    con = sqlite3.connect(root / "data" / "sync.db")
    con.execute("INSERT INTO sync_jobs(kind,status,total,created_at) VALUES ('sync','running',2,'x')")
    con.execute("INSERT INTO sync_items(job_id,remote_id,kind,path,url,bytes,sha256,status) "
                "VALUES (1,'a','original','p','u',1,'h','downloading')")
    con.commit()
    con.close()
    assert cloud.recover(root)["recovered"] == 1
    st = cloud.status(root=root)
    assert st["job"]["status"] == "interrupted" and st["counts"] == {"pending": 1}


def test_status_is_empty_before_any_job(tmp_path):
    root = app_root(tmp_path)
    st = cloud.status(root=root)
    assert st["job"] is None and st["active"] == [] and st["failed_items"] == []
    with pytest.raises(ValueError):
        cloud.pause(root=root)
