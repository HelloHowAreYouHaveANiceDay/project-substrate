#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "pillow",
# ]
# ///
"""contact.py -- tile every PNG/JPG in a directory into one labelled contact sheet.

  uv run --no-project --with pillow python .standards/project-core/kit/contact.py <dir> [--out <dir>/contact.png]
        [--cols 3] [--tile 800]

Label under each tile = the file stem. Files named contact*.png are skipped. Read the sheet as an image and write
what you checked into the LOG.
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw

EXTS = (".png", ".jpg", ".jpeg")


def list_images(d):
    return sorted(f for f in os.listdir(d)
                  if f.lower().endswith(EXTS) and not f.lower().startswith("contact"))


def build(d, out, cols=3, tile=800, label_h=28):
    names = list_images(d)
    if not names:
        raise SystemExit("contact.py: no images in %s" % d)
    rows = (len(names) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tile, rows * (tile + label_h)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, n in enumerate(names):
        im = Image.open(os.path.join(d, n)).convert("RGB")
        im.thumbnail((tile - 8, tile - 8))
        x, y = (i % cols) * tile, (i // cols) * (tile + label_h)
        sheet.paste(im, (x + (tile - im.width) // 2, y + (tile - im.height) // 2))
        draw.text((x + 6, y + tile + 6), os.path.splitext(n)[0], fill="black")
    sheet.save(out)
    return names


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--out")
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--tile", type=int, default=800)
    a = ap.parse_args(argv)
    out = a.out or os.path.join(a.dir, "contact.png")
    names = build(a.dir, out, a.cols, a.tile)
    print("contact.py: %d tiles -> %s" % (len(names), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
