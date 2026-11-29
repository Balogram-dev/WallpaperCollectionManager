"""Stage 4: quality assurance. Verifies the built library against the catalog."""
import json
import re
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "Wallpapers"
SCRATCH = ROOT / "scratch"


def main():
    cat = json.loads((LIB / "Wallpaper-Catalog" / "catalog.json").read_text(encoding="utf-8"))
    items = cat["wallpapers"]
    problems = []

    # 1. every catalog file exists, non-empty, openable
    for it in items:
        p = LIB / it["file"]
        if not p.exists():
            problems.append(f"MISSING {it['file']}")
            continue
        if p.stat().st_size == 0:
            problems.append(f"EMPTY {it['file']}")
            continue
        if p.stat().st_size != it["bytes"]:
            problems.append(f"SIZE MISMATCH {it['file']}")
        try:
            with Image.open(p) as im:
                im.verify()
        except Exception as e:
            problems.append(f"CORRUPT {it['file']} {e}")
            continue
        with Image.open(p) as im:
            w, h = im.size
        if (w, h) != (it["w"], it["h"]):
            problems.append(f"DIM MISMATCH {it['file']} catalog={it['w']}x{it['h']} actual={w}x{h}")
        # 2. resolution tier recomputed
        mx, mn = max(w, h), min(w, h)
        tier = "8K" if (mx >= 7680 or mn >= 4320) else "4K" if (mx >= 3840 or mn >= 2160) \
            else "Full-HD" if (mx >= 1920 or mn >= 1080) else "Other-Resolutions"
        if tier != it["resolution"]:
            problems.append(f"TIER MISMATCH {it['file']} {it['resolution']} vs {tier}")
        # 3. orientation folder consistency
        a = w / h
        if it["file"].startswith("Portrait-Mobile/") and a >= 0.9:
            problems.append(f"NOT PORTRAIT {it['file']} ar={a:.2f}")
        if it["file"].startswith("Desktop-Landscape/") and not (1.2 <= a < 2.0):
            problems.append(f"NOT LANDSCAPE {it['file']} ar={a:.2f}")
        if it["file"].startswith("Ultra-Wide/") and not (2.0 <= a < 3.75):
            problems.append(f"NOT ULTRAWIDE {it['file']} ar={a:.2f}")
        # 4. filename hygiene
        name = Path(it["file"]).stem
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
            problems.append(f"BAD NAME {it['file']}")
        if name != name.lower():
            problems.append(f"UPPER NAME {it['file']}")

    # 5. orphan files (in device folders but not in catalog)
    catalogued = {it["file"] for it in items}
    on_disk = set()
    for dev in ["Desktop-Landscape", "Portrait-Mobile", "Ultra-Wide", "Dual-Monitor",
                "Landscape-Converted", "Other-Orientations"]:
        base = LIB / dev
        if base.exists():
            for p in base.rglob("*"):
                if p.is_file():
                    on_disk.add(str(p.relative_to(LIB)).replace("\\", "/"))
    orphans = on_disk - catalogued

    # 6. duplicate hashes inside the library (excluding hardlink tree Previews)
    import hashlib
    hashes = {}
    dup = []
    for it in items:
        p = LIB / it["file"]
        h = hashlib.md5(p.read_bytes()).hexdigest()
        if h in hashes:
            dup.append((hashes[h], it["file"]))
        else:
            hashes[h] = it["file"]

    # 7. gallery references
    g = (LIB / "Previews" / "gallery.html").read_text(encoding="utf-8")
    missing_thumbs = [it["id"] for it in items if not (LIB / "Previews" / it["thumb"]).exists()]

    stats = json.loads((SCRATCH / "stats.json").read_text(encoding="utf-8"))
    report = {
        "catalog_items": len(items),
        "files_on_disk": len(on_disk),
        "orphans": sorted(orphans)[:20],
        "problems": problems[:60],
        "problem_count": len(problems),
        "duplicate_pairs_in_library": dup,
        "missing_thumbnails": len(missing_thumbs),
        "gallery_has_data": "const DATA = [" in g,
        "contact_sheets": len(list((LIB / "Previews" / "Contact-Sheets").glob("*.jpg"))),
        "by_resolution": stats["by_resolution"],
        "by_orientation": stats["by_orientation"],
        "by_device": stats["by_device"],
        "by_category": stats["by_category"],
        "converted": stats["converted"],
        "duplicate_groups": stats["duplicate_groups"],
    }
    (SCRATCH / "qa.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2)[:4000])
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
