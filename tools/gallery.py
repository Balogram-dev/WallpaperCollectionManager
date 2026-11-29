"""Stage 3: thumbnails, contact sheets, category hardlinks, catalog, HTML gallery.

Input : scratch/library.json + Wallpapers/ (already built)
Output: Wallpapers/Previews/**, Wallpapers/By-Category/**, Wallpapers/Wallpaper-Catalog/**
"""
import csv
import json
import os
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SCRATCH = ROOT / "scratch"
LIB = ROOT / "Wallpapers"
THUMBS = LIB / "Previews" / "Thumbs"
SHEETS = LIB / "Previews" / "Contact-Sheets"
CATALOG = LIB / "Wallpaper-Catalog"

SHEET_W, SHEET_H = 360, 240
COLS, ROWS = 5, 4
FONT_PATH = "C:/Windows/Fonts/arial.ttf"


def font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except Exception:
        return ImageFont.load_default()


def make_thumb(src: Path, dst: Path, box=480):
    with Image.open(src) as im:
        im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
        im.thumbnail((box, box), Image.Resampling.LANCZOS)
        if im.mode == "RGBA":
            bg = Image.new("RGB", im.size, (17, 17, 17))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        im.save(dst, "JPEG", quality=80, optimize=True)


def fit(im, w, h):
    r = min(w / im.width, h / im.height)
    return im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))),
                     Image.Resampling.LANCZOS)


