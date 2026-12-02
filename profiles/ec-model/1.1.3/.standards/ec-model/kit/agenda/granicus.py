#!/usr/bin/env python3
"""granicus.py -- list and fetch public meeting agendas from a Granicus "publisher" page.

A reference crawler until `bim site agenda` exists. Stdlib only.

  python granicus.py --file listing.html [--body "Board of Supervisors"] [--from 2022-06-01] [--to 2024-12-31] [--json]
  python granicus.py --url https://<host>.granicus.com/ViewPublisher.php?view_id=1 --base https://<host>.granicus.com \
      --view-id 1 [--download out_dir]

`parse_listing(html)` is pure and tested against a synthetic fixture. A row is any <tr>/<div> chunk holding a
`clip_id=<n>` link; the date is the first "Mon d, yyyy" in the chunk; the title is the first cell text. Network use is
polite: one request at a time, a User-Agent that names the tool, a pause between downloads. Respect the host's terms.
"""
import argparse
import datetime as dt
import html as htmllib
import json
import os
import re
import sys
import time
import urllib.request

UA = "project-substrate-agenda/1 (+https://github.com/HelloHowAreYouHaveANiceDay/project-substrate)"
CLIP_RE = re.compile(r"clip_id=(\d+)", re.I)
DATE_RE = re.compile(r"\b([A-Z][a-z]{2,8})\.? (\d{1,2}), (\d{4})\b")
ROW_SPLIT = re.compile(r"(?=<tr\b|<div class=\"(?:listingRow|row)\")", re.I)
HREF_RE = re.compile(r"""href=["']([^"']+)["']""", re.I)
TAG_RE = re.compile(r"<[^>]+>")
MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def text_of(chunk):
    return re.sub(r"\s+", " ", htmllib.unescape(TAG_RE.sub(" ", chunk))).strip()


def parse_date(s):
    m = DATE_RE.search(s)
    if not m or m.group(1)[:3] not in MONTHS:
        return None
    return dt.date(int(m.group(3)), MONTHS[m.group(1)[:3]], int(m.group(2))).isoformat()


def parse_listing(html):
    """Return [{clip_id, title, date, agenda_href, minutes_href}] in page order, one per clip id."""
    out, seen = [], {}
    for chunk in ROW_SPLIT.split(html):
        ids = set(CLIP_RE.findall(chunk))
        if len(ids) != 1:
            continue  # a chunk with no clip, or several clips (a container), is not a row
        cid = ids.pop()
        hrefs = [htmllib.unescape(h) for h in HREF_RE.findall(chunk)]
        agenda = next((h for h in hrefs if "AgendaViewer" in h and cid in h), None)
        minutes = next((h for h in hrefs if "MinutesViewer" in h and cid in h), None)
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", chunk, re.S | re.I)
        title = text_of(cells[0]) if cells else text_of(chunk)
        title = DATE_RE.split(title)[0].strip(" ,-") or title
        row = {"clip_id": cid, "title": title, "date": parse_date(text_of(chunk)), "agenda_href": agenda, "minutes_href": minutes}
        if cid in seen:
            for k, v in row.items():
                if seen[cid].get(k) is None and v is not None:
                    seen[cid][k] = v
            continue
        seen[cid] = row
        out.append(row)
    return out


def agenda_url(base, view_id, clip_id):
    return "%s/AgendaViewer.php?view_id=%s&clip_id=%s" % (base.rstrip("/"), view_id, clip_id)


def select(rows, body=None, date_from=None, date_to=None):
    res = []
    for r in rows:
        if body and body.lower() not in r["title"].lower():
            continue
        if r["date"] is None and (date_from or date_to):
            continue
        if date_from and r["date"] < date_from:
            continue
        if date_to and r["date"] > date_to:
            continue
        res.append(r)
    return sorted(res, key=lambda r: (r["date"] or "", r["clip_id"]))


def fetch(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 -- caller supplies the https url
        return resp.read()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--file")
    src.add_argument("--url")
    ap.add_argument("--base", help="site root, for agenda urls (default: the listing url's origin)")
    ap.add_argument("--view-id", default="1")
    ap.add_argument("--body")
    ap.add_argument("--from", dest="date_from")
    ap.add_argument("--to", dest="date_to")
    ap.add_argument("--download", metavar="DIR", help="save each selected agenda as <date>_<clip>.bin (one request at a time)")
    ap.add_argument("--pause", type=float, default=2.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.file:
        with open(a.file, encoding="utf-8") as f:
            page = f.read()
    else:
        page = fetch(a.url).decode("utf-8", "replace")
    base = a.base or (re.match(r"^(https?://[^/]+)", a.url or "") or [None, ""])[1]
    rows = select(parse_listing(page), a.body, a.date_from, a.date_to)
    for r in rows:
        r["agenda_url"] = agenda_url(base, a.view_id, r["clip_id"]) if base else None
    if a.download:
        os.makedirs(a.download, exist_ok=True)
        for r in rows:
            dest = os.path.join(a.download, "%s_%s.bin" % (r["date"] or "0000-00-00", r["clip_id"]))
            if os.path.exists(dest) and os.path.getsize(dest) > 1000:
                continue
            with open(dest, "wb") as f:
                f.write(fetch(r["agenda_url"]))
            time.sleep(a.pause)
    if a.json:
        print(json.dumps(rows, indent=2))
    else:
        for r in rows:
            print("%s  %-8s %s" % (r["date"] or "          ", r["clip_id"], r["title"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
