#!/usr/bin/env python3
"""check_standard.py -- validate an ec-model project's standard.json (offline, no Revit).

  uv run --no-project python .standards/ec-model/export/check_standard.py model/standards/standard.json [--root .] [--final] [--json]

What it checks:
  1. the standard merges (extends chain: firm < client < project) and validates against schema/standard.schema.json
     (which extends project-core's base schema);
  2. the profile pin: `profile` equals ec-model@<version in .standards/ec-model/check.json> (E1);
  3. check.json `requires` (project-core@^1) is satisfied by the vendored profiles;
  4. the layout (ansi-b, arch-d, or a project path) validates, its geometry fits the sheet, and sheet.size_in matches it;
  5. sheet.set: no duplicates, group order follows sheet.set_order; entries marked planned (P1-1) are warnings,
     errors under --final.

Prints one JSON object (ok, standard_chain, errors, warnings). Exit 0 when clean, 1 on any error. Stdlib only.
"""
import argparse
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROFILE_DIR = os.path.abspath(os.path.join(HERE, ".."))  # .../.standards/ec-model (or the src working copy)
SCHEMA_ID_CORE = "project-substrate/project-core/schema/"


# ---------- merge (same rules as project-core's reference tool) ----------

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


def load_standard(path, seen=None):
    seen = seen or []
    path = os.path.abspath(path)
    if path in seen:
        raise ValueError("standard extends cycle: " + " -> ".join(seen + [path]))
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    parents = spec.pop("extends", None)
    if parents is None:
        return spec, [path]
    if isinstance(parents, str):
        parents = [parents]
    merged, chain = {}, []
    for p in parents:  # earlier parents lose to later ones; the file itself wins over all
        if not os.path.isabs(p):
            p = os.path.join(os.path.dirname(path), p)
        base, sub = load_standard(p, seen + [path])
        merged, chain = merge(merged, base), chain + sub
    return merge(merged, spec), chain + [path]


# ---------- a small JSON-schema validator (the subset the schemas use) ----------

def core_schema_dir():
    for cand in (os.path.join(PROFILE_DIR, "..", "project-core", "schema"),  # vendored: .standards/project-core
                 os.path.join(PROFILE_DIR, "..", "..", "..", "project-core", ".standards", "project-core", "schema")):  # src/profiles
        cand = os.path.abspath(cand)
        if os.path.isdir(cand):
            return cand
    return None


def resolve_ref(ref):
    if ref.startswith(SCHEMA_ID_CORE):
        d = core_schema_dir()
        if d is None:
            raise ValueError("project-core is not vendored (needed for %s)" % ref)
        with open(os.path.join(d, ref[len(SCHEMA_ID_CORE):]), encoding="utf-8") as f:
            return json.load(f)
    raise ValueError("unsupported $ref %r" % ref)


TYPES = {"string": str, "boolean": bool, "array": list, "object": dict, "null": type(None)}


def is_type(v, t):
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    return isinstance(v, TYPES[t])


def validate(v, schema, where="$"):
    errs = []
    if "$ref" in schema:
        errs += validate(v, resolve_ref(schema["$ref"]), where)
    for sub in schema.get("allOf", []):
        errs += validate(v, sub, where)
    t = schema.get("type")
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        if not any(is_type(v, x) for x in ts):
            return errs + ["%s: expected %s, got %s" % (where, "|".join(ts), type(v).__name__)]
    if "enum" in schema and v not in schema["enum"]:
        errs.append("%s: %r not in %s" % (where, v, schema["enum"]))
    if isinstance(v, str):
        if "pattern" in schema and not re.search(schema["pattern"], v):
            errs.append("%s: %r does not match %s" % (where, v, schema["pattern"]))
        if "minLength" in schema and len(v) < schema["minLength"]:
            errs.append("%s: shorter than %d" % (where, schema["minLength"]))
    if isinstance(v, (int, float)) and not isinstance(v, bool) and "minimum" in schema and v < schema["minimum"]:
        errs.append("%s: %s < minimum %s" % (where, v, schema["minimum"]))
    if isinstance(v, list):
        if "minItems" in schema and len(v) < schema["minItems"]:
            errs.append("%s: fewer than %d items" % (where, schema["minItems"]))
        if "maxItems" in schema and len(v) > schema["maxItems"]:
            errs.append("%s: more than %d items" % (where, schema["maxItems"]))
        if "items" in schema:
            for i, x in enumerate(v):
                errs += validate(x, schema["items"], "%s[%d]" % (where, i))
    if isinstance(v, dict):
        for k in schema.get("required", []):
            if k not in v:
                errs.append("%s: missing required %r" % (where, k))
        for k, sub in schema.get("properties", {}).items():
            if k in v:
                errs += validate(v[k], sub, "%s.%s" % (where, k))
    return errs


