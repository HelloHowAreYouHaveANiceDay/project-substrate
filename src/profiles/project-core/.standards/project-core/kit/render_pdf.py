#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "pymupdf",
# ]
# ///
"""render_pdf.py -- render PDF pages to PNG for a vision read (sheet QA).

  uv run --no-project --with pymupdf python .standards/project-core/kit/render_pdf.py <file.pdf> --out <dir>
        [--dpi 110] [--pages 1,3,5-8]

Writes <dir>/p01.png, p02.png, ... (page numbers are 1-based, zero-padded to the page count's width). Prints a JSON
list of the written files. Pair it with contact.py for a contact sheet.
"""
import argparse
import json
import os
import sys

import pymupdf


def parse_pages(spec, n):
    if not spec:
        return list(range(1, n + 1))
    out = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            lo, hi = part.split("-", 1)
            out.extend(range(int(lo), int(hi) + 1))
        elif part:
            out.append(int(part))
    bad = [p for p in out if p < 1 or p > n]
    if bad:
        raise SystemExit("render_pdf.py: pages out of range 1..%d: %s" % (n, bad))
    return out


def render(pdf, out, dpi=110, pages=None):
    os.makedirs(out, exist_ok=True)
    doc = pymupdf.open(pdf)
    wide = max(2, len(str(doc.page_count)))
    written = []
    for p in parse_pages(pages, doc.page_count):
        pix = doc[p - 1].get_pixmap(dpi=dpi)
        f = os.path.join(out, "p%0*d.png" % (wide, p))
        pix.save(f)
        written.append(f)
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("--out", required=True)
    ap.add_argument("--dpi", type=int, default=110)
    ap.add_argument("--pages")
    a = ap.parse_args(argv)
    print(json.dumps(render(a.pdf, a.out, a.dpi, a.pages)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
