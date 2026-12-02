#!/usr/bin/env python3
"""build_package.py -- generate the reference package PDF from reference/manifest.csv with `bim pdf`.

Stdlib + the `bim` CLI. Usage:
  python build_package.py <project-root> [--out FILE] [--internal] [--keep-work] [--strict]

Steps (all inputs come from the manifest and the merged standard; nothing is hand-assembled):
  1. select rows: status in package.include_status; rows whose terms are in package.exclude_terms are
     dropped unless --internal (then every page is stamped package.internal_stamp)
  2. write work/package/index.html (cover + index table grouped by tier) -> `bim pdf from-html`
  3. PDFs go in as-is (each is probed with `bim pdf info` first: an unreadable one is listed as "not paginated:
     unreadable PDF (<error>)", left out of the merge and counted in `skipped`; --strict aborts instead); images (kind in package.appendix_kinds) are wrapped one per page via `bim pdf from-html`;
     anything else (lidar, GIS, HTML captures, CSV) is listed in the index as "not paginated"
  4. `bim pdf page merge` (index first, then tier/date/id order). Each input is first copied to
     "<seq> R### <title>.pdf", so merge's per-source bookmarks read "R### title"
  5. (tier parent bookmarks wait on `bim pdf bookmark import`, which failed a plain round-trip on 2026-12-01)
  6. `bim pdf attach add` reference/manifest.csv (the package carries its own manifest)
  7. --internal: `bim pdf stamp add --text "<internal_stamp>"`
The package is a derived file: it is written under issued/ (or --out), never under reference/.
"""
import argparse
import csv
import html
import json
import os
import shutil
import subprocess
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_reference import resolve_standard  # noqa: E402

IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


class PdfError(SystemExit):
    pass


def bim(*args):
    cmd = ["bim", "pdf", *args]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise PdfError(f"bim pdf failed ({p.returncode}): {' '.join(cmd)}\n{p.stdout}\n{p.stderr}")
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"raw": p.stdout}


