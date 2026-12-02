#!/usr/bin/env python3
"""check_project.py -- validate project.json (PC6) and the top-level tree (PC1).

Stdlib only. Usage: python check_project.py <project-root> [--json]
Exit 0 when clean, 1 on any error. A project with no project.json yet is an error.
"""
import argparse
import json
import os
import re
import sys

TOP = ["reference", "work", "model", "issued"]
AREAS = ["docs", "measured", "imagery", "records", "field", "web"]
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
ABS_RE = re.compile(r"^([A-Za-z]:|[\\/]|~)")


def check(root):
    errs = []
    pj = os.path.join(root, "project.json")
    if not os.path.isfile(pj):
        return ["project.json: missing"]
    try:
        with open(pj, encoding="utf-8") as f:
            data = json.load(f)
    except ValueError as e:
        return ["project.json: not valid JSON (%s)" % e]
    if not isinstance(data, dict):
        return ["project.json: top level must be an object"]
    name = data.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        errs.append("project.json: name must match %s" % NAME_RE.pattern)
    for key in ("model", "standard"):
        val = data.get(key)
        if val is None:
            continue
        if not isinstance(val, str) or not val:
            errs.append("project.json: %s must be a non-empty string" % key)
        elif ABS_RE.match(val) or ".." in val.replace("\\", "/").split("/"):
            errs.append("project.json: %s must be relative to the project dir and stay inside it (got %r)" % (key, val))
    sub = data.get("substrate")
    if sub is not None:
        profs = sub.get("profiles") if isinstance(sub, dict) else None
        if not isinstance(profs, list) or not all(isinstance(p, str) and re.match(r"^[a-z0-9-]+@\d+\.\d+\.\d+$", p) for p in profs):
            errs.append("project.json: substrate.profiles must be a list of <profile>@<x.y.z>")
    for d in TOP:
        if not os.path.isdir(os.path.join(root, d)):
            errs.append("tree: missing %s/ (PC1)" % d)
    for a in AREAS:
        if os.path.isdir(os.path.join(root, "reference")) and not os.path.isdir(os.path.join(root, "reference", a)):
            errs.append("tree: missing reference/%s/ (PC1)" % a)
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    errs = check(os.path.abspath(a.root))
    if a.json:
        print(json.dumps({"ok": not errs, "errors": errs}))
    else:
        for e in errs:
            print("ERROR " + e)
        print("%s: project.json and tree, %d errors" % ("OK" if not errs else "FAIL", len(errs)))
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
