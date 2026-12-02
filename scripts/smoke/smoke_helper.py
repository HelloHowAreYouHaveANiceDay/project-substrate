"""Smoke helper. `set-standard <standard.json>` writes the three-sheet set; `sheets <layout.json>` prints the fill_sheet args."""
import json
import sys

SHEETS = [("G-000", "Cover"), ("C-100", "Site plan"), ("A-201", "Existing plan")]

if sys.argv[1] == "set-standard":
    f = sys.argv[2]
    d = json.load(open(f))
    d["sheet"]["set"] = [{"number": n, "name": nm} for n, nm in SHEETS]
    open(f, "w", newline="\n").write(json.dumps(d, indent=2) + "\n")
elif sys.argv[1] == "sheets":
    mk = lambda n, nm: {"number": n, "name": nm, "project": "Smoke project", "site": "1 Example Parkway (fictional)",
                        "status": "ISSUE 0 - SMOKE", "data": ["Parcel: SAMPLE-001", "Source: synthetic smoke data"],
                        "date": "2026-01-01", "scale": "1\" = 40'-0\""}
    print(json.dumps({"layout": sys.argv[2], "sheets": [mk(n, nm) for n, nm in SHEETS]}))
elif sys.argv[1] == "bookmark-labels":
    # bookmark-labels <bookmark list json> <out labels json>: one label per page = the sheet number at the start of the bookmark title
    bms = json.load(open(sys.argv[2], encoding="utf-8"))
    pages = {b["page"]: b["title"].split()[0] for b in bms}
    json.dump([pages[p] for p in sorted(pages)], open(sys.argv[3], "w", newline="\n"))
elif sys.argv[1] == "assert-reply":
    # assert-reply <reply file> <ok|noop>: the last JSON line's result (a JSON string or an object) has ok true;
    # `noop` also needs changed == [] (an idempotent second apply)
    last = [ln for ln in open(sys.argv[2], encoding="utf-8") if ln.strip().startswith("{")][-1]
    res = json.loads(last).get("result")
    res = json.loads(res) if isinstance(res, str) else res
    bad = res.get("ok") is not True or (sys.argv[3] == "noop" and res.get("changed") != [])
    print(("FAIL " if bad else "ok ") + json.dumps({k: res.get(k) for k in ("ok", "changed", "refused", "drift", "blocked")})[:600])
    sys.exit(1 if bad else 0)
elif sys.argv[1] == "inventory-diff":
    # inventory-diff <inventory last.json> <title-texts last.json> <check last.json> <fixture> [--write]
    # The fixture is the inventory of a fresh project from the rebuilt .rte plus the static-text results. Without --write the
    # run is diffed against it (exit 1 on a difference); --write rewrites it (after a deliberate .rte rebuild).
    load = lambda p: json.load(open(p, encoding="utf-8"))["result"]
    inv, tt, ck = load(sys.argv[2]), load(sys.argv[3]), load(sys.argv[4])
    inv = {k: v for k, v in inv.items() if k not in ("counts", "levels", "phases")}
    inv["static_text_drift"] = len([d for d in ck.get("drift", []) if d.get("item") == "static-text-drift"])
    inv["title_block_texts_with"] = [t for t in tt["texts"] if "drawings" in t.lower() or "lidar" in t.lower()]
    fixture = sys.argv[5]
    if "--write" in sys.argv[6:]:
        open(fixture, "w", newline="\n").write(json.dumps(inv, indent=1, sort_keys=True) + "\n")
        print("inventory-diff: fixture written", fixture)
    else:
        want = json.load(open(fixture, encoding="utf-8"))
        bad = {k: {"fixture": want.get(k), "run": inv.get(k)} for k in sorted(set(want) | set(inv)) if want.get(k) != inv.get(k)}
        print("check: inventory matches the fixture ->", not bad)
        if bad:
            print(json.dumps(bad, indent=1)[:3000])
            sys.exit(1)
else:
    sys.exit("usage: smoke_helper.py set-standard <standard.json> | sheets <layout.json> | assert-reply <file> <ok|noop> | inventory-diff ...")
