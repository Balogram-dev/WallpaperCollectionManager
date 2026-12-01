"""Stage 2: dedupe, classify, name, copy, convert, catalog.

Input : scratch/inventory.json + scratch/new_meta.json + pinterest-4k-wallpapers/manifest.csv
Output: Wallpapers/ tree, scratch/library.json, Wallpaper-Catalog/catalog.{csv,json}
"""
import csv
import json
import os
import re
import shutil
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SCRATCH = ROOT / "scratch"
LIB = ROOT / "Wallpapers"

# ---------------------------------------------------------------- categories
# weight, category, keywords
RULES = [
    ("Anime", ["anime", "manga", "naruto", "one piece", "demon slayer", "goku", "dragon ball",
               "jujutsu", "attack on titan", "aot", "chainsaw man", "luffy", "zoro", "gojo",
               "evangelion", "ghibli", "waifu", "sasuke", "kakashi", "tanjiro", "levi"]),
    ("Gaming", ["gaming", "game", "gamer", "cyberpunk", "minecraft", "valorant", "witcher",
                "elden ring", "god of war", "assassin", "pubg", "fortnite", "league of legends",
                "gta", "call of duty", "sekiro", "horizon forbidden", "doom", "halo",
                "resident evil", "controller", "ps5", "xbox", "steam", "rpg", "nintendo"]),
    ("Cars", ["car ", "cars", "porsche", "ferrari", "lamborghini", "bmw", "mercedes", "audi",
              "jdm", "supra", "gtr", "bugatti", "mclaren", "dodge", "mustang", "tesla",
              "motorcycle", "bike", "automobile", "vehicle", "supercar", "challenger"]),
    ("Space", ["space", "galaxy", "nebula", "astronaut", "planet", "moon", "cosmos", "solar",
               "saturn", "jupiter", "mars", "universe", "black hole", "stars", "milky way", "nasa"]),
    ("Technology", ["technology", "tech", "cyber", "futuristic", "robot", "circuit", "neon",
                    "hacker", "artificial intelligence", " ai ", "matrix", "digital", "hologram"]),
    ("Architecture", ["architecture", "building", "skyscraper", "interior", "house", "cathedral",
                      "temple", "bridge", "tower", "monument", "library"]),
    ("Cityscapes", ["city", "cityscape", "urban", "street", "tokyo", "new york", "skyline",
                    "downtown", "metropolis", "hong kong"]),
    ("Nature", ["nature", "mountain", "forest", "ocean", "sea", "beach", "sunset", "sunrise",
                "lake", "river", "waterfall", "tree", "snow", "desert", "clouds", "island",
                "volcano", "aurora", "flower", "field", "canyon", "jungle", "autumn", "winter",
                "landscape", "sky", "nature", "tropical", "grass", "hill", "valley", "glacier"]),
    ("Animals", ["animal", "cat", "dog", "lion", "tiger", "wolf", "bird", "eagle", "horse",
                 "shark", "whale", "bear", "fox", "deer", "snake", "panda", "leopard", "owl"]),
    ("Fantasy", ["fantasy", "dragon", "wizard", "magic", "elf", "kingdom", "castle", "mythical",
                 "lord of the rings", "sci-fi", "scifi", "alien", "medieval", "knight"]),
    ("Abstract", ["abstract", "pattern", "geometric", "gradient", "fluid", "digital art",
                  "render", "3d", "wave", "shape", "liquid", "smoke", "fractal"]),
    ("Minimalist", ["minimal", "minimalist", "simple", "clean", "plain", "aesthetic minimal"]),
    ("Luxury", ["luxury", "gold", "mansion", "private jet", "rolex", "rich", "premium",
                "elegant", "marble"]),
    ("Sports", ["sport", "football", "soccer", "basketball", "nba", " f1 ", "formula",
                "motogp", "cricket", "tennis", "boxing", "ufc", "dhoni", "messi", "ronaldo"]),
    ("Textures", ["texture", "marble", "concrete", "wood", "fabric", "grunge", "metal"]),
    ("Quotes", ["quote", "quotes", "motivational", "typography", "saying", "mindset",
                "inspirational", "caption", "words of"]),
]
# longer keyword lists for the two biggest Pinterest themes
RULES[0][1].extend(["sukuna", "nezuko", "hinata", "itachi", "madara", "eren", "mikasa",
                    "solo leveling", "blue lock", "hunter x hunter", "dandadan"])
RULES[1][1].extend(["gamers", "gamepad", "rgb", "battle royale", "fps", "open world",
                    "the last of us", "uncharted", "spider-man game", "ghost of tsushima"])
