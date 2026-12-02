# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "pypdf",
# ]
# ///
"""check_export.py -- check an EXPORTED package against standard.json (the add-in owns the export settings, so the
standard states the expected output and checks it here).

  uv run --with pypdf python -I check_export.py --spec model/standards/standard.json --pdf <package.pdf>
      [--twin <second export of the unchanged model>]   determinism: every page_hash equal
      [--baseline <earlier package>]                    titleblock.json sheets[] (number, name) equal
      [--set]                                           set order: titleblock sheet numbers == sheet.set, in order
      [--labels]                                        page labels == export.page_labels, in order
      [--absent Consultant --absent "Checked By"]       stock text: 0 hits each
      [--present "main bedroom=4"]                      positive control: exactly n hits

Checks always run: media box per page within export.media_box_tol_pt of export.media_box_pt, raster images per
page == export.raster_images_per_page (pages listed in export.raster_waivers are skipped when the titleblock
sheet number is known). Needs `bim` on PATH for the package, search and titleblock checks (twin, baseline, set,
absent, present). Prints one JSON object {ok, checks: [...]}; exit 0 only if every check passed.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

from pypdf import PdfReader


def bim(*a):
    r = subprocess.run(["bim", "pdf", *a], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise SystemExit("bim pdf %s failed (%d): %s" % (a[0], r.returncode, (r.stdout + r.stderr)[:500]))
    return json.loads(r.stdout)


def images(obj, seen):
    """Image XObjects reachable from a resource dict, through Form XObjects (each object counted once)."""
    n = 0
    xo = obj.get("/Resources", {}).get_object().get("/XObject") if obj.get("/Resources") is not None else None
    if xo is None:
        return 0
    for _, ref in xo.get_object().items():
        key = getattr(ref, "idnum", None)
        if key is not None and key in seen:
            continue
        seen.add(key)
        x = ref.get_object()
        if x.get("/Subtype") == "/Image":
            n += 1
        elif x.get("/Subtype") == "/Form":
            n += images(x, seen)
    return n


def page_hashes(pdf, tmp):
    out = os.path.join(tmp, os.path.basename(pdf) + ".ex")
    return [p["page_hash"] for p in bim("package.explode", "--file", pdf, "--out-dir", out)["pages"]]


def hits(pdf, pattern):
    r = bim("search", "--file", pdf, "--pattern", pattern, "--literal", "--max", "100000")
    if r.get("truncated"):
        raise SystemExit("search truncated for " + pattern)
    return len(r["matches"])


def sheets(pdf):
    return [(s["sheet_number"], s["sheet_name"]) for s in bim("bim.extract", "--file", pdf, "--name", "titleblock.json")["content"]["sheets"]]


def set_numbers(spec):
    """Sheet numbers from standard.sheet.set: entries are 'A-101' or {'number': 'A-101', ...}."""
    out = []
    for e in (spec.get("sheet") or {}).get("set") or []:
        out.append(e["number"] if isinstance(e, dict) else str(e))
    return out


def check_set_order(found, want):
    """found: sheet numbers in package order; want: standard.sheet.set. Reports missing, extra and the first misorder."""
    missing = [n for n in want if n not in found]
    extra = [n for n in found if n not in want]
    common_found = [n for n in found if n in want]
    common_want = [n for n in want if n in found]
    first = next((i for i, (x, y) in enumerate(zip(common_found, common_want)) if x != y), None)
    ok = not missing and not extra and first is None and len(found) == len(want)
    return {"check": "set_order", "ok": ok, "pages": len(found), "expected": len(want), "missing": missing, "extra": extra,
            "first_misordered_index": first}


def check_page_labels(labels, want):
    """labels: label per page from the PDF; want: export.page_labels. Empty want means 'not checked' and passes."""
    if not want:
        return {"check": "page_labels", "ok": True, "skipped": "export.page_labels is empty"}
    bad = [{"page": i + 1, "label": labels[i] if i < len(labels) else None, "expected": w}
           for i, w in enumerate(want) if i >= len(labels) or labels[i] != w]
    return {"check": "page_labels", "ok": not bad and len(labels) == len(want), "pages": len(labels), "expected": len(want), "bad": bad}


def check_media_box(sizes, want, tol):
    bad = [i + 1 for i, s in enumerate(sizes) if abs(s[0] - want[0]) > tol or abs(s[1] - want[1]) > tol]
    return {"check": "media_box", "ok": not bad, "pages": len(sizes), "bad_pages": bad, "sizes": sorted({tuple(s) for s in sizes})}


def check_raster(per_page, want, waived_pages=()):
    bad = [i + 1 for i, n in enumerate(per_page) if n != want and (i + 1) not in waived_pages]
    return {"check": "raster_images", "ok": not bad, "per_page": per_page, "bad_pages": bad}


def merge(base, over):
    """Objects merge key by key; scalars and lists replace; a key 'name+' appends to list 'name'."""
    out = dict(base)
    for k, v in over.items():
        if k.endswith("+") and isinstance(v, list):
            key = k[:-1]
            out[key] = list(out.get(key, [])) + [x for x in v if x not in out.get(key, [])]
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def load_spec(path, seen=()):
    """standard.json with its `extends` chain resolved (firm < client < project): the export settings usually live in
    the firm file the project extends, so reading the project file alone has no `export` section."""
    path = os.path.abspath(path)
    if path in seen:
        raise SystemExit("standard extends cycle: " + " -> ".join(list(seen) + [path]))
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    parents = spec.pop("extends", None)
    if parents is None:
        return spec
    merged = {}
    for p in [parents] if isinstance(parents, str) else parents:
        merged = merge(merged, load_spec(p if os.path.isabs(p) else os.path.join(os.path.dirname(path), p), (*seen, path)))
    return merge(merged, spec)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--twin")
    ap.add_argument("--baseline")
    ap.add_argument("--set", action="store_true", dest="check_set")
    ap.add_argument("--labels", action="store_true")
    ap.add_argument("--absent", action="append", default=[])
    ap.add_argument("--present", action="append", default=[])
    a = ap.parse_args(argv)
    spec = load_spec(a.spec)
    ex = spec["export"]
    # media box: export.media_box_pt, else the size the layout names (sheet.sizes[<layout>].media_box_pt; the ec-model firm file keeps it there)
    box = ex.get("media_box_pt") or (((spec.get("sheet") or {}).get("sizes") or {}).get(spec.get("layout")) or {}).get("media_box_pt")
    if not box:
        raise SystemExit("the standard has no export.media_box_pt and no sheet.sizes[<layout>].media_box_pt")
    checks = []
    rd = PdfReader(a.pdf)
    boxes = [[float(v) for v in p.mediabox] for p in rd.pages]
    sizes = [[round(b[2] - b[0], 3), round(b[3] - b[1], 3)] for b in boxes]
    checks.append(check_media_box(sizes, box, ex["media_box_tol_pt"]))
    per = [images(p, set()) for p in rd.pages]
    waived = set()
    if ex.get("raster_waivers"):
        try:
            nums = [s[0] for s in sheets(a.pdf)]
            waived = {i + 1 for i, n in enumerate(nums) if n in ex["raster_waivers"]}
        except SystemExit:
            waived = set()
    checks.append(check_raster(per, ex["raster_images_per_page"], waived))
    with tempfile.TemporaryDirectory() as tmp:
        if a.twin:
            h1, h2 = page_hashes(a.pdf, tmp), page_hashes(a.twin, tmp)
            eq = sum(1 for x, y in zip(h1, h2) if x == y)
            checks.append({"check": "determinism", "ok": len(h1) == len(h2) and eq == len(h1), "equal": "%d/%d" % (eq, len(h1))})
    if a.baseline:
        s1, s2 = sheets(a.pdf), sheets(a.baseline)
        diff = [{"page": i + 1, "now": x, "baseline": y} for i, (x, y) in enumerate(zip(s1, s2)) if x != y]
        checks.append({"check": "titleblock_sheets", "ok": len(s1) == len(s2) and not diff, "sheets": len(s1), "differ": diff})
    if a.check_set:
        checks.append(check_set_order([s[0] for s in sheets(a.pdf)], set_numbers(spec)))
    if a.labels:
        checks.append(check_page_labels(list(rd.page_labels), ex.get("page_labels") or []))
    for pat in a.absent:
        n = hits(a.pdf, pat)
        checks.append({"check": "absent:" + pat, "ok": n == 0, "hits": n})
    for item in a.present:
        pat, n_want = item.rsplit("=", 1)
        n = hits(a.pdf, pat)
        checks.append({"check": "present:" + pat, "ok": n == int(n_want), "hits": n, "expected": int(n_want)})
    ok = all(c["ok"] for c in checks)
    print(json.dumps({"ok": ok, "pdf": a.pdf, "checks": checks}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
