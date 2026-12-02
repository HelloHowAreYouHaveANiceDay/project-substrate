#!/usr/bin/env python3
"""run.py -- pinned exec runner for `bim revit exec`.

  uv run --no-project python .standards/project-core/kit/run.py --instance <id> <script.cs> [--args-json @file.json]
        [--rollback-first | --no-transaction] [--allow-no-doc] [--elements N] [--quiet] [--timeout 300] [--log model/out/run.log.jsonl] [--print]

Always pins --instance, sets --timeout (default 300) and --dismiss-stale-dialogs. --rollback-first runs the script once
with --rollback (nothing kept), and only runs it for real if that dry run succeeded. Each run appends one JSON line to
the log. --no-transaction passes through to exec (saves, family loads and OpenAndActivateDocument need it; refused with
--rollback-first or --elements above 20). --quiet prints only ok/counts/errors; the full reply goes to --log.
--allow-no-doc passes through to exec (scripts that run with no active document, e.g. sheet/new_project.cs). A relative --log is
resolved against the project root (nearest parent of the cwd holding project.json; the cwd if none), and the log path is printed last (to stderr). A timeout is not a hang: check `bim revit instances` for `busy` and count elements before restarting.
Stdlib only. --print / --dry-run shows the commands and exits (no Revit needed). --elements N above 20 implies --rollback-first.
"""
import argparse
import json
import os
import subprocess
import sys
import time

ROLLBACK_ABOVE = 20


def build_cmd(instance, script, timeout=300, args_json=None, rollback=False, no_transaction=False, allow_no_doc=False):
    cmd = ["bim", "revit", "exec", "--instance", str(instance), "--file", script,
           "--timeout", str(timeout), "--dismiss-stale-dialogs"]
    if args_json:
        cmd += ["--args-json", args_json]
    if rollback:
        cmd.append("--rollback")
    if no_transaction:
        cmd.append("--no-transaction")
    if allow_no_doc:
        cmd.append("--allow-no-doc")
    return cmd


def run_once(cmd):
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    return {"cmd": cmd, "code": r.returncode, "seconds": round(time.time() - t0, 1),
            "stdout": r.stdout, "stderr": r.stderr[-1000:]}


def summarize(stdout, limit=1500):
    """One short line (plus errors) from an exec reply: ok/counts/errors, never the id lists."""
    try:
        d = json.loads(stdout)
    except ValueError:
        d = None
    if not isinstance(d, dict):
        t = stdout.strip()
        return (t[:limit] + (" ... [%d chars, see --log]" % len(t) if len(t) > limit else "")) + "\n"
    parts = ["ok" if d.get("ok", True) else "FAILED"]
    for k, v in d.items():
        if k != "ok" and isinstance(v, (int, float)) and not isinstance(v, bool):
            parts.append("%s=%s" % (k, v))
    out = " ".join(parts) + "\n"
    errs = d.get("errors") or d.get("error")
    if errs:
        errs = errs if isinstance(errs, list) else [errs]
        for e in errs[:10]:
            out += "  error: %s\n" % str(e)[:200]
        if len(errs) > 10:
            out += "  ... %d more errors (see --log)\n" % (len(errs) - 10)
    return out[:limit * 2]


def find_root(start=None):
    d = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(d, "project.json")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def resolve_log(path):
    if not path or os.path.isabs(path):
        return path
    return os.path.join(find_root() or os.getcwd(), path)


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
    ap.add_argument("--no-transaction", action="store_true", help="pass --no-transaction to exec (script manages its own transactions; saves, family loads)")
    ap.add_argument("--allow-no-doc", action="store_true", help="pass --allow-no-doc to exec (no active document needed)")
    ap.add_argument("--quiet", action="store_true", help="print only ok/counts/errors; the full reply goes to --log")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--log", default="model/out/run.log.jsonl")
    ap.add_argument("--print", "--dry-run", action="store_true", dest="print_only", help="show the commands and exit (no Revit)")
    ap.add_argument("--elements", type=int, default=0, help="elements the script will touch; above %d the run goes rollback-first" % ROLLBACK_ABOVE)
    a = ap.parse_args(argv)
    if a.no_transaction and (a.rollback_first or a.elements > ROLLBACK_ABOVE):
        ap.error("--no-transaction cannot be rolled back: drop --rollback-first/--elements")
    steps = []
    if a.rollback_first or a.elements > ROLLBACK_ABOVE:
        steps.append(("rollback", build_cmd(a.instance, a.script, a.timeout, a.args_json, rollback=True)))
    steps.append(("run", build_cmd(a.instance, a.script, a.timeout, a.args_json, no_transaction=a.no_transaction,
                                       allow_no_doc=a.allow_no_doc)))
    if a.print_only:
        for name, cmd in steps:
            print(name + ": " + " ".join(cmd))
        return 0
    logpath = resolve_log(a.log)
    for name, cmd in steps:
        res = runner(cmd)
        res["step"] = name
        res["script"] = a.script
        full = res["stdout"]
        if not a.quiet:
            res["stdout"] = full[-4000:]
        log(logpath, res)
        sys.stdout.write(summarize(full) if a.quiet else res["stdout"])
        if res["code"] != 0:
            sys.stderr.write("run.py: %s failed (exit %d); %s\n" % (name, res["code"], res["stderr"].strip()))
            if logpath:
                sys.stderr.write("run.py: log %s\n" % logpath.replace("\\", "/"))
            return res["code"]
    if logpath:
        sys.stderr.write("log: %s\n" % logpath.replace("\\", "/"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