DARK_WORDS = ["dark", "black", "amoled", "oled", "midnight", "noir", "shadow"]

NOISE = {"wallpaper", "wallpapers", "background", "backgrounds", "desktop", "laptop", "pc",
         "computer", "hd", "uhd", "fhd", "4k", "8k", "2k", "5k", "1080p", "1920x1080",
         "3840x2160", "7680x4320", "full", "free", "download", "image", "images", "photo",
         "photos", "pic", "pics", "picture", "pictures", "for", "the", "a", "an", "of", "my",
         "best", "cool", "and", "with", "in", "on", "to", "by", "wallpaper4k", "hdwallpaper",
         "4kwallpaper", "8kwallpaper", "ultra", "high", "quality", "resolution", "screen",
         "monitor", "display"}

ORIENT_WORD = {"Desktop-Landscape": "landscape", "Portrait-Mobile": "portrait"}
TIER_WORD = {"8K": "8k", "4K": "4k", "Full-HD": "fhd", "Other-Resolutions": "other"}


def slug(text, limit=6):
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    toks = [w for w in t.split() if w and w not in NOISE and len(w) > 1]
    toks = toks[:limit]
    return "-".join(toks)[:60].strip("-")


def classify(text, mean_lum):
    """Keyword voting over title+alt+description+board+domain."""
    text = f" {text.lower()} "
    scores = {}
    for cat, kws in RULES:
        s = sum(1 for k in kws if k in text)
        if s:
            scores[cat] = s
    tags = []
    if any(k in text for k in DARK_WORDS) or mean_lum < 45:
        tags.append("dark")
    if scores:
        order = [c for c, _ in RULES]
        best = max(scores.items(), key=lambda kv: (kv[1], -order.index(kv[0])))[0]
    elif "dark" in tags:
        best = "Dark"
    else:
        best = "Uncategorized"
    return best, tags


def tier_of(w, h):
    mx, mn = max(w, h), min(w, h)
    if mx >= 7680 or mn >= 4320:
        return "8K"
    if mx >= 3840 or mn >= 2160:
        return "4K"
    if mx >= 1920 or mn >= 1080:
        return "Full-HD"
    return "Other-Resolutions"


def device_of(aspect):
    if aspect >= 3.75:
        return "Dual-Monitor"
    if aspect >= 3.2:
        return "Ultra-Wide/32-9"
    if aspect >= 2.0:
        return "Ultra-Wide/21-9"
    if aspect >= 1.2:
        return "Desktop-Landscape"
    if aspect >= 0.9:
        return "Other-Orientations"
    return "Portrait-Mobile"


def hamming(a, b):
    return bin(a ^ b).count("1")


def mean_luma(path):
    try:
        with Image.open(path) as im:
            im.draft("L", (32, 32))
            g = im.convert("L").resize((16, 16))
            px = list(g.getdata())
            return sum(px) / len(px)
    except Exception:
        return 128


class UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def load_meta():
    meta = {}
    mf = ROOT / "pinterest-4k-wallpapers" / "manifest.csv"
    if mf.exists():
        with open(mf, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                # exact relative path: filename suffixes are not unique and often empty ("_")
                meta[("old", row["file"].replace("\\", "/"))] = {
                    "title": row.get("title", ""), "domain": row.get("source_domain", ""),
                    "pin": row.get("pin_url", ""), "source": row.get("image_url", ""),
                }
    nm = SCRATCH / "new_meta.json"
    if nm.exists():
        for i, p in enumerate(json.loads(nm.read_text(encoding="utf-8"))):
            entry = {
                "title": p.get("t", ""), "domain": p.get("d", ""),
                "pin": p.get("page") or (f"https://www.pinterest.com/pin/{p['id']}/" if p.get("id") else ""),
                "source": p.get("u", ""),
            }
            # files are zero-padded (0000.jpg) but enumerate() is not
            meta[("new", str(i))] = entry
            meta[("new", f"{i:04d}")] = entry
    # richer metadata: description / alt text / board name, keyed by original image URL
    enriched = {}
    for tag in ("q0", "q1", "q2", "q3", "q4", "q5", "src"):
        f = SCRATCH / f"enriched_{tag}.json"
        if f.exists():
            for p in json.loads(f.read_text(encoding="utf-8")):
                enriched[p["u"]] = p
    return meta, enriched


def lookup_meta(rec, meta_pack):
    meta, enriched = meta_pack
    rel = rec["path"]
    if rel.startswith("scratch/new/"):
        m = meta.get(("new", Path(rel).stem), {})
    else:
        m = meta.get(("old", rel.split("pinterest-4k-wallpapers/", 1)[-1]), {})
    m = dict(m)
    e = enriched.get(m.get("source", ""), {})
    if e:
        m["title"] = m.get("title") or e.get("t") or e.get("gt") or ""
        m["alt"] = e.get("alt", "")
        m["desc"] = e.get("desc", "")
        m["board"] = e.get("board", "")
        m["domain"] = m.get("domain") or e.get("d", "")
    return m


def text_for(m):
    parts = [m.get("title", ""), m.get("alt", ""), m.get("desc", ""), m.get("board", "")]
    return " ".join(p for p in parts if p) + " " + (m.get("domain", "") or "").replace("-", " ")


def main():
    inv = json.loads((SCRATCH / "inventory.json").read_text(encoding="utf-8"))
    records = inv["records"]

    # guard: never wipe the library if any inventory entry points at a vanished source.
    # The count guard below cannot catch this (a stale inventory can still be large).
    missing = [r["path"] for r in records if not (ROOT / r["path"]).exists()]
    if missing:
        sample = "\n  ".join(missing[:5])
        raise SystemExit(
            f"REFUSED: {len(missing)} of {len(records)} inventory sources no longer exist, e.g.:\n  {sample}\n"
            "Run `python tools/scan.py` to rebuild the inventory, or restore the sources, before building.")

    # guard: refuse a rebuild that would shrink the library (stale inventory after source deletion)
    cat_path = LIB / "Wallpaper-Catalog" / "catalog.json"
    if cat_path.exists() and "--force" not in sys.argv:
        cur = len(json.loads(cat_path.read_text(encoding="utf-8"))["wallpapers"])
        if len(records) < cur * 0.9:
            raise SystemExit(
                f"REFUSED: inventory.json has {len(records)} records but the library holds {cur} items; "
                "sources are missing and a rebuild would shrink the library. Pass --force to override.")
    meta = load_meta()
    ov_path = SCRATCH / "overrides.json"
    overrides = json.loads(ov_path.read_text(encoding="utf-8")) if ov_path.exists() else {}
    n = len(records)

    # ---- duplicate groups (exact md5 + perceptual)
    uf = UF(n)
    by_md5 = defaultdict(list)
    for i, r in enumerate(records):
        by_md5[r["md5"]].append(i)
    for idxs in by_md5.values():
        for j in idxs[1:]:
            uf.union(idxs[0], j)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = records[i], records[j]
            if uf.find(i) == uf.find(j):
                continue
            ar_a, ar_b = a["w"] / a["h"], b["w"] / b["h"]
            if abs(ar_a - ar_b) / max(ar_a, ar_b) > 0.08:
                continue
            if hamming(a["dhash"], b["dhash"]) <= 5:
                uf.union(i, j)

    groups = defaultdict(list)
    for i in range(n):
        groups[uf.find(i)].append(i)

    keepers, dup_report = [], []
    for gid, idxs in groups.items():
        best = max(idxs, key=lambda i: (records[i]["w"] * records[i]["h"], records[i]["bytes"]))
        keepers.append(best)
        if len(idxs) > 1:
            dup_report.append({
                "kept": records[best]["path"],
                "dropped": [records[i]["path"] for i in idxs if i != best],
            })
    keepers.sort(key=lambda i: records[i]["path"])
    print(f"{n} files -> {len(keepers)} unique ({(n-len(keepers))} duplicates consolidated)")

    # ---- clean build dir
    if LIB.exists():
        shutil.rmtree(LIB)
    for d in ["Desktop-Landscape", "Portrait-Mobile", "Ultra-Wide", "Dual-Monitor",
              "Landscape-Converted", "Other-Orientations", "By-Category",
              "Previews", "Wallpaper-Catalog"]:
        (LIB / d).mkdir(parents=True, exist_ok=True)

    items = []
    used_names = set()
    dup_by_kept = {d["kept"]: d["dropped"] for d in dup_report}

    for seq, i in enumerate(keepers, 1):
        rec = records[i]
        wid = f"w{seq:04d}"
        src = ROOT / rec["path"]
        m = lookup_meta(rec, meta)
        rot = rec.get("exif_orientation", 1) in (5, 6, 7, 8)
        w, h = (rec["h"], rec["w"]) if rot else (rec["w"], rec["h"])
        aspect = w / h if h else 1
        tier = tier_of(w, h)
        device = device_of(aspect)
        lum = mean_luma(src)
        cat, tags = classify(text_for(m), lum)
        if rec["md5"] in overrides:   # visual review beats keyword guessing (survives ID shifts)
            cat = overrides[rec["md5"]]
        elif wid in overrides:        # legacy id-keyed overrides
            cat = overrides[wid]
        ext = src.suffix.lower().lstrip(".")
        ext = "jpg" if ext in ("jpeg",) else ext

        slug_src = slug(m.get("title", "") or m.get("alt", "")) or cat.lower()
        orient_word = "portrait" if device == "Portrait-Mobile" else \
                      "ultrawide" if device.startswith("Ultra-Wide") else \
                      "landscape" if device in ("Desktop-Landscape", "Dual-Monitor") else "square"
        base = f"{cat.lower()}-{slug_src}-{orient_word}-{TIER_WORD[tier]}"
        name = f"{base}.{ext}"
        sub = f"{device}/{tier}" if device in ("Desktop-Landscape", "Portrait-Mobile") else device
        k = 2
        while f"{sub}/{name}" in used_names:
            name = f"{base}-{k}.{ext}"
            k += 1
        used_names.add(f"{sub}/{name}")

        dst = LIB / sub / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rot:
            with Image.open(src) as im:
                ImageOps.exif_transpose(im).save(dst, quality=95, subsampling=1)
        else:
            shutil.copy2(src, dst)

        items.append({
            "id": wid,
            "file": f"{sub}/{name}",
            "name": name,
            "category": cat,
            "tags": ",".join(tags),
            "resolution": tier,
            "w": w, "h": h,
            "orientation": "Portrait" if aspect < 0.9 else ("Landscape" if aspect <= 2.0 else "Ultra-Wide"),
            "aspect": round(aspect, 3),
            "aspect_label": f"{w}:{h}",
            "format": ext.upper(),
            "bytes": dst.stat().st_size,
            "title": m.get("title", ""),
            "source": m.get("source", ""),
            "pin": m.get("pin", ""),
            "status": "Original",
            "duplicates": len(dup_by_kept.get(rec["path"], [])),
            "device": device,
            "slug": slug_src,
        })

    print(f"organized {len(items)} images")

    # ---- portrait -> landscape conversion (blurred background extension)
    conv = 0
    for it in list(items):
        if not it["file"].startswith("Portrait-Mobile/"):
            continue
        if it["resolution"] not in ("4K", "8K"):
            continue
        if it["aspect"] > 0.75:
            continue
        src = LIB / it["file"]
        tw, th = (7680, 4320) if it["resolution"] == "8K" else (3840, 2160)
        conv_base = f"{it['slug']}-landscape-{TIER_WORD[it['resolution']]}-converted"
        out_name = f"{conv_base}.jpg"
        k = 2
        while f"Landscape-Converted/{out_name}" in used_names:
            out_name = f"{conv_base}-{k}.jpg"
            k += 1
        used_names.add(f"Landscape-Converted/{out_name}")
        out = LIB / "Landscape-Converted" / out_name
        try:
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                s = max(tw / im.width, th / im.height)
                bg = im.resize((max(tw, int(im.width * s) + 1), max(th, int(im.height * s) + 1)),
                               Image.Resampling.LANCZOS)
                l = (bg.width - tw) // 2
                t = (bg.height - th) // 2
                bg = bg.crop((l, t, l + tw, t + th)).filter(ImageFilter.GaussianBlur(55))
                bg = ImageEnhance.Brightness(bg).enhance(0.52)
                fh = th
                fw = max(1, int(im.width * fh / im.height))
                if fw > tw:
                    fw = tw
                    fh = max(1, int(im.height * fw / im.width))
                fg = im.resize((fw, fh), Image.Resampling.LANCZOS)
                bg.paste(fg, ((tw - fw) // 2, (th - fh) // 2))
                bg.save(out, "JPEG", quality=92, subsampling=1)
            items.append({
                "id": f"c{conv+1:04d}",
                "file": f"Landscape-Converted/{out_name}",
                "name": out_name,
                "category": it["category"],
                "tags": it["tags"],
                "resolution": it["resolution"],
                "w": tw, "h": th,
                "orientation": "Landscape",
                "aspect": round(tw / th, 3),
                "aspect_label": f"{tw}:{th}",
                "format": "JPG",
                "bytes": out.stat().st_size,
                "title": it["title"],
                "source": it["source"],
                "pin": it["pin"],
                "status": "Converted",
                "duplicates": 0,
                "device": "Landscape-Converted",
                "slug": it["slug"],
            })
            conv += 1
        except Exception as e:
            print("  CONVERT FAIL", it["file"], e)
    print(f"converted {conv} portraits to landscape")

    (SCRATCH / "library.json").write_text(
        json.dumps({"items": items, "duplicates": dup_report, "errors": inv["errors"]}),
        encoding="utf-8")
    print("wrote scratch/library.json")


if __name__ == "__main__":
    main()
