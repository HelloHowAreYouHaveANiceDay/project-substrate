#!/usr/bin/env python3
"""run.py -- pinned exec runner for `bim revit exec`.

  uv run --no-project python .standards/project-core/kit/run.py --instance <id> <script.cs> [--args-json @file.json]
        [--rollback-first] [--elements N] [--timeout 300] [--log model/out/run.log.jsonl] [--print]

Always pins --instance, sets --timeout (default 300) and --dismiss-stale-dialogs. --rollback-first runs the script once
with --rollback (nothing kept), and only runs it for real if that dry run succeeded. Each run appends one JSON line to
the log. A timeout is not a hang: check `bim revit instances` for `busy` and count elements before restarting.
Stdlib only. --print / --dry-run shows the commands and exits (no Revit needed). --elements N above 20 implies --rollback-first.
"""
import argparse
import json
import os
import subprocess
import sys
import time

ROLLBACK_ABOVE = 20


def build_cmd(instance, script, timeout=300, args_json=None, rollback=False):
    cmd = ["bim", "revit", "exec", "--instance", str(instance), "--file", script,
           "--timeout", str(timeout), "--dismiss-stale-dialogs"]
    if args_json:
        cmd += ["--args-json", args_json]
    if rollback:
        cmd.append("--rollback")
    return cmd


def run_once(cmd):
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    return {"cmd": cmd, "code": r.returncode, "seconds": round(time.time() - t0, 1),
            "stdout": r.stdout[-4000:], "stderr": r.stderr[-1000:]}


def log(path, entry):
    if not path:
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry) + "\n")


def main(argv=None, runner=run_once):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("script")
    ap.add_argument("--instance", required=True, help="Revit instance id: always pinned, never defaulted")
    ap.add_argument("--args-json")
    ap.add_argument("--rollback-first", action="store_true")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--log", default="model/out/run.log.jsonl")
    ap.add_argument("--print", "--dry-run", action="store_true", dest="print_only", help="show the commands and exit (no Revit)")
    ap.add_argument("--elements", type=int, default=0, help="elements the script will touch; above %d the run goes rollback-first" % ROLLBACK_ABOVE)
    a = ap.parse_args(argv)
    steps = []
    if a.rollback_first or a.elements > ROLLBACK_ABOVE:
        steps.append(("rollback", build_cmd(a.instance, a.script, a.timeout, a.args_json, rollback=True)))
    steps.append(("run", build_cmd(a.instance, a.script, a.timeout, a.args_json)))
    if a.print_only:
        for name, cmd in steps:
            print(name + ": " + " ".join(cmd))
        return 0
    for name, cmd in steps:
        res = runner(cmd)
        res["step"] = name
        res["script"] = a.script
        log(a.log, res)
        sys.stdout.write(res["stdout"])
        if res["code"] != 0:
            sys.stderr.write("run.py: %s failed (exit %d); %s\n" % (name, res["code"], res["stderr"].strip()))
            return res["code"]
    return 0


if __name__ == "__main__":
    sys.exit(main())
