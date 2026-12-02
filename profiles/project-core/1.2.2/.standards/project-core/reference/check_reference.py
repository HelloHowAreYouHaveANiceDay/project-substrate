#!/usr/bin/env python3
"""check_reference.py -- validate a project's reference/ folder against the reference standard.

Stdlib only. Usage:
  python check_reference.py <project-root> [--standard FILE] [--fill-hashes] [--json]
                            [--fix-cells [--write]] [--suggest-issuers]

Checks (each finding has a code; errors fail the run, exit 1):
  name        file names match <yyyy-mm-dd>_<issuer>_<doc-type>_<short>.<ext>, known issuer and doc type
  area        files sit in a known area folder; the manifest kind fits that area
  derived     no derived files (scripts, previews, crops, text extractions, model files) under reference/
  unlisted    every file under reference/ has a manifest row (companions share the stem of a listed file)
  manifest    columns, unique ids, enums, dates, required cells per status
  missing     manifest local_path does not exist
  hash        sha256 of the file differs from the manifest (originals are immutable)
  dup         two active rows with the same sha256 (mark one status=duplicate, duplicate_of=R###)
  terms       internal-only issuers (esri, google, ...) carry an internal term; imagery has terms set
  scratch     a source or path points into a scratch/temp dir (scratch never holds the only copy)

--fill-hashes writes sha256/bytes into rows whose sha256 cell is EMPTY (intake). It never overwrites a hash.
--fix-cells rewrites a row's date/issuer/doc_type cells from its file name (dry run: lists the changes; add --write to apply).
--suggest-issuers lists issuer ids used in file names (and manifest cells) that the standard does not know, as a
  ready-to-paste block for reference/standard.json. It does not change any file.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_STANDARD = os.path.join(HERE, "reference-standard.json")
COLUMNS = ["id", "title", "date", "issuer", "doc_type", "kind", "source_url", "retrieved", "local_path",
           "sha256", "bytes", "terms", "tier", "supports", "status", "duplicate_of", "notes"]
REQUIRED_COLUMNS = ["id", "title", "date", "issuer", "doc_type", "kind", "source_url", "retrieved",
                    "local_path", "sha256", "terms", "tier", "supports", "status"]


# ---------- standard: firm default, overridden by project (a standard is data) ----------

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
        raise SystemExit("standard extends cycle: " + " -> ".join(seen + [path]))
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    parents = spec.pop("extends", None)
    if parents is None:
        return spec, [path]
    if isinstance(parents, str):
        parents = [parents]
    merged, chain = {}, []
    for p in parents:  # earlier parents lose to later ones; the file itself wins over all
        if p == "@firm":
            p = DEFAULT_STANDARD
        elif not os.path.isabs(p):
            p = os.path.join(os.path.dirname(path), p)
        base, sub = load_standard(p, seen + [path])
        merged, chain = merge(merged, base), chain + sub
    return merge(merged, spec), chain + [path]


def resolve_standard(root, explicit):
    if explicit:
        return load_standard(explicit)
    proj = os.path.join(root, "reference", "standard.json")
    if os.path.exists(proj):
        with open(proj, encoding="utf-8") as f:
            has_extends = "extends" in json.load(f)
        if has_extends:
            return load_standard(proj)
        firm, chain = load_standard(DEFAULT_STANDARD)
        with open(proj, encoding="utf-8") as f:
            return merge(firm, json.load(f)), chain + [os.path.abspath(proj)]
    return load_standard(DEFAULT_STANDARD)


# ---------- helpers ----------

def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm(p):
    return p.replace("\\", "/")


def valid_date(s, allow_zero=True):
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s or "")
    if not m:
        return False
    y, mo, d = (int(x) for x in m.groups())
    if allow_zero and mo == 0:
        return d == 0
    return 1 <= mo <= 12 and 0 <= d <= 31 and (allow_zero or d >= 1)


class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, code, where, msg):
        self.errors.append({"code": code, "where": where, "msg": msg})

    def warn(self, code, where, msg):
        self.warnings.append({"code": code, "where": where, "msg": msg})


def stem_of(name, companions):
    low = name.lower()
    for ext in sorted(companions, key=len, reverse=True):
        if low.endswith(ext):
            return name[: -len(ext)], ext
    return None, None


# ---------- checks ----------

def walk_reference(root, std, rep):
    ref_root = os.path.join(root, std["layout"]["reference_root"])
    if not os.path.isdir(ref_root):
        rep.err("area", std["layout"]["reference_root"], "reference root missing")
        return []
    areas = set(std["layout"]["areas"])
    allowed_root = set(std["layout"]["allowed_root_files"])
    derived = std["derived"]
    files = []
    for dirpath, dirnames, filenames in os.walk(ref_root):
        rel_dir = norm(os.path.relpath(dirpath, root))
        for d in list(dirnames):
            if d in derived["dirs"]:
                rep.err("derived", f"{rel_dir}/{d}/", "derived/tooling directory under reference/")
                dirnames.remove(d)
        for fn in filenames:
            rel = f"{rel_dir}/{fn}"
            parts = rel.split("/")
            if len(parts) == 2:
                if fn not in allowed_root:
                    rep.err("area", rel, "file directly under reference/; put it in an area folder")
                continue
            if parts[1] not in areas:
                rep.err("area", rel, f"unknown area '{parts[1]}' (allowed: {', '.join(sorted(areas))})")
            if fn == ".gitkeep":
                continue
            files.append(rel)
    return files


def check_names(files, std, rep):
    pat = re.compile(std["naming"]["pattern"])
    maxlen = std["naming"].get("max_length", 200)
    issuers, types = std["issuers"], std["doc_types"]
    companions = std["naming"].get("companion_ext", [])
    derived = std["derived"]
    bases = {f for f in files}
    for rel in files:
        fn = rel.rsplit("/", 1)[1]
        low = fn.lower()
        ext = os.path.splitext(low)[1]
        # derived detection first: a derived file is wrong wherever it is named well
        if ext in derived["ext"]:
            rep.err("derived", rel, f"derived/tooling extension {ext} under reference/; move to work/ or model/")
        for mk in derived["name_markers"]:
            if mk in low:
                rep.err("derived", rel, f"name marker '{mk}' suggests a derived file; move to work/")
                break
        if ext == ".txt":
            stem = rel[: -4]
            if any(stem + e in bases for e in (".pdf", ".html", ".htm", ".bin")):
                rep.err("derived", rel, "text extraction of a sibling original; move to work/extract/")
        if len(fn) > maxlen:
            rep.err("name", rel, f"name longer than {maxlen}")
        m = pat.match(fn)
        if not m:
            rep.err("name", rel, "does not match <yyyy-mm-dd>_<issuer>_<doc-type>_<short>.<ext> (lowercase kebab)")
            continue
        if not valid_date(m["date"]):
            rep.err("name", rel, f"bad date {m['date']}")
        if m["issuer"] not in issuers:
            rep.err("name", rel, f"unknown issuer '{m['issuer']}' (add it to the project standard.json issuers)")
        if m["doctype"] not in types:
            rep.err("name", rel, f"unknown doc type '{m['doctype']}' (allowed: {', '.join(sorted(types))})")


def read_manifest(root, std, rep):
    path = os.path.join(root, std["layout"]["reference_root"], "manifest.csv")
    if not os.path.exists(path):
        rep.err("manifest", "reference/manifest.csv", "manifest missing")
        return [], []
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        header = rd.fieldnames or []
        rows = list(rd)
    for c in REQUIRED_COLUMNS:
        if c not in header:
            rep.err("manifest", "manifest.csv", f"missing column '{c}'")
    for c in header:
        if c not in COLUMNS:
            rep.warn("manifest", "manifest.csv", f"extra column '{c}' (not in the schema)")
    return rows, header


def check_manifest(root, rows, files, std, rep, fill):
    seen_ids, by_hash, listed = {}, {}, set()
    idpat = re.compile(r"^R\d{3,}[a-z]?$")
    scratch = [s.lower() for s in std.get("scratch_patterns", [])]
    area_kinds = std.get("area_kinds", {})
    changed = False
    for i, r in enumerate(rows, start=2):
        rid = (r.get("id") or "").strip()
        where = f"manifest.csv:{i} {rid}"
        if not idpat.match(rid):
            rep.err("manifest", where, "id must be R### (3+ digits, optional letter suffix)")
        elif rid in seen_ids:
            rep.err("manifest", where, f"duplicate id (also line {seen_ids[rid]})")
        seen_ids[rid] = i
        status = r.get("status", "")
        if status not in std["status"]:
            rep.err("manifest", where, f"status '{status}' not in {sorted(std['status'])}")
        for col, enum in (("issuer", std["issuers"]), ("doc_type", std["doc_types"]),
                          ("terms", std["terms"]), ("tier", std["tiers"])):
            if r.get(col, "") not in enum:
                allowed = f" (allowed: {', '.join(sorted(enum))})" if col == "doc_type" else ""
                rep.err("manifest", where, f"{col} '{r.get(col, '')}' not in the standard{allowed}")
        if r.get("kind", "") not in std["kinds"]:
            rep.err("manifest", where, f"kind '{r.get('kind', '')}' not in {std['kinds']}")
        if not (r.get("title") or "").strip():
            rep.err("manifest", where, "title empty")
        if not valid_date(r.get("date", "")):
            rep.err("manifest", where, f"bad date '{r.get('date', '')}'")
        if not (r.get("supports") or "").strip():
            rep.err("manifest", where, "supports empty (use '-' if nothing yet)")
        src = (r.get("source_url") or "").strip()
        if not src:
            rep.err("manifest", where, "source_url empty")
        if status != "requested" and not valid_date(r.get("retrieved", ""), allow_zero=False):
            rep.err("manifest", where, "retrieved date missing or invalid")
        if status == "duplicate" and not idpat.match(r.get("duplicate_of") or ""):
            rep.err("manifest", where, "status=duplicate needs duplicate_of=R###")
        lp = norm((r.get("local_path") or "").strip())
        for s in scratch:
            if s in ("/" + lp.lower()) or s in src.lower().replace("\\", "/") or s in lp.lower():
                rep.err("scratch", where, f"points into a scratch dir ({s}); copy the original into reference/")
        # terms: internal-only issuers and imagery
        if r.get("issuer") in std.get("internal_only_issuers", []) and r.get("terms") not in std.get("internal_terms", []):
            rep.err("terms", where, f"issuer {r.get('issuer')} is internal-only; terms must be one of {std['internal_terms']}")
        if r.get("kind") in ("imagery", "photo") and r.get("terms") in ("", "unknown"):
            rep.warn("terms", where, "imagery terms unknown: treated as internal-only until set")
        if not lp:
            if status in std.get("file_required_status", []):
                rep.err("missing", where, f"status {status} needs a local_path")
            continue
        if not lp.startswith(std["layout"]["reference_root"] + "/"):
            rep.err("area", where, f"local_path {lp} is outside reference/")
            continue
        listed.add(lp)
        area = lp.split("/")[1] if lp.count("/") >= 2 else ""
        if area in area_kinds and r.get("kind") and r.get("kind") not in area_kinds[area]:
            rep.err("area", where, f"kind {r.get('kind')} does not belong in {area}/ (allowed {area_kinds[area]})")
        full = os.path.join(root, lp)
        if not os.path.isfile(full):
            if status in std.get("file_required_status", []):
                rep.err("missing", where, f"{lp} does not exist")
            continue
        fn = lp.rsplit("/", 1)[1]
        m = re.match(std["naming"]["pattern"], fn)
        if m and (m["issuer"] != r.get("issuer") or m["doctype"] != r.get("doc_type") or m["date"] != r.get("date")):
            rep.err("manifest", where, "date/issuer/doc_type cells disagree with the file name")
        h = sha256_of(full)
        if not r.get("sha256"):
            if fill:
                r["sha256"], r["bytes"] = h, str(os.path.getsize(full))
                changed = True
            else:
                rep.err("hash", where, "sha256 empty (run --fill-hashes at intake)")
        elif r["sha256"] != h:
            rep.err("hash", where, "sha256 mismatch: the original changed. Originals are immutable; restore it or add a new row")
        if status == "active":
            if h in by_hash:
                rep.err("dup", where, f"same bytes as {by_hash[h]}; mark one status=duplicate")
            by_hash.setdefault(h, rid)
    companions = std["naming"].get("companion_ext", [])
    for rel in files:
        if rel in listed:
            continue
        stem, ext = stem_of(rel, companions)
        if stem and any(x.startswith(stem + ".") for x in listed):
            continue
        rep.err("unlisted", rel, "file has no manifest row")
    return changed


def fix_cells(root, std, rows):
    """Set date/issuer/doc_type of each row from its file name. Returns [(row id, column, old, new)]."""
    pat = re.compile(std["naming"]["pattern"])
    changes = []
    for r in rows:
        lp = norm((r.get("local_path") or "").strip())
        if not lp:
            continue
        m = pat.match(lp.rsplit("/", 1)[-1])
        if not m:
            continue
        for col, grp in (("date", "date"), ("issuer", "issuer"), ("doc_type", "doctype")):
            if r.get(col, "") != m[grp]:
                changes.append((r.get("id", ""), col, r.get(col, ""), m[grp]))
                r[col] = m[grp]
    return changes


def suggest_issuers(files, rows, std):
    """Issuer ids found in names (and manifest cells) that the standard does not know, sorted."""
    pat = re.compile(std["naming"]["pattern"])
    found = set()
    for rel in files:
        m = pat.match(rel.rsplit("/", 1)[-1])
        if m:
            found.add(m["issuer"])
    for r in rows:
        if r.get("issuer"):
            found.add(r["issuer"])
    return sorted(i for i in found if i not in std["issuers"])


def write_manifest(root, std, rows, header):
    cols = header if all(c in header for c in REQUIRED_COLUMNS) else COLUMNS
    if "bytes" not in cols:
        cols = cols + ["bytes"]
    path = os.path.join(root, std["layout"]["reference_root"], "manifest.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", help="project root (the folder that holds reference/)")
    ap.add_argument("--standard", help="standard JSON (default: <root>/reference/standard.json over the firm default)")
    ap.add_argument("--fill-hashes", action="store_true", help="fill EMPTY sha256/bytes cells at intake")
    ap.add_argument("--fix-cells", action="store_true",
                    help="rewrite date/issuer/doc_type cells from the file name (dry run unless --write)")
    ap.add_argument("--write", action="store_true", help="with --fix-cells: apply the changes to manifest.csv")
    ap.add_argument("--suggest-issuers", action="store_true",
                    help="list issuer ids in names that the standard does not know, as a paste-ready block")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    a = ap.parse_args(argv)
    if a.write and not a.fix_cells:
        ap.error("--write only goes with --fix-cells")
    root = os.path.abspath(a.root)
    std, chain = resolve_standard(root, a.standard)
    rep = Report()
    files = walk_reference(root, std, rep)
    check_names(files, std, rep)
    rows, header = read_manifest(root, std, rep)
    fixes, suggested = [], []
    if a.fix_cells:
        fixes = fix_cells(root, std, rows)
        if fixes and a.write:
            write_manifest(root, std, rows, header)
    if a.suggest_issuers:
        suggested = suggest_issuers(files, rows, std)
    if rows or header:
        if check_manifest(root, rows, files, std, rep, a.fill_hashes):
            write_manifest(root, std, rows, header)
    result = {"ok": not rep.errors, "root": norm(root), "standard_chain": [norm(c) for c in chain],
              "files": len(files), "rows": len(rows),
              "errors": rep.errors, "warnings": rep.warnings}
    if a.fix_cells:
        result["fix_cells"] = {"written": bool(a.write), "changes": [
            {"id": i, "column": c, "old": o, "new": n} for i, c, o, n in fixes]}
    if a.suggest_issuers:
        result["suggested_issuers"] = suggested
    if a.json:
        print(json.dumps(result, indent=2))
    else:
        for i, c, o, n in fixes:
            print(f"{'fixed' if a.write else 'would fix'} {i}: {c} '{o}' -> '{n}'")
        if fixes and not a.write:
            print("(dry run: add --write to apply)")
        if a.suggest_issuers:
            if suggested:
                print("# unknown issuers: paste into reference/standard.json and describe each")
                print(json.dumps({"issuers": {i: "TODO describe" for i in suggested}}, indent=2))
            else:
                print("# no unknown issuers")
        for e in rep.errors:
            print(f"ERROR {e['code']:9} {e['where']}: {e['msg']}")
        for w in rep.warnings:
            print(f"warn  {w['code']:9} {w['where']}: {w['msg']}")
        print(f"{'OK' if result['ok'] else 'FAIL'}: {len(files)} files, {len(rows)} rows, "
              f"{len(rep.errors)} errors, {len(rep.warnings)} warnings")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
