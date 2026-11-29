"""Snapshot Wallpapers/ to Backups/Wallpapers-<stamp>/ and verify by MD5.

By-Category entries are NTFS hard links in the source; robocopy copies them as
separate files, so the backup recreates the links from the catalog mapping and
verifies them by inode identity instead of MD5. Usage: python tools/backup.py
"""
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "Wallpapers"


def manifest(root: Path):
    out = {}
    for p in root.rglob("*"):
        if p.is_file() and "By-Category" not in p.parts:
            out[p.relative_to(root).as_posix()] = hashlib.md5(p.read_bytes()).hexdigest()
    return out


def main():
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = ROOT / "Backups" / f"Wallpapers-{stamp}"
    rc = subprocess.run(["robocopy", str(LIB), str(dst), "/E", "/COPY:DAT", "/DCOPY:DAT",
                         "/R:2", "/W:2", "/MT:16", "/NFL", "/NDL", "/NP"])
    if rc.returncode > 7:
        raise SystemExit(f"robocopy failed with exit {rc.returncode}")

    # recreate By-Category hard links: By-Category/<category>/<name> == <item.file>
    cat = json.loads((dst / "Wallpaper-Catalog" / "catalog.json").read_text(encoding="utf-8"))
    relinked = broken = 0
    for it in cat["wallpapers"]:
        link = dst / "By-Category" / it["category"] / it["name"]
        real = dst / it["file"]
        if not (link.exists() and real.exists()):
            broken += 1
            continue
        if link.stat().st_ino != real.stat().st_ino:
            link.unlink()
            os.link(real, link)
            relinked += 1
        if link.stat().st_ino != real.stat().st_ino or link.stat().st_nlink < 2:
            broken += 1

    src_m, dst_m = manifest(LIB), manifest(dst)
    missing = sorted(set(src_m) - set(dst_m))
    diff = sorted(k for k in set(src_m) & set(dst_m) if src_m[k] != dst_m[k])
    report = {
        "stamp": stamp, "source_files": len(src_m), "backup_files": len(dst_m),
        "hardlinks_recreated": relinked, "hardlink_problems": broken,
        "missing_in_backup": missing[:20], "md5_diff": diff[:20],
        "ok": not missing and not diff and not broken,
    }
    (ROOT / "Backups" / f"manifest-{stamp}.json").write_text(json.dumps(report, indent=1),
                                                             encoding="utf-8")
    print(json.dumps(report, indent=1))
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
