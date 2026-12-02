"""E1 (Empire lessons): preflight.py, the plan's data blocks, openings_from_module.cs, permit params, check.cs result object.
No Revit and no real bim here: the bim CLI is a stub script that prints the same JSON shapes `bim --version` and
`bim <verb> --help` print."""
import json
import os
import re
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
EC = os.path.join(REPO, "src", "profiles", "ec-model", ".standards", "ec-model")
CORE = os.path.join(REPO, "src", "profiles", "project-core", ".standards", "project-core")
PREFLIGHT = os.path.join(EC, "kit", "preflight.py")

STUB = r'''
import json, sys
a = sys.argv[1:]
if a == ["--version"]:
    print(json.dumps({"bim": "0.40.4", "platform": "test", "drivers": [{"name": "bim-revit", "version": "0.20.2"}]}))
elif a and a[-1] == "--help":
    verb = " ".join(a[:-1])
    args = {"revit export": ["sheets", "order", "out"], "revit exec": ["file", "timeout"]}.get(verb)
    if args is None:
        print(json.dumps({"error": "unknown verb"})); sys.exit(2)
    print(json.dumps({"name": a[-2], "args": [{"name": n, "type": "string", "required": False} for n in args]}))
else:
    sys.exit(2)
'''


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


@pytest.fixture
def kit(tmp_path):
    stub = tmp_path / "stub_bim.py"
    stub.write_text(STUB, encoding="utf-8")
    root = tmp_path / "ec-model"
    (root / "kit").mkdir(parents=True)
    (root / "kit" / "present.cs").write_text("// fine\n", encoding="utf-8")
    return tmp_path, stub, root


def run(tmp, stub, root, block):
    std = tmp / "standard.json"
    std.write_text(json.dumps({"preflight": block}), encoding="utf-8")
    cmd = json.dumps([sys.executable, str(stub)])
    p = subprocess.run([sys.executable, PREFLIGHT, "--standard", str(std), "--root", str(root), "--bim", cmd],
                       capture_output=True, text=True)
    return p.returncode, json.loads(p.stdout)


def test_preflight_ok_when_everything_is_there(kit):
    tmp, stub, root = kit
    code, out = run(tmp, stub, root, {"min_versions": {"bim": "0.40.4", "bim-revit": "0.20.2"},
                                       "verb_args": [{"verb": "revit export", "arg": "order"}],
                                       "kit_files": ["kit/present.cs"], "forbidden": []})
    assert code == 0 and out == {"ok": True, "missing": []}


def test_preflight_names_the_missing_arg_verb_file_version_and_forbidden_string(kit):
    tmp, stub, root = kit
    (root / "kit" / "bad.cs").write_text("uses OLDAPI here\n", encoding="utf-8")
    code, out = run(tmp, stub, root, {"min_versions": {"bim": "0.41.0"},
                                       "verb_args": [{"verb": "revit export", "arg": "nope"}, {"verb": "revit gone", "arg": "x"}],
                                       "kit_files": ["kit/absent.cs"],
                                       "forbidden": [{"file": "kit/bad.cs", "string": "OLDAPI"}]})
    assert code != 0 and out["ok"] is False
    miss = out["missing"]
    assert "revit export: nope" in miss
    assert any(m.startswith("revit gone") for m in miss)
    assert "file: kit/absent.cs" in miss
    assert any(m.startswith("version: bim") for m in miss)
    assert any(m.startswith("forbidden: kit/bad.cs") for m in miss)


def test_preflight_accepts_dashed_arg_spelling(kit):
    tmp, stub, root = kit
    code, out = run(tmp, stub, root, {"verb_args": [{"verb": "revit export", "arg": "--order"}]})
    assert code == 0 and out["ok"] is True