# ---------- checks ----------

def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def border(layout):
    b = layout["border_in"]
    return list(b) if isinstance(b, list) else [b, b, b, b]  # left, top, right, bottom


def check_layout(layout):
    """Geometry: the frame fits the sheet, the strip sits inside it, rows are ordered and inside the strip."""
    errs = []
    w, h = layout["sheet"]["size_in"]
    bl, bt, br, bb = border(layout)
    s = layout["strip"]
    if not (bl < s["x0"] < s["x1"] <= w - br):
        errs.append("layout: strip x0/x1 must sit inside the border (x0 %s, x1 %s, border %s)" % (s["x0"], s["x1"], [bl, bt, br, bb]))
    ids = set()
    for r in layout["rows"]:
        if r["id"] in ids:
            errs.append("layout: duplicate row %r" % r["id"])
        ids.add(r["id"])
        if not (bb - 1e-9 <= r["y0"] < r["y1"] <= h - bt + 1e-9):
            errs.append("layout: row %r y0/y1 must sit inside the border" % r["id"])
        if "split" in r and not (s["x0"] < r["split"] < s["x1"]):
            errs.append("layout: row %r split must sit inside the strip" % r["id"])
    for name, fd in layout["fields"].items():
        if fd.get("row") not in ids:
            errs.append("layout: field %r names unknown row %r" % (name, fd.get("row")))
        if fd.get("style") not in layout["styles"]:
            errs.append("layout: field %r names unknown style %r" % (name, fd.get("style")))
    for st in layout["static"]:
        if st["row"] not in ids:
            errs.append("layout: static text names unknown row %r" % st["row"])
        if st["style"] not in layout["styles"]:
            errs.append("layout: static text names unknown style %r" % st["style"])
    return errs


def find_layout(root, name):
    if name in ("ansi-b", "arch-d"):
        return os.path.join(PROFILE_DIR, "sheet", "layout-%s.json" % name)
    return name if os.path.isabs(name) else os.path.join(root, name)


def set_entry(e):
    if isinstance(e, str):
        return e, False
    n = str(e.get("number", ""))
    if ":" in str(e.get("name", "")):
        n = n + " " + str(e["name"])  # surfaces the bad name in the ':' check
    return n, bool(e.get("planned"))


def group_of(number):
    m = re.match(r"^([A-Za-z]+)", number)
    return m.group(1).upper() if m else number


def check_set(std, final):
    errs, warns = [], []
    entries = [set_entry(e) for e in std.get("sheet", {}).get("set", [])]
    seen = set()
    for n, planned in entries:
        if ":" in n:
            errs.append("sheet.set: %r contains ':' (Revit rejects it in sheet names and numbers)" % n)
        if not n:
            errs.append("sheet.set: entry without a number")
        if n in seen:
            errs.append("sheet.set: duplicate sheet %s" % n)
        seen.add(n)
        if planned:
            (errs if final else warns).append("sheet.set: %s is planned (does not exist yet)%s" % (n, "; --final needs it built" if final else ""))
    order = [o.upper() for o in std.get("sheet", {}).get("set_order", [])]
    rank = {o: i for i, o in enumerate(order)}
    last = -1
    for n, _ in entries:
        g = group_of(n)
        if g not in rank:
            warns.append("sheet.set: %s has a group (%s) outside set_order %s" % (n, g, order))
            continue
        if rank[g] < last:
            errs.append("sheet.set: %s is out of order (set_order is %s)" % (n, "/".join(order)))
        last = max(last, rank[g])
    return errs, warns