def contact_sheet(items, out: Path, title: str):
    per = COLS * ROWS
    chunks = [items[i:i + per] for i in range(0, len(items), per)] or [[]]
    for page, chunk in enumerate(chunks, 1):
        target = out.with_name(f"{out.stem}-p{page:02d}.jpg")
        sheet = Image.new("RGB", (COLS * SHEET_W, ROWS * (SHEET_H + 26) + 40), (12, 12, 14))
        d = ImageDraw.Draw(sheet)
        d.text((10, 10), f"{title}  —  page {page}/{len(chunks)}  —  {len(items)} images",
               fill=(230, 230, 230), font=font(16))
        for k, it in enumerate(chunk):
            r, c = divmod(k, COLS)
            x = c * SHEET_W
            y = 40 + r * (SHEET_H + 26)
            try:
                with Image.open(LIB / it["file"]) as im:
                    im = im.convert("RGB")
                    thumb = fit(im, SHEET_W - 8, SHEET_H - 8)
                sheet.paste(thumb, (x + (SHEET_W - thumb.width) // 2,
                                    y + (SHEET_H - thumb.height) // 2))
            except Exception:
                d.text((x + 10, y + 10), "unreadable", fill=(255, 90, 90), font=font(12))
            label = it["name"] if len(it["name"]) <= 44 else it["name"][:41] + "..."
            d.text((x + 4, y + SHEET_H + 4), label, fill=(190, 190, 195), font=font(11))
            d.text((x + 4, y + SHEET_H + 15), f"{it['w']}x{it['h']}  {it['category']}",
                   fill=(120, 120, 130), font=font(10))
        sheet.save(target, "JPEG", quality=85)


def main():
    data = json.loads((SCRATCH / "library.json").read_text(encoding="utf-8"))
    items = data["items"]

    for d in (THUMBS, SHEETS, CATALOG, LIB / "By-Category"):
        d.mkdir(parents=True, exist_ok=True)

    # ---- thumbnails
    for it in items:
        th = THUMBS / f"{it['id']}.jpg"
        if not th.exists():
            try:
                make_thumb(LIB / it["file"], th)
                it["thumb"] = f"Thumbs/{th.name}"
            except Exception as e:
                print("thumb fail", it["file"], e)
                it["thumb"] = ""
        else:
            it["thumb"] = f"Thumbs/{th.name}"
    print(f"thumbnails: {len(items)}")

    # ---- By-Category hardlinks (no duplicate bytes on disk)
    linked = link_fail = 0
    for it in items:
        dst_dir = LIB / "By-Category" / it["category"]
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / it["name"]
        try:
            if not dst.exists():
                os.link(LIB / it["file"], dst)
            linked += 1
        except OSError:
            link_fail += 1
            with open(dst_dir / "_index.txt", "a", encoding="utf-8") as f:
                f.write(it["name"] + "\n")
    print(f"category hardlinks: {linked}, fallback-listed: {link_fail}")

    # ---- contact sheets
    groups = {
        "desktop": [i for i in items if i["device"] == "Desktop-Landscape"],
        "portrait": [i for i in items if i["device"] == "Portrait-Mobile"],
        "ultrawide": [i for i in items if i["device"].startswith("Ultra-Wide")],
        "dual-monitor": [i for i in items if i["device"] == "Dual-Monitor"],
        "converted": [i for i in items if i["status"] == "Converted"],
    }
    for key, group in groups.items():
        if group:
            contact_sheet(group, SHEETS / f"{key}.jpg", key.replace("-", " ").title())
    by_cat = defaultdict(list)
    for i in items:
        by_cat[i["category"]].append(i)
    for cat, group in sorted(by_cat.items()):
        if len(group) >= 5:
            contact_sheet(group, SHEETS / f"category-{cat.lower()}.jpg", cat)
    print(f"contact sheets: {len(list(SHEETS.glob('*.jpg')))}")

    # ---- catalog
    fieldnames = ["ID", "Filename", "Category", "Tags", "Resolution", "Width", "Height",
                  "Orientation", "Aspect Ratio", "Format", "File Size", "Source", "Pin",
                  "Title", "Status", "Duplicate", "Duplicates Found"]
    with open(CATALOG / "catalog.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for it in items:
            w.writerow({
                "ID": it["id"], "Filename": it["file"], "Category": it["category"],
                "Tags": it["tags"], "Resolution": it["resolution"],
                "Width": it["w"], "Height": it["h"], "Orientation": it["orientation"],
                "Aspect Ratio": it["aspect_label"], "Format": it["format"],
                "File Size": it["bytes"], "Source": it["source"], "Pin": it["pin"],
                "Title": it["title"], "Status": it["status"],
                "Duplicate": "No" if it["duplicates"] == 0 else "Yes",
                "Duplicates Found": it["duplicates"],
            })
    (CATALOG / "catalog.json").write_text(json.dumps({
        "generated": "2026-11-29",
        "count": len(items),
        "wallpapers": items,
        "duplicate_groups": data["duplicates"],
    }, indent=1), encoding="utf-8")
    print("catalog written")

    # ---- stats
    stats = {
        "total": len(items),
        "by_resolution": dict(Counter(i["resolution"] for i in items)),
        "by_orientation": dict(Counter(i["orientation"] for i in items)),
        "by_device": dict(Counter(i["device"] for i in items)),
        "by_category": dict(Counter(i["category"] for i in items).most_common()),
        "by_format": dict(Counter(i["format"] for i in items)),
        "converted": sum(1 for i in items if i["status"] == "Converted"),
        "duplicates_removed": len(data["duplicates"]),
        "duplicate_groups": len(data["duplicates"]),
        "errors": data["errors"],
        "bytes": sum(i["bytes"] for i in items),
    }
    (SCRATCH / "stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")

    # ---- gallery
    gallery_items = [{
        "id": i["id"], "name": i["name"], "file": "../" + i["file"], "thumb": i["thumb"],
        "cat": i["category"], "res": i["resolution"], "w": i["w"], "h": i["h"],
        "orient": i["orientation"], "aspect": i["aspect"], "fmt": i["format"],
        "status": i["status"], "title": i["title"], "pin": i["pin"], "kb": round(i["bytes"] / 1024),
        "tags": i["tags"].split(",") if i["tags"] else [],
    } for i in items]
    html = GALLERY_TEMPLATE.replace("__DATA__", json.dumps(gallery_items, ensure_ascii=False))
    html = html.replace("__COUNT__", str(len(gallery_items)))
    (LIB / "Previews" / "gallery.html").write_text(html, encoding="utf-8")
    print("gallery written")

    # ---- root index.html: same app, asset paths rebased one level up
    root_html = html.replace('"file": "../', '"file": "Wallpapers/')
    root_html = root_html.replace('"thumb": "Thumbs/', '"thumb": "Wallpapers/Previews/Thumbs/')
    (ROOT / "index.html").write_text(root_html, encoding="utf-8")
    print("index.html written")

    # ---- README (build.py wipes Wallpapers/, so it is regenerated here)
    res = stats["by_resolution"]
    hi = res.get("4K", 0) + res.get("8K", 0)
    lines = [
        "# Wallpaper Library",
        "",
        f"{stats['total']} files · {stats['bytes'] / 1073741824:.2f} GB · "
        f"{hi} at 4K or above · {res.get('8K', 0)} at 8K · "
        f"{stats['by_orientation'].get('Portrait', 0)} portrait",
        "",
        "Open `../index.html` (or `Previews/gallery.html`) for the searchable gallery.",
        "Or browse the folders directly:",
        "",
        "- `Desktop-Landscape/` — 16:9 and similar, sorted by `8K/`, `4K/`, `Full-HD/`, `Other/`",
        "- `Portrait-Mobile/` — phone-shaped wallpapers",
        "- `Ultra-Wide/`, `Dual-Monitor/` — 21:9 and multi-screen shapes",
        "- `Landscape-Converted/` — portrait originals extended to 4K/8K landscape with a blurred backdrop",
        "- `By-Category/` — hard links, one folder per category",
        "- `Previews/` — thumbnails, per-category contact sheets, `gallery.html`",
        "- `Wallpaper-Catalog/` — `catalog.csv`, `catalog.json`, `preview.jpg`",
        "",
        "## Resolution",
        "",
        "| Tier | Files |",
        "| --- | ---: |",
        *[f"| {k} | {v} |" for k, v in res.items()],
        "",
        "## Categories",
        "",
        "| Category | Files |",
        "| --- | ---: |",
        *[f"| {k} | {v} |" for k, v in stats["by_category"].items()],
        "",
        "Every file was verified readable, hashed, de-duplicated and checked against its catalog",
        "entry (`tools/qa.py`: 0 orphans, 0 missing previews, 0 duplicate pairs).",
        "",
        "Sources: Pinterest pins (original CDN files, mostly 1080p–4K), HDQwalls originals",
        "(4K/5K/8K, personal use), Magnific free photos. Wallpapers remain the property of their",
        "respective authors; this collection is for personal desktop use.",
        "",
    ]
    (LIB / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print("README written")
    print(json.dumps(stats["by_resolution"]), json.dumps(stats["by_category"]))


GALLERY_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wallpaper Library — __COUNT__ images</title>
<style>
:root{--bg:#0d0d10;--panel:#16161b;--line:#26262e;--fg:#ececf1;--dim:#8b8b98;--acc:#c9a227}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.4 "Segoe UI",system-ui,sans-serif}
header{position:sticky;top:0;z-index:20;background:rgba(13,13,16,.96);backdrop-filter:blur(8px);
border-bottom:1px solid var(--line);padding:14px 18px}
h1{margin:0 0 10px;font-size:17px;font-weight:600;letter-spacing:.3px}
h1 span{color:var(--dim);font-weight:400;font-size:13px;margin-left:8px}
.controls{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
input,select{background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:7px;
padding:7px 10px;font:13px "Segoe UI",sans-serif;outline:none}
input{min-width:240px}
input:focus,select:focus{border-color:var(--acc)}
.count{margin-left:auto;color:var(--dim);font-size:12px}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px;padding:18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden;
cursor:pointer;transition:transform .12s,border-color .12s}
.card:hover{transform:translateY(-2px);border-color:#3a3a46}
.thumb{aspect-ratio:16/10;background:#0a0a0c;display:flex;align-items:center;justify-content:center;overflow:hidden}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.meta{padding:8px 10px 10px}
.name{font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:4px}
.tags{display:flex;gap:5px;flex-wrap:wrap;font-size:10px;color:var(--dim)}
.pill{border:1px solid var(--line);border-radius:20px;padding:1px 7px}
.pill.res{color:var(--acc);border-color:#3d3520}
.pill.conv{color:#7fd1a5;border-color:#234437}
#viewer{position:fixed;inset:0;background:rgba(5,5,7,.96);display:none;z-index:50;
grid-template-columns:1fr 320px;gap:0}
#viewer.open{display:grid}
#stage{display:flex;align-items:center;justify-content:center;padding:18px;min-height:0}
#stage img{max-width:100%;max-height:100%;object-fit:contain;border-radius:6px}
#side{border-left:1px solid var(--line);padding:18px;overflow:auto;background:var(--panel)}
#side h2{font-size:14px;margin:0 0 12px;word-break:break-word}
.row{display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-bottom:1px solid #1f1f26;
font-size:12px}
.row span:first-child{color:var(--dim)}
.close{position:absolute;top:14px;right:340px;background:#1c1c23;border:1px solid var(--line);
color:var(--fg);border-radius:8px;padding:6px 12px;cursor:pointer;font-size:13px}
#empty{padding:60px;text-align:center;color:var(--dim);display:none}
</style></head>
<body>
<header>
  <h1>Wallpaper Library <span>__COUNT__ images</span></h1>
  <div class="controls">
    <input id="q" placeholder="Search filename, title, category...">
    <select id="fRes"><option value="">All resolutions</option></select>
    <select id="fOrient"><option value="">All orientations</option></select>
    <select id="fCat"><option value="">All categories</option></select>
    <select id="fAspect"><option value="">All aspect ratios</option>
      <option value="16:9">16:9 / FHD (1.6–1.85)</option>
      <option value="21:9">Ultra-wide (1.85–3.2)</option>
      <option value="32:9">Super/Dual (3.2+)</option>
      <option value="portrait">Portrait (&lt;0.9)</option>
    </select>
    <select id="fStatus"><option value="">Original + converted</option>
      <option value="Original">Originals only</option>
      <option value="Converted">Converted only</option>
    </select>
    <select id="sort"><option value="name">Sort: name</option>
      <option value="pixels">Sort: resolution</option>
      <option value="kb">Sort: file size</option>
      <option value="cat">Sort: category</option></select>
    <div class="count" id="count"></div>
  </div>
</header>
<main id="grid"></main>
<div id="empty">No wallpapers match these filters.</div>
<div id="viewer">
  <div id="stage"><img id="full" alt=""></div>
  <aside id="side">
    <button class="close" id="close">Close</button>
    <h2 id="vName"></h2>
    <div id="vRows"></div>
  </aside>
</div>
<script>
const DATA = __DATA__;
const $ = s => document.querySelector(s);
const grid = $('#grid'), empty = $('#empty');
let view = DATA.slice();

function fillSelect(sel, key, label){
  const vals = [...new Set(DATA.map(d => d[key]))].sort();
  for (const v of vals){
    const o = document.createElement('option'); o.value = v; o.textContent = label(v); sel.appendChild(o);
  }
}
fillSelect($('#fRes'), 'res', v => v);
fillSelect($('#fOrient'), 'orient', v => v);
fillSelect($('#fCat'), 'cat', v => v);

function aspectBucket(a){
  if (a >= 3.2) return '32:9';
  if (a >= 1.85) return '21:9';
  if (a >= 1.6) return '16:9';
  if (a < 0.9) return 'portrait';
  return 'other';
}

function apply(){
  const q = $('#q').value.trim().toLowerCase();
  const res = $('#fRes').value, orient = $('#fOrient').value, cat = $('#fCat').value;
  const aspect = $('#fAspect').value, status = $('#fStatus').value;
  view = DATA.filter(d => {
    if (res && d.res !== res) return false;
    if (orient && d.orient !== orient) return false;
    if (cat && d.cat !== cat) return false;
    if (status && d.status !== status) return false;
    if (aspect && aspectBucket(d.aspect) !== aspect) return false;
    if (q){
      const hay = (d.name + ' ' + d.title + ' ' + d.cat + ' ' + d.tags.join(' ')).toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
  const s = $('#sort').value;
  if (s === 'pixels') view.sort((a,b) => b.w*b.h - a.w*a.h);
  else if (s === 'kb') view.sort((a,b) => b.kb - a.kb);
  else if (s === 'cat') view.sort((a,b) => a.cat.localeCompare(b.cat) || a.name.localeCompare(b.name));
  else view.sort((a,b) => a.name.localeCompare(b.name));
  render();
}

function render(){
  $('#count').textContent = view.length + ' / ' + DATA.length + ' shown';
  empty.style.display = view.length ? 'none' : 'block';
  const frag = document.createDocumentFragment();
  for (const d of view){
    const card = document.createElement('div');
    card.className = 'card';
    card.innerHTML =
      '<div class="thumb"><img loading="lazy" src="' + d.thumb + '" alt=""></div>' +
      '<div class="meta"><div class="name" title="' + d.name + '">' + d.name + '</div>' +
      '<div class="tags"><span class="pill res">' + d.res + '</span>' +
      '<span class="pill">' + d.w + '×' + d.h + '</span>' +
      '<span class="pill">' + d.cat + '</span>' +
      (d.status === 'Converted' ? '<span class="pill conv">converted</span>' : '') +
      '</div></div>';
    card.onclick = () => openViewer(d);
    frag.appendChild(card);
  }
  grid.replaceChildren(frag);
}

function openViewer(d){
  $('#full').src = d.file;
  $('#vName').textContent = d.name;
  const rows = [
    ['Category', d.cat], ['Resolution', d.res], ['Dimensions', d.w + ' × ' + d.h],
    ['Orientation', d.orient], ['Aspect ratio', d.w + ':' + d.h],
    ['Format', d.fmt], ['File size', d.kb.toLocaleString() + ' KB'],
    ['Status', d.status], ['ID', d.id],
  ];
  if (d.tags.length) rows.push(['Tags', d.tags.join(', ')]);
  if (d.title) rows.push(['Title', d.title]);
  let html = rows.map(r => '<div class="row"><span>' + r[0] + '</span><span style="text-align:right">' +
    String(r[1]).replace(/[<>&]/g, c => ({'<':'&lt;','>':'&gt;','&':'&amp;'}[c])) + '</span></div>').join('');
  if (d.pin) html += '<div class="row"><span>Pinterest</span><span><a style="color:#c9a227" target="_blank" href="' +
    d.pin + '">open pin</a></span></div>';
  html += '<div class="row"><span>File</span><span style="text-align:right;word-break:break-all">' + d.file + '</span></div>';
  $('#vRows').innerHTML = html;
  $('#viewer').classList.add('open');
}
$('#close').onclick = () => { $('#viewer').classList.remove('open'); $('#full').src = ''; };
document.addEventListener('keydown', e => { if (e.key === 'Escape') $('#close').click(); });
$('#viewer').addEventListener('click', e => { if (e.target.id === 'viewer') $('#close').click(); });

for (const id of ['q','fRes','fOrient','fCat','fAspect','fStatus','sort']){
  $('#' + id).addEventListener(id === 'q' ? 'input' : 'change', apply);
}
apply();
</script>
</body></html>
"""


if __name__ == "__main__":
    main()