def test_preflight_follows_extends_and_the_shipped_block_is_in_firm_json(kit):
    tmp, stub, root = kit
    firm = json.loads(read(EC, "firm.json"))
    pf = firm["preflight"]
    assert {"verb": "revit export", "arg": "order"} in pf["verb_args"]
    assert "kit/openings_from_module.cs" in pf["kit_files"]
    (tmp / "firm.json").write_text(json.dumps({"preflight": {"kit_files": []}}), encoding="utf-8")
    std = tmp / "standard.json"
    std.write_text(json.dumps({"extends": "firm.json"}), encoding="utf-8")
    cmd = json.dumps([sys.executable, str(kit[1])])
    p = subprocess.run([sys.executable, PREFLIGHT, "--standard", str(std), "--root", str(root), "--bim", cmd],
                       capture_output=True, text=True)
    assert json.loads(p.stdout)["ok"] is True


def test_preflight_py_is_a_uv_script_and_schema_knows_the_block():
    s = read(PREFLIGHT)
    assert "# /// script" in s
    schema = json.loads(read(EC, "schema", "standard.schema.json"))
    assert "preflight" in schema["properties"]


# ---------- MODEL-PLAN template (TP-E1, TP-E2) ----------

PLAN = read(EC, "templates", "MODEL-PLAN.md")


def test_plan_precondition_is_preflight_only():
    assert "preflight.py" in PLAN and "ok:true" in PLAN
    assert "lists an arg named" not in PLAN


def test_plan_has_an_openings_section_with_sequence_strings():
    m = re.search(r"^## Openings.*?(?=^## |\Z)", PLAN, re.S | re.M)
    assert m, "no ## Openings section"
    sec = m.group(0)
    assert "front:" in sec and "rear:" in sec and "|" in sec
    assert "party wall" in sec
    assert "sill + family height" in sec
    assert "openings_from_module.cs" in sec


def test_plan_has_compare_with_source_elevation_in_m6_and_m9():
    low = PLAN.lower()
    assert low.count("compare with source elevation") >= 2
    assert "m6" in low and "m9" in low


# ---------- kit/openings_from_module.cs (SB-E1) ----------

def test_openings_script_parses_party_wall_mirror_and_dry_returns_before_commit():
    p = os.path.join(EC, "kit", "openings_from_module.cs")
    assert os.path.exists(p)
    s = read(p)
    assert "'|'" in s or '"|"' in s
    for k in ("module", "families", "sill", "EC_Source", "EC_Confidence", "EC_ConflictIds", "noHost"):
        assert k in s, k
    m = re.search(r"if \(dry\) \{[^}]*RollBack\(\);[^}]*return [^;]*;", s, re.S)
    assert m, "dry branch must roll back and return"
    assert m.start() < s.index("Commit()")


def test_openings_script_is_in_the_kit_list_of_the_revit_script_tests():
    assert "openings_from_module.cs" in read(REPO, "tests", "revit-scripts.test.mjs")


# ---------- permit params (SB-E4) ----------

def test_permit_params_are_bound_text_on_the_building_id_category_set():
    b = json.loads(read(EC, "params", "bindings.json"))
    by = {p["name"]: p for p in b["parameters"]}
    for n in ("EC_PermitNo", "EC_PermitRecord", "EC_PlanType", "EC_PermitConf", "EC_TypeConf"):
        assert n in by, n
        assert by[n]["type"] == "TEXT" and by[n]["group"] == "EC"
        assert by[n]["categories"] == by["EC_BuildingId"]["categories"], n
    shared = read(EC, "params", "EC_SharedParams.txt")
    for n in ("EC_PermitNo", "EC_PermitRecord", "EC_PlanType", "EC_PermitConf", "EC_TypeConf"):
        assert "\t" + n + "\tTEXT" in shared, n
    assert "EC_PermitNo" in read(EC, "qa", "MODEL.md")


# ---------- check.cs returns an object (SB-E7) ----------

def test_check_cs_does_not_serialize_the_report_into_result():
    s = read(CORE, "revit", "check.cs")
    assert "JsonSerializer.Serialize(report)" not in s
    assert re.search(r"return\s+report\s*;", s)
