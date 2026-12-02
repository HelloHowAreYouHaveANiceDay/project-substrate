import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
EC = os.path.join(REPO, "src", "profiles", "ec-model", ".standards", "ec-model")
CORE = os.path.join(REPO, "src", "profiles", "project-core", ".standards", "project-core")
sys.path.insert(0, os.path.join(EC, "export"))
import check_standard as cs  # noqa: E402


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


def test_fill_sheet_deletes_only_its_own_tagged_notes():
    s = read(EC, "sheet", "fill_sheet.cs")
    assert "ALL_MODEL_INSTANCE_COMMENTS" in s and "ec-fill" in s
    assert "types.ContainsValue(n.GetTypeId())" not in s  # the old type-based delete


def test_fill_sheet_takes_firm_name():
    s = read(EC, "sheet", "fill_sheet.cs")
    assert 'A("firm")' in s and "EditFamily" in s and "FIRM NAME" in s


def test_fill_sheet_scale_auto():
    s = read(EC, "sheet", "fill_sheet.cs")
    assert '"auto"' in s and "AS NOTED" in s and "GetAllViewports" in s


def test_colon_in_sheet_name_is_an_error(tmp_path):
    std = {"extends": os.path.join(EC, "firm.json"), "profile": "ec-model@0.0.0", "layout": "ansi-b",
           "sheet": {"size_in": [17, 11], "set": ["C-102 Site: North", {"number": "A-101", "name": "Plan: x"}]}}
    p = tmp_path / "standard.json"
    p.write_text(json.dumps(std), encoding="utf-8")
    res = cs.run(str(p), str(tmp_path), final=False)
    assert sum("':'" in e for e in res["errors"]) == 2


def test_skeleton_has_issuers_example():
    std = json.loads(read(CORE, "skeleton", "reference", "standard.json"))
    assert {"county", "housing-authority", "local-news"} <= set(std["issuers"])


def test_smoke_view_script_and_plan_note():
    s = read(EC, "kit", "smoke_view.cs")
    assert "ViewDrafting.Create" in s and "NewDetailCurve" in s
    assert ":" in read(EC, "templates", "MODEL-PLAN.md") and "no `:`" in read(EC, "templates", "MODEL-PLAN.md")
