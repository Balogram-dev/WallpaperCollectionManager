"""One-off: rewrite scratch/overrides.json from id keys to md5 keys.

Category overrides were keyed by wNNNN, which shifts whenever a new source changes
the duplicate set. MD5 keys survive renumbering and renames.
"""
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build  # noqa: E402

SCRATCH = ROOT / "scratch"
LIB = ROOT / "Wallpapers"


def main():
    inv = json.loads((SCRATCH / "inventory.json").read_text(encoding="utf-8"))
    records = inv["records"]
    lib = json.loads((SCRATCH / "library.json").read_text(encoding="utf-8"))
    originals = [i for i in lib["items"] if i["status"] == "Original"]
    overrides = json.loads((SCRATCH / "overrides.json").read_text(encoding="utf-8"))

    # same union-find as build.py
    n = len(records)
    uf = build.UF(n)
    by_md5 = defaultdict(list)
    for i, r in enumerate(records):
        by_md5[r["md5"]].append(i)
    for idxs in by_md5.values():
        for j in idxs[1:]:
            uf.union(idxs[0], j)
    for i in range(n):
        for j in range(i + 1, n):
            if uf.find(i) == uf.find(j):
                continue
            a, b = records[i], records[j]
            ar_a, ar_b = a["w"] / a["h"], b["w"] / b["h"]
            if abs(ar_a - ar_b) / max(ar_a, ar_b) > 0.08:
                continue
            if build.hamming(a["dhash"], b["dhash"]) <= 5:
                uf.union(i, j)
    groups = defaultdict(list)
    for i in range(n):
        groups[uf.find(i)].append(i)
    keepers = [max(idxs, key=lambda i: (records[i]["w"] * records[i]["h"], records[i]["bytes"]))
               for idxs in groups.values()]
    keepers.sort(key=lambda i: records[i]["path"])

    if len(keepers) != len(originals):
        raise SystemExit(f"keeper mismatch: {len(keepers)} vs {len(originals)} originals")
    id_to_md5 = {}
    for rec_i, item in zip(keepers, originals):
        rec = records[rec_i]
        rot = rec.get("exif_orientation", 1) in (5, 6, 7, 8)
        w, h = (rec["h"], rec["w"]) if rot else (rec["w"], rec["h"])
        if (w, h) != (item["w"], item["h"]):
            raise SystemExit(f"order mismatch at {item['id']}: {w}x{h} vs {item['w']}x{item['h']}")
        id_to_md5[item["id"]] = rec["md5"]

    missing = [k for k in overrides if k not in id_to_md5]
    if missing:
        raise SystemExit(f"{len(missing)} override ids not found: {missing[:5]}")
    new = {id_to_md5[k]: v for k, v in overrides.items()}
    shutil.copy2(SCRATCH / "overrides.json", SCRATCH / "overrides.by-id.json")
    (SCRATCH / "overrides.json").write_text(json.dumps(new, indent=0), encoding="utf-8")
    print(f"migrated {len(overrides)} overrides to md5 keys ({len(set(new))} unique)")


if __name__ == "__main__":
    main()
