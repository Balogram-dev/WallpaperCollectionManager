"""Fetch HDQwalls originals listed in scratch/hdq_dl.tsv into scratch/staging_hdq.

curl does the transfer (site blocks non-browser TLS fingerprints on some paths);
Pillow verifies every file is a readable image. Writes scratch/hdq_manifest.json.
"""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SCRATCH = ROOT / "scratch"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def one(row):
    url, out = row
    p = ROOT / out
    if not p.exists() or p.stat().st_size == 0:
        subprocess.run(["curl", "-sS", "-L", "--retry", "2", "--max-time", "90",
                        "-A", UA, "-o", str(p), url], check=False)
    try:
        with Image.open(p) as im:
            im.verify()
        with Image.open(p) as im:
            return {"url": url, "file": out, "w": im.width, "h": im.height,
                    "format": im.format, "bytes": p.stat().st_size}
    except Exception as e:
        return {"url": url, "file": out, "error": f"{type(e).__name__}: {e}"}


def main():
    rows = [line.split("\t") for line in
            (SCRATCH / "hdq_dl.tsv").read_text(encoding="utf-8").splitlines() if line]
    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(one, rows))
    ok = [r for r in results if "error" not in r]
    (SCRATCH / "hdq_manifest.json").write_text(json.dumps(results, indent=0), encoding="utf-8")
    print(f"{len(ok)}/{len(results)} images ok")
    for r in results:
        if "error" in r:
            print("  FAIL", r["file"], r["error"][:80])


if __name__ == "__main__":
    main()
