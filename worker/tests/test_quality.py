"""Phase 4: real measurement, EXIF orientation, mismatch/invalid detection, read-only scan."""
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import quality  # noqa: E402
from engine.migrate import migrate_library  # noqa: E402


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def make_root(root: Path) -> Path:
    lib = root / "Wallpapers"
    for d in ("Desktop-Landscape/Full-HD", "Previews/Thumbs", "Wallpaper-Catalog"):
        (lib / d).mkdir(parents=True, exist_ok=True)

    noise = Image.effect_noise((1920, 1080), 90).convert("RGB")
    noise.save(lib / "Desktop-Landscape/Full-HD/good.jpg", "JPEG", quality=95)
    Image.new("RGB", (640, 360), (20, 90, 160)).save(
        lib / "Desktop-Landscape/Full-HD/small.jpg", "JPEG")
    Image.new("RGB", (1280, 720), (128, 128, 128)).save(
        lib / "Desktop-Landscape/Full-HD/flat.jpg", "JPEG")
    (lib / "Desktop-Landscape/Full-HD/broken.jpg").write_text("not an image")
    (lib / "Desktop-Landscape/Full-HD/missing.jpg").write_bytes(b"")
    Image.effect_noise((640, 360), 80).convert("RGB").save(
        lib / "Desktop-Landscape/Full-HD/lowres.jpg", "JPEG", quality=95)

    rotated = Image.new("RGB", (200, 100), (160, 90, 20))
    exif = Image.Exif()
    exif[274] = 6
    rotated.save(lib / "Desktop-Landscape/Full-HD/rotated.jpg", "JPEG", exif=exif)

    specs = [
        ("good.jpg", 1920, 1080, "Full-HD"),
        ("small.jpg", 640, 360, "4K"),
        ("flat.jpg", 1280, 720, "Full-HD"),
        ("broken.jpg", 800, 600, "Full-HD"),
        ("missing.jpg", 800, 600, "Full-HD"),
        ("rotated.jpg", 200, 100, "Full-HD"),
        ("lowres.jpg", 640, 360, "Other-Resolutions"),
    ]
    rows = []
    for i, (name, w, h, res) in enumerate(specs, 1):
        rows.append({
            "id": f"w{i:04d}", "file": f"Desktop-Landscape/Full-HD/{name}", "name": name,
            "category": "Nature", "tags": "", "resolution": res, "w": w, "h": h,
            "orientation": "Landscape", "aspect": round(w / h, 3),
            "aspect_label": f"{w}:{h}", "format": "JPG",
            "bytes": (lib / f"Desktop-Landscape/Full-HD/{name}").stat().st_size,
            "title": "Test", "source": "", "pin": "", "status": "Original",
            "device": "Desktop-Landscape", "slug": "test",
        })
        Image.new("RGB", (48, 32), (10, 10, 10)).save(
            lib / f"Previews/Thumbs/w{i:04d}.jpg", "JPEG")
    (lib / "Wallpaper-Catalog" / "catalog.json").write_text(json.dumps({
        "generated": "test", "count": len(rows), "wallpapers": rows, "duplicate_groups": [],
    }), encoding="utf-8")
    return root


def test_scan_measures_and_flags(tmp_path):
    make_root(tmp_path)
    migrate_library(tmp_path)
    imgs = list((tmp_path / "Wallpapers" / "Desktop-Landscape" / "Full-HD").glob("*"))
    before = {p.name: md5(p) for p in imgs if p.is_file()}

    out = quality.scan_library(tmp_path)
    counts = out["counts"]
    assert counts["scanned"] == 7
    assert counts["invalid"] == 2                     # broken.jpg + missing.jpg
    assert counts["mismatches"] >= 1
    assert counts["review"] >= 3

    # below-1080p alone is informational, not a review defect
    low = quality.results({"issue": "below_1080p"}, root=tmp_path)
    lowres = next(i for i in low["items"] if i["name"] == "lowres.jpg")
    assert lowres["review"] == 0 and lowres["quality_score"] is not None
    assert out["last_run"]["status"] == "done"

    invalid = quality.results({"issue": "invalid"}, root=tmp_path)
    assert invalid["total"] == 2

    bad = quality.results({"issue": "resolution_mismatch"}, root=tmp_path)
    names = {r["name"] for r in bad["items"]}
    assert "small.jpg" in names

    rot = quality.results({"issue": "rotated"}, root=tmp_path)
    assert rot["total"] == 1
    r = rot["items"][0]
    assert r["name"] == "rotated.jpg"
    assert (r["width"], r["height"]) == (200, 100)
    assert (r["effective_width"], r["effective_height"]) == (100, 200)
    assert r["exif_orientation"] == 6
    assert "dimensions_changed" in r["issues"]

    flat = quality.results({"issue": "low_contrast"}, root=tmp_path)
    assert any(i["name"] == "flat.jpg" for i in flat["items"])

    allrows = quality.results({"limit": 100}, root=tmp_path)["items"]
    good = next(i for i in allrows if i["name"] == "good.jpg")
    assert good["quality_score"] is not None and good["quality_score"] >= 50
    assert good["device_fit"].startswith("desktop")

    # read-only guarantee
    after = {p.name: md5(p) for p in imgs if p.is_file()}
    assert before == after


def test_tier_and_device_helpers():
    assert quality.tier_of(1920, 1080) == "Full-HD"
    assert quality.tier_of(3840, 2160) == "4K"
    assert quality.tier_of(7680, 4320) == "8K"
    assert quality.tier_of(5120, 2880) == "4K"
    assert quality.tier_of(1280, 720) == "Other-Resolutions"
    assert quality.device_fit(3840, 2160).startswith("desktop 4K")
    assert quality.device_fit(1080, 1920).startswith("phone 1080p")
    assert quality.device_fit(3440, 1440).startswith("ultrawide")