def page_count(pdf):
    info = bim("info", pdf)
    for k in ("pages", "page_count", "pageCount", "PageCount"):
        if k in info:
            return int(info[k])
    return len(bim("page", "list", pdf).get("pages", [])) or 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root")
    ap.add_argument("--out")
    ap.add_argument("--internal", action="store_true", help="include internal-only items and stamp every page")
    ap.add_argument("--project", help="project slug for the default file name")
    ap.add_argument("--strict", action="store_true", help="abort on the first unreadable PDF (default: skip it)")
    ap.add_argument("--keep-work", action="store_true")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root)
    std, _ = resolve_standard(root, None)
    pkg = std["package"]
    slug = a.project or os.path.basename(root).lower().lstrip("_")
    today = date.today().isoformat()
    out = a.out or os.path.join(root, pkg["out"].replace("<yyyy-mm-dd>", today).replace("<project>", slug))
    if os.path.abspath(out).replace("\\", "/").startswith(os.path.join(root, std["layout"]["reference_root"]).replace("\\", "/")):
        raise SystemExit("refusing to write the package under reference/ (it is derived)")
    work = os.path.join(root, "work", "package")
    os.makedirs(work, exist_ok=True)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    with open(os.path.join(root, std["layout"]["reference_root"], "manifest.csv"), encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["status"] in pkg["include_status"]]
    excluded = [r for r in rows if r["terms"] in pkg["exclude_terms"]]
    if not a.internal:
        rows = [r for r in rows if r["terms"] not in pkg["exclude_terms"]]
    order = pkg.get("order", ["tier", "date", "id"])
    rows.sort(key=lambda r: tuple(r.get(k, "") for k in order))

    # 3. paginate each row
    items, unreadable = [], {}
    for r in rows:
        lp = os.path.join(root, r["local_path"])
        ext = os.path.splitext(lp)[1].lower()
        pdf = None
        if ext == ".pdf" and os.path.isfile(lp):
            pdf = lp
            if not a.strict:
                try:
                    bim("info", lp)
                except PdfError as e:
                    lines = [x.strip() for x in str(e).splitlines() if x.strip()]
                    unreadable[r["id"]] = (lines[-1] if lines else "bim pdf info failed")[:160]
                    pdf = None
        elif ext in IMG_EXT and r["kind"] in pkg["appendix_kinds"] and os.path.isfile(lp):
            page = os.path.join(work, f"{r['id']}.html")
            with open(page, "w", encoding="utf-8") as f:
                f.write("<html><head><style>@page{size:letter landscape;margin:0.4in}body{font:10pt sans-serif}"
                        "img{max-width:100%;max-height:6.8in;display:block;margin:auto}</style></head><body>"
                        f"<p><b>{html.escape(r['id'])}</b> {html.escape(r['title'])} &middot; {html.escape(r['issuer'])} "
                        f"&middot; {html.escape(r['date'])} &middot; {html.escape(r['terms'])}</p>"
                        f"<img src=\"file:///{lp.replace(os.sep, '/')}\"></body></html>")
            pdf = os.path.join(work, f"{r['id']}.pdf")
            bim("from-html", "--file", page, "--out", pdf, "--landscape")
        items.append((r, pdf))

    # 2. index
    def cell(s):
        return html.escape(s or "")
    trs, last_tier = [], None
    for r, pdf in items:
        if r["tier"] != last_tier:
            trs.append(f"<tr class=t><td colspan=7>{cell(r['tier'])} &mdash; {cell(std['tiers'].get(r['tier'], ''))}</td></tr>")
            last_tier = r["tier"]
        trs.append("<tr>" + "".join(f"<td>{cell(x)}</td>" for x in (
            r["id"], r["title"], r["date"], r["issuer"], r["terms"], r["supports"],
            "in package" if pdf else (f"not paginated: unreadable PDF ({unreadable[r['id']]})" if r["id"] in unreadable
                                      else "not paginated: " + r["local_path"]))) + "</tr>")
    idx_html = os.path.join(work, "index.html")
    with open(idx_html, "w", encoding="utf-8") as f:
        f.write("<html><head><style>@page{size:letter landscape;margin:0.5in}body{font:8.5pt sans-serif}"
                "table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:2px 4px;"
                "vertical-align:top;text-align:left}tr.t td{background:#eee;font-weight:bold}</style></head><body>"
                f"<h1>Reference package &mdash; {cell(slug)}</h1><p>Generated {today} from reference/manifest.csv "
                f"({len(items)} items; {len(excluded)} internal-only items {'INCLUDED' if a.internal else 'excluded'}). "
                "The manifest is attached to this PDF.</p>"
                "<table><tr><th>ID</th><th>Title</th><th>Date</th><th>Issuer</th><th>Terms</th><th>Supports</th>"
                "<th>Location</th></tr>" + "".join(trs) + "</table></body></html>")
    idx_pdf = os.path.join(work, "index.pdf")
    bim("from-html", "--file", idx_html, "--out", idx_pdf, "--landscape")

    # 4+5. merge with one bookmark per item, titled "R### title".
    # `page merge` titles each bookmark with the source file name, so each input is first copied to
    # work/package/<seq> <R###> <title>.pdf. (`bim pdf bookmark import` would allow tier parents, but it
    # failed on 2026-12-01 -- even an unmodified bookmark.export round-trip -- reported via bim feedback.)
    def safe(s):
        return "".join(c if c.isalnum() or c in " -.,()#" else "-" for c in s)[:80].strip()
    paged = [(r, p) for r, p in items if p]
    inputs = [os.path.join(work, "000 Index.pdf")]
    shutil.copyfile(idx_pdf, inputs[0])
    page = 1 + page_count(idx_pdf)
    for n, (r, p) in enumerate(paged, start=1):
        dst = os.path.join(work, f"{n:03d} {r['id']} {safe(r['title'])}.pdf")
        shutil.copyfile(p, dst)
        inputs.append(dst)
        page += page_count(p)
    step = os.path.join(work, "merged.pdf")
    if len(inputs) > 1:
        bim("page", "merge", json.dumps(inputs), "--out", step)
    else:
        shutil.copyfile(idx_pdf, step)

    # 6. attach the manifest; 7. stamp
    att = os.path.join(work, "att.pdf")
    bim("attach", "add", step, os.path.join(root, std["layout"]["reference_root"], "manifest.csv"), "--out", att)
    if a.internal:
        bim("stamp", "add", att, "--text", pkg["internal_stamp"], "--out", out)
    else:
        shutil.copyfile(att, out)
    if not a.keep_work:
        for fn in os.listdir(work):
            os.remove(os.path.join(work, fn))
    print(json.dumps({"out": out.replace("\\", "/"), "items": len(items), "paginated": len(paged),
                      "pages": page - 1, "skipped": len(unreadable), "internal": a.internal, "excluded_internal": 0 if a.internal else len(excluded)}))


if __name__ == "__main__":
    main()
