# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""preflight.py -- check a plan's preconditions by machine instead of by prose.

    uv run kit/preflight.py [--standard model/standards/standard.json] [--root <.standards/ec-model>] [--bim bim]

Reads the `preflight` block of the standard (following `extends`; the nearest block wins) and checks:
  min_versions  {"bim": "0.40.4", "<driver name>": "x.y.z"}   from `bim --version`
  verb_args     [{"verb": "revit export", "arg": "order"}]    from `bim <verb> --help` (JSON; `args[].name`)
  kit_files     ["kit/openings_from_module.cs"]               relative to --root, must exist
  forbidden     [{"file": "kit/x.cs", "string": "OLDAPI"}]    the file must not contain the string
Prints one JSON object {"ok": bool, "missing": [..]} and exits 1 when anything is missing (2 on a usage error).
A card must not hand-check flags: it runs this and reads ok.
--bim may be a command or a JSON list, e.g. '["python","stub.py"]' (tests).
"""
import argparse
import json
import os
import shlex
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def parse_cmd(s):
    s = s.strip()
    if s.startswith("["):
        return list(json.loads(s))
    return s.split() if os.name == "nt" else shlex.split(s)


def vtuple(v):
    out = []
    for part in str(v).lstrip("vV").split("."):
        digits = "".join(c for c in part if c.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out)


def load_block(path, seen=None):
    seen = seen or set()
    path = os.path.abspath(path)
    if path in seen or not os.path.exists(path):
        return None
    seen.add(path)
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if isinstance(d.get("preflight"), dict):
        return d["preflight"]
    ext = d.get("extends")
    if isinstance(ext, str):
        return load_block(os.path.join(os.path.dirname(path), ext), seen)
    return None


def bim_json(cmd, args):
    try:
        p = subprocess.run(cmd + args, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    text = (p.stdout or "").strip()
    try:
        return json.loads(text), None
    except ValueError:
        return None, "no JSON from `" + " ".join(args) + "` (exit " + str(p.returncode) + ")"


def arg_names(doc):
    names = set()
    if isinstance(doc, dict):
        for a in doc.get("args") or doc.get("arguments") or []:
            if isinstance(a, dict) and a.get("name"):
                names.add(str(a["name"]).lstrip("-"))
            elif isinstance(a, str):
                names.add(a.lstrip("-"))
    return names


def check(block, root, bim):
    missing = []
    mins = block.get("min_versions") or {}
    verbs = block.get("verb_args") or []
    if mins or verbs:
        ver, err = bim_json(bim, ["--version"])
        if ver is None:
            missing.append("bim: " + err)
        else:
            have = {"bim": ver.get("bim", "")}
            for d in ver.get("drivers") or []:
                have[d.get("name", "")] = d.get("version", "")
            for name, want in mins.items():
                got = have.get(name)
                if not got:
                    missing.append("version: " + name + " not installed (need >= " + want + ")")
                elif vtuple(got) < vtuple(want):
                    missing.append("version: " + name + " " + got + " < " + want)
    cache = {}
    for item in verbs:
        verb, arg = item["verb"], str(item["arg"]).lstrip("-")
        if verb not in cache:
            cache[verb] = bim_json(bim, verb.split() + ["--help"])
        doc, err = cache[verb]
        if doc is None:
            missing.append(verb + ": " + err)
        elif arg not in arg_names(doc):
            missing.append(verb + ": " + arg)
    for rel in block.get("kit_files") or []:
        if not os.path.exists(os.path.join(root, rel)):
            missing.append("file: " + rel)
    for item in block.get("forbidden") or []:
        path = os.path.join(root, item["file"])
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                if item["string"] in f.read():
                    missing.append("forbidden: " + item["file"] + " contains " + json.dumps(item["string"]))
    return missing


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--standard", default=os.path.join("model", "standards", "standard.json"))
    ap.add_argument("--root", default=os.path.dirname(HERE), help="the .standards/ec-model directory (default: this kit's parent)")
    ap.add_argument("--bim", default=os.environ.get("BIM_CMD", "bim"))
    a = ap.parse_args(argv)
    block = load_block(a.standard)
    if block is None:
        print(json.dumps({"ok": False, "missing": ["no preflight block found from " + a.standard]}))
        return 2
    missing = check(block, a.root, parse_cmd(a.bim))
    print(json.dumps({"ok": not missing, "missing": missing}))
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
