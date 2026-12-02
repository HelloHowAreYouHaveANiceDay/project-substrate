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
    assert "ALL_MODEL_INSTANCE_COMMENTS" not in s  # a TextNote has no Comments parameter (Revit 2026)
    assert "fillIds.Contains(n.GetTypeId())" in s and "ec-fill" in s
    assert "types.ContainsValue(n.GetTypeId())" not in s  # never every ec- type: view titles use one


def test_fill_sheet_takes_firm_name():
    s = read(EC, "sheet", "set_firm.cs")
    assert 'A("firm")' in s and "EditFamily" in s and "FIRM NAME" in s and "--no-transaction" in s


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


def test_layouts_have_no_static_drawings_disclaimer():
    for name in ("layout-ansi-b.json", "layout-arch-d.json"):
        lay = json.loads(read(EC, "sheet", name))
        for st in lay["static"]:
            assert "drawings as retrieved" not in st.get("text", ""), name
        assert "disclaimer" in lay["fields"], name


def _std(tmp_path, sources=None):
    std = {"extends": os.path.join(EC, "firm.json"), "profile": "ec-model@" + json.loads(read(EC, "check.json"))["version"],
           "layout": "ansi-b", "sheet": {"size_in": [17, 11], "set": ["A-101"]}}
    if sources:
        std["sheet"]["disclaimer_sources"] = sources
    (tmp_path / "model" / "standards").mkdir(parents=True)
    (tmp_path / "reference").mkdir()
    p = tmp_path / "model" / "standards" / "standard.json"
    p.write_text(json.dumps(std), encoding="utf-8")
    return p


def test_disclaimer_mentions_drawings_without_drawing_rows_warns(tmp_path):
    p = _std(tmp_path, "public records, lidar and drawings as retrieved")
    (tmp_path / "reference" / "manifest.csv").write_text("id,doc_type\nR001,report\n", encoding="utf-8")
    res = cs.run(str(p), str(tmp_path), final=False)
    assert any("drawings" in w for w in res["warnings"]), res


def test_disclaimer_with_drawing_row_is_clean(tmp_path):
    p = _std(tmp_path, "public records, lidar and drawings as retrieved")
    (tmp_path / "reference" / "manifest.csv").write_text("id,doc_type\nR001,drawing\n", encoding="utf-8")
    res = cs.run(str(p), str(tmp_path), final=False)
    assert not any("drawings" in w for w in res["warnings"]), res
