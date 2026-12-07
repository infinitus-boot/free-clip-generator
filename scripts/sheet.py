#!/usr/bin/env python3
"""Contact sheet: python sheet.py <stills_dir> <out.jpg> [cols=4] [thumb_w=320]

Tiles every image in <stills_dir> (sorted by name) into one JPEG, with the file
name stamped on each tile, so one image shows a whole candidate clip.
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw

def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    cols = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    tw = int(sys.argv[4]) if len(sys.argv) > 4 else 320
    files = sorted(p for p in src.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not files:
        sys.exit(f"no images in {src}")
    files = files[:12]  # skill rule: max 12 thumbnails per sheet
    thumbs = []
    for f in files:
        im = Image.open(f).convert("RGB")
        th = max(2, round(im.height * tw / im.width) // 2 * 2)
        thumbs.append((f.stem, im.resize((tw, th))))
    th = max(t.height for _, t in thumbs)
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (16, 16, 16))
    d = ImageDraw.Draw(sheet)
    for i, (name, im) in enumerate(thumbs):
        x, y = (i % cols) * tw, (i // cols) * th
        sheet.paste(im, (x, y))
        d.rectangle([x, y, x + 8 * len(name) + 8, y + 14], fill=(0, 0, 0))
        d.text((x + 4, y + 1), name, fill=(255, 255, 255))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=82)
    print(out)

if __name__ == "__main__":
    main()
