#!/usr/bin/env python3
"""novus.py -- list and fetch public meeting agendas from a Novus Agenda "public" page.

A reference crawler until `bim site agenda` exists. Stdlib only.

  python novus.py --file meetings.html [--body "City Council"] [--from 2016-01-01] [--to 2016-12-31] [--json]
  python novus.py --url https://<host>/NovusAgenda/AgendaPublic --download out_dir

`parse_listing(html)` is pure and tested against a synthetic fixture. A row is a <tr> holding a `MeetingID=<n>` link;
the date is the first m/d/yyyy in the row; the title is the first cell text. Network use is polite: one request at a
time, a User-Agent that names the tool, a pause between downloads. Respect the host's terms.
"""
import argparse
import datetime as dt
import html as htmllib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

UA = "project-substrate-agenda/1 (+https://github.com/HelloHowAreYouHaveANiceDay/project-substrate)"
MEETING_RE = re.compile(r"MeetingID=(\d+)", re.I)
DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
HREF_RE = re.compile(r"""href=["']([^"']+)["']""", re.I)
TAG_RE = re.compile(r"<[^>]+>")


def text_of(chunk):
    return re.sub(r"\s+", " ", htmllib.unescape(TAG_RE.sub(" ", chunk))).strip()


def parse_listing(html):
    """Return [{meeting_id, title, date, agenda_href}] in page order, one per meeting id."""
    out, seen = [], set()
    for tr in re.findall(r"<tr\b.*?</tr>", html, re.S | re.I):
        ids = set(MEETING_RE.findall(tr))
        if len(ids) != 1:
            continue
        mid = ids.pop()
        if mid in seen:
            continue
        seen.add(mid)
        hrefs = [htmllib.unescape(h) for h in HREF_RE.findall(tr)]
        agenda = next((h for h in hrefs if "DisplayAgenda" in h or "AgendaPDF" in h), hrefs[0] if hrefs else None)
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)
        m = DATE_RE.search(text_of(tr))
        date = dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat() if m else None
        title = next((text_of(c) for c in cells if text_of(c) and not DATE_RE.fullmatch(text_of(c))), "")
        out.append({"meeting_id": mid, "title": title, "date": date, "agenda_href": agenda})
    return out


def agenda_url(base, row):
    href = row.get("agenda_href")
    return urllib.parse.urljoin(base, href) if href and base else None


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
    return sorted(res, key=lambda r: (r["date"] or "", r["meeting_id"]))


def fetch(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 -- caller supplies the https url
        return resp.read()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--file")
    src.add_argument("--url")
    ap.add_argument("--base", help="url that relative agenda links resolve against (default: --url)")
    ap.add_argument("--body")
    ap.add_argument("--from", dest="date_from")
    ap.add_argument("--to", dest="date_to")
    ap.add_argument("--download", metavar="DIR", help="save each selected agenda as <date>_<id>.bin (one request at a time)")
    ap.add_argument("--pause", type=float, default=2.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.file:
        with open(a.file, encoding="utf-8") as f:
            page = f.read()
    else:
        page = fetch(a.url).decode("utf-8", "replace")
    base = a.base or a.url or ""
    rows = select(parse_listing(page), a.body, a.date_from, a.date_to)
    for r in rows:
        r["agenda_url"] = agenda_url(base, r)
    if a.download:
        os.makedirs(a.download, exist_ok=True)
        for r in rows:
            if not r["agenda_url"]:
                continue
            dest = os.path.join(a.download, "%s_%s.bin" % (r["date"] or "0000-00-00", r["meeting_id"]))
            if os.path.exists(dest) and os.path.getsize(dest) > 1000:
                continue
            with open(dest, "wb") as f:
                f.write(fetch(r["agenda_url"]))
            time.sleep(a.pause)
    if a.json:
        print(json.dumps(rows, indent=2))
    else:
        for r in rows:
            print("%s  %-8s %s" % (r["date"] or "          ", r["meeting_id"], r["title"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