def check_disclaimer(std, root):
    """sheet.disclaimer_sources feeds the title block note. Claiming 'drawings' needs a drawing in the reference manifest."""
    src = std.get("sheet", {}).get("disclaimer_sources", "")
    if not isinstance(src, str) or "drawing" not in src.lower():
        return []
    manifest = os.path.join(root, "reference", "manifest.csv")
    try:
        with open(manifest, encoding="utf-8", newline="") as f:
            has = any((r.get("doc_type") or "").strip() == "drawing" for r in csv.DictReader(f))
    except OSError:
        has = False
    if has:
        return []
    return ["sheet.disclaimer_sources says %r but reference/manifest.csv has no doc_type=drawing row; the sheet note would claim drawings that were not used" % src]


def semver_caret_ok(have, want):
    m = re.match(r"^\^(\d+)", want)
    return bool(m) and have.split(".")[0] == m.group(1)


def check_requires(root, lock):
    errs = []
    for req in lock.get("requires", []):
        name, _, rng = req.partition("@")
        core = os.path.join(root, ".standards", name, "check.json")
        if not os.path.isfile(core):
            core_src = core_schema_dir()
            if core_src is not None and name == "project-core":
                continue  # working copy: project-core sits next to this profile in src/profiles
            errs.append("requires %s: profile is not vendored (.standards/%s)" % (req, name))
            continue
        ver = read_json(core).get("version", "")
        if not semver_caret_ok(ver, rng):
            errs.append("requires %s: vendored %s is %s" % (req, name, ver))
    return errs


def run(path, root, final):
    errs, warns, chain = [], [], []
    std = {}
    try:
        std, chain = load_standard(path)
    except (OSError, ValueError) as e:
        return {"ok": False, "standard_chain": [], "errors": ["standard: %s" % e], "warnings": []}
    try:
        errs += validate(std, read_json(os.path.join(PROFILE_DIR, "schema", "standard.schema.json")), "standard")
    except ValueError as e:
        errs.append("schema: %s" % e)
    lock = read_json(os.path.join(PROFILE_DIR, "check.json"))
    want = "ec-model@%s" % lock.get("version", "0.0.0")
    if std.get("profile") != want:
        errs.append("E1 profile pin: standard says %r but the vendored profile is %s" % (std.get("profile"), want))
    errs += check_requires(root, lock)
    lp = find_layout(root, std.get("layout", ""))
    if not os.path.isfile(lp):
        errs.append("layout: %r not found" % std.get("layout"))
    else:
        layout = read_json(lp)
        le = validate(layout, read_json(os.path.join(PROFILE_DIR, "schema", "layout.schema.json")), "layout")
        errs += le
        if not le:
            errs += check_layout(layout)
            if std.get("sheet", {}).get("size_in") != layout["sheet"]["size_in"]:
                errs.append("sheet.size_in %s does not match layout %s %s" % (std.get("sheet", {}).get("size_in"), std.get("layout"), layout["sheet"]["size_in"]))
    e2, w2 = check_set(std, final)
    errs += e2
    warns += w2
    warns += check_disclaimer(std, root)
    return {"ok": not errs, "standard_chain": [c.replace("\\", "/") for c in chain], "errors": errs, "warnings": warns}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("standard")
    ap.add_argument("--root", default=".")
    ap.add_argument("--final", action="store_true", help="planned sheets are errors")
    ap.add_argument("--json", action="store_true", help="(default output is JSON; kept for symmetry)")
    a = ap.parse_args(argv)
    res = run(a.standard, os.path.abspath(a.root), a.final)
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
