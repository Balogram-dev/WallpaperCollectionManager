"""Contact sheets of uncategorized images, labelled with catalog IDs, for visual review."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "Wallpapers"
SCRATCH = ROOT / "scratch"
OUT = SCRATCH / "uncat"
CELL_W, CELL_H, COLS, ROWS = 300, 190, 5, 4
FONT = "C:/Windows/Fonts/arialbd.ttf"


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:
        return ImageFont.load_default()


def main():
    data = json.loads((SCRATCH / "library.json").read_text(encoding="utf-8"))
    items = [i for i in data["items"] if i["category"] == "Uncategorized"]
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.jpg"):
        old.unlink()
    per = COLS * ROWS
    index = {}
    for page in range(0, len(items), per):
        chunk = items[page:page + per]
        sheet = Image.new("RGB", (COLS * CELL_W, ROWS * (CELL_H + 22) + 30), (10, 10, 12))
        d = ImageDraw.Draw(sheet)
        d.text((8, 7), f"uncategorized {page+1}-{page+len(chunk)} of {len(items)}",
               fill=(240, 240, 240), font=font(14))
        ids = []
        for k, it in enumerate(chunk):
            r, c = divmod(k, COLS)
            x, y = c * CELL_W, 30 + r * (CELL_H + 22)
            try:
                with Image.open(LIB / it["file"]) as im:
                    im = im.convert("RGB")
                    r2 = min((CELL_W - 6) / im.width, (CELL_H - 6) / im.height)
                    im = im.resize((max(1, int(im.width * r2)), max(1, int(im.height * r2))),
                                   Image.Resampling.LANCZOS)
                sheet.paste(im, (x + (CELL_W - im.width) // 2, y + (CELL_H - im.height) // 2))
            except Exception:
                d.text((x + 6, y + 6), "ERR", fill=(255, 80, 80), font=font(12))
            d.rectangle([x + 2, y + 2, x + 62, y + 22], fill=(0, 0, 0))
            d.text((x + 6, y + 5), it["id"], fill=(255, 220, 60), font=font(14))
            ids.append(it["id"])
        n = page // per + 1
        sheet.save(OUT / f"sheet-{n:02d}.jpg", "JPEG", quality=88)
        index[f"sheet-{n:02d}"] = ids
    (OUT / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    print(f"{len(items)} uncategorized -> {len(index)} sheets in {OUT}")


if __name__ == "__main__":
    main()
