"""Stage 1: inventory every source image -> scratch/inventory.json

Reads:  pinterest-4k-wallpapers/**/*  (previous collection)
        scratch/new/*                (new downloads)
Writes: scratch/inventory.json

Every image gets real dimensions (never inferred from filename), format,
byte size, whole-file md5 and a 64-bit dHash for near-duplicate detection.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SCRATCH = ROOT / "scratch"
SOURCES = [ROOT / "pinterest-4k-wallpapers", SCRATCH / "new"]
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".avif"}


def dhash(img, size=8):
    """64-bit difference hash. Robust to resize/recompression, not to crops."""
    g = img.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for row in range(size):
        base = row * (size + 1)
        for col in range(size):
            bits = (bits << 1) | (1 if px[base + col] > px[base + col + 1] else 0)
    return bits


def md5_file(path, chunk=1 << 20):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def main():
    SCRATCH.mkdir(exist_ok=True)
    records = []
    errors = []
    for src in SOURCES:
        if not src.exists():
            print(f"WARNING: source dir missing, skipping: {src}")
            continue
        for path in sorted(src.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in EXTS:
                continue
            try:
                with Image.open(path) as im:
                    im.verify()  # detects truncation
                with Image.open(path) as im:
                    fmt = im.format
                    w, h = im.size
                    exif_orient = 1
                    try:
                        exif_orient = im.getexif().get(274, 1) or 1
                    except Exception:
                        pass
                    # draft() decodes JPEG straight to a small size: much faster
                    im.draft("L", (9, 8))
                    dh = dhash(im)
                records.append({
                    "path": str(path.relative_to(ROOT)).replace("\\", "/"),
                    "w": w, "h": h,
                    "format": fmt,
                    "bytes": path.stat().st_size,
                    "md5": md5_file(path),
                    "dhash": dh,
                    "exif_orientation": exif_orient,
                })
                if len(records) % 100 == 0:
                    print(f"  scanned {len(records)}", flush=True)
            except Exception as e:
                errors.append({"path": str(path), "error": f"{type(e).__name__}: {e}"})
    out = {"records": records, "errors": errors}
    (SCRATCH / "inventory.json").write_text(json.dumps(out), encoding="utf-8")
    print(f"scanned {len(records)} images, {len(errors)} unreadable/corrupt")
    for e in errors[:10]:
        print("  ERR", e["path"], e["error"])


if __name__ == "__main__":
    sys.exit(main())
