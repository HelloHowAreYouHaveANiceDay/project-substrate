import json
import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
EC = os.path.join(REPO, "src", "profiles", "ec-model", ".standards", "ec-model")
FIXTURES = os.path.join(REPO, "tests", "fixtures", "agenda")
sys.path.insert(0, os.path.join(EC, "export"))
sys.path.insert(0, os.path.join(EC, "kit", "agenda"))

import check_standard as cs  # noqa: E402
import granicus  # noqa: E402
import novus  # noqa: E402


def load(*rel):
    with open(os.path.join(EC, *rel), encoding="utf-8") as f:
        return json.load(f)


def read(*rel):
    with open(os.path.join(EC, *rel), encoding="utf-8") as f:
        return f.read()


LAYOUT_SCHEMA = load("schema", "layout.schema.json")


def write_std(tmp_path, over=None, firm="firm.json"):
    std = {"extends": os.path.join(EC, firm), "profile": "ec-model@0.0.0", "layout": "ansi-b",
           "sheet": {"size_in": [17, 11], "set": []}}
    std.update(over or {})
    p = tmp_path / "standard.json"
    p.write_text(json.dumps(std), encoding="utf-8")
    return str(p)


# ---------- layouts (TP-3) ----------

@pytest.mark.parametrize("name,size", [("ansi-b", [17, 11]), ("arch-d", [36, 24])])
def test_layouts_validate_and_fit(name, size):
    lay = load("sheet", "layout-%s.json" % name)
    assert cs.validate(lay, LAYOUT_SCHEMA, "layout") == []
    assert cs.check_layout(lay) == []
    assert lay["sheet"]["size_in"] == size


def test_four_value_border_is_accepted_and_used_for_geometry():  # P1-2
    lay = load("sheet", "layout-ansi-b.json")
    lay["border_in"] = [0.25, 0.25, 0.25, 0.25]
    assert cs.validate(lay, LAYOUT_SCHEMA, "layout") == []
    assert cs.check_layout(lay) == []
    lay["border_in"] = [0.25, 0.375, 0.25, 0.5]  # a bigger top and bottom margin pushes the top and bottom rows outside
    assert cs.validate(lay, LAYOUT_SCHEMA, "layout") == []
    assert any("must sit inside the border" in e for e in cs.check_layout(lay))
    lay["border_in"] = [0.25, 0.375, 0.25]
    assert cs.validate(lay, LAYOUT_SCHEMA, "layout")


def test_layout_geometry_errors_are_reported():
    lay = load("sheet", "layout-ansi-b.json")
    lay["strip"]["x1"] = 99
    lay["rows"][0]["y1"] = 50
    lay["fields"]["number"]["row"] = "nope"
    errs = cs.check_layout(lay)
    assert any("strip" in e for e in errs)
    assert any("brand" in e for e in errs)
    assert any("unknown row" in e for e in errs)


def test_layouts_carry_placeholder_firm_words_only():
    for name in ("ansi-b", "arch-d"):
        lay = load("sheet", "layout-%s.json" % name)
        statics = [s["text"] for s in lay["static"]]
        assert "FIRM NAME" in statics
        assert lay["text_prefix"] == "ec-"
    assert load("firm.json")["firm"]["name"] == "FIRM NAME"
    assert load("firm.json")["firm"]["logo"] is None


# ---------- standard schema, pin, chain ----------

def test_default_standard_passes_and_prints_the_chain(tmp_path):
    res = cs.run(write_std(tmp_path), str(tmp_path), final=False)
    assert res["ok"], res
    assert len(res["standard_chain"]) == 2 and res["standard_chain"][0].endswith("firm.json")


def test_profile_pin_must_match_the_lock(tmp_path):
    res = cs.run(write_std(tmp_path, {"profile": "ec-model@9.9.9"}), str(tmp_path), final=False)
    assert not res["ok"] and any("E1" in e for e in res["errors"])


def test_schema_extends_the_core_base_and_requires_a_profile(tmp_path):
    p = write_std(tmp_path)
    data = json.loads(open(p, encoding="utf-8").read())
    del data["profile"]
    open(p, "w", encoding="utf-8").write(json.dumps(data))
    res = cs.run(p, str(tmp_path), final=False)
    assert not res["ok"] and any("profile" in e for e in res["errors"])


def test_sheet_size_must_match_the_layout(tmp_path):
    res = cs.run(write_std(tmp_path, {"layout": "arch-d"}), str(tmp_path), final=False)
    assert not res["ok"] and any("does not match layout" in e for e in res["errors"])
    ok = cs.run(write_std(tmp_path, {"layout": "arch-d", "sheet": {"size_in": [36, 24], "set": []}}), str(tmp_path), final=False)
    assert ok["ok"], ok


def test_planned_sheets_warn_and_fail_under_final(tmp_path):  # P1-1
    over = {"sheet": {"size_in": [17, 11], "set": ["G-001", {"number": "A-101", "name": "Plan", "planned": True}]}}
    p = write_std(tmp_path, over)
    soft = cs.run(p, str(tmp_path), final=False)
    assert soft["ok"] and any("A-101" in w for w in soft["warnings"])
    hard = cs.run(p, str(tmp_path), final=True)
    assert not hard["ok"] and any("A-101" in e for e in hard["errors"])


def test_set_order_and_duplicates(tmp_path):
    over = {"sheet": {"size_in": [17, 11], "set": ["A-101", "G-001", "A-101"]}}
    res = cs.run(write_std(tmp_path, over), str(tmp_path), final=False)
    assert not res["ok"]
    assert any("out of order" in e for e in res["errors"]) and any("duplicate" in e for e in res["errors"])


def test_check_json_requires_project_core_and_runs_the_standard_check():
    lock = load("check.json")
    assert lock["requires"] == ["project-core@^1"]
    assert lock["commands"][0]["run"][-1] == "model/standards/standard.json"
    assert cs.semver_caret_ok("1.4.2", "^1") and not cs.semver_caret_ok("2.0.0", "^1")


def test_mini_validator_basics():
    schema = {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer", "minimum": 1},
              "b": {"type": "array", "items": {"type": "string"}, "minItems": 1}}}
    assert cs.validate({"a": 2, "b": ["x"]}, schema) == []
    assert len(cs.validate({"a": 0, "b": []}, schema)) == 2
    assert cs.validate({"a": True}, schema)  # bool is not an integer
    assert cs.validate({}, schema)


# ---------- params (ST-3) ----------

def test_shared_params_file_matches_bindings():
    b = load("params", "bindings.json")
    rows = [ln.split("\t") for ln in read("params", "EC_SharedParams.txt").splitlines() if ln.startswith("PARAM\t")]
    names = [r[2] for r in rows]
    assert names == [p["name"] for p in b["parameters"]]
    guids = [r[1] for r in rows]
    assert len(set(guids)) == len(guids)
    assert all(re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", g) for g in guids)
    assert all(n.startswith("EC_") for n in names)
    assert "\r" not in read("params", "EC_SharedParams.txt")


def test_bindings_include_subdivision_and_list_the_refusals():
    b = load("params", "bindings.json")
    model = [p for p in b["parameters"] if p["group"] == "EC"]
    assert all("OST_Subdivision" in p["categories"] for p in model if "OST_Walls" in p["categories"])
    refused = {r["category"] for r in b["known_refusals"]}
    assert "OST_Railings" in refused
    for p in b["parameters"]:
        assert refused.isdisjoint(p["categories"]), p["name"]
        assert all(c.startswith("OST_") for c in p["categories"])


# ---------- sheet scripts (TP-1, TP-2, TP-4): source checks, no Revit ----------

SHEET = ["titleblock.cs", "project_template.cs", "new_project.cs", "fill_sheet.cs", "set_firm.cs", "build.sh"]


def test_sheet_scripts_have_no_host_paths():
    for f in SHEET:
        text = read("sheet", f)
        assert not re.search(r"\b[A-Za-z]:[\\/]", text), f
        assert ("ProgramData" in text) == (f == "titleblock.cs"), f   # project_template.cs starts from <None>: no stock template path


def test_build_sh_is_relative_and_uses_the_pinned_new_verbs():
    sh = read("sheet", "build.sh")
    assert 'BASH_SOURCE' in sh and "--instance" in sh and "--pid" not in sh
    assert "--timeout 300" in sh and "--dismiss-stale-dialogs" in sh
    assert "sheet export" in sh and "export-sheets" not in sh
    assert "--out" in sh


def test_text_types_are_made_in_the_target_project():
    assert "Duplicate(" in read("sheet", "fill_sheet.cs") and "text-type-missing" not in read("sheet", "fill_sheet.cs")
    tpl = read("sheet", "project_template.cs")
    assert 'A("load")' in tpl and "mode = \"load\"" in tpl
    assert "[l, t, r, b]" not in read("sheet", "titleblock.cs")  # prose lives in the layout note
    assert "JsonValueKind.Array" in read("sheet", "titleblock.cs")


def test_sample_sheet_matches_layout_fields():
    sample = load("sheet", "test", "sample-sheet.json")["sheets"][0]
    for name in ("ansi-b", "arch-d"):
        fields = load("sheet", "layout-%s.json" % name)["fields"]
        assert {"number", "name", "date", "scale"} <= set(sample) and set(fields) >= {"number", "name", "date", "scale"}


# ---------- templates and prose ----------

def test_templates_and_rules_exist_with_ids():
    rules = read("RULES.md")
    assert all("**E%d " % i in rules for i in range(1, 11))
    for t in ("MODEL-PLAN.md", "SITE-VISIT.md", "PRA.md"):
        assert read("templates", t).startswith("# ")
    assert "EC_Source" in read("qa", "MODEL.md")
    assert "AGENTS.project.md" in read("agents", "AGENTS.ec-model.md")


# ---------- agenda crawlers (synthetic fixtures) ----------

def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


def test_granicus_parse_listing():
    rows = granicus.parse_listing(fixture("granicus-listing.html"))
    assert [r["clip_id"] for r in rows] == ["1001", "1002", "1003"]
    assert rows[0]["title"] == "City Council Regular Meeting" and rows[0]["date"] == "2023-03-14"
    assert rows[0]["agenda_href"].endswith("clip_id=1001") and rows[0]["minutes_href"].endswith("clip_id=1001")
    assert rows[1]["minutes_href"] is None


def test_granicus_select_and_urls():
    rows = granicus.parse_listing(fixture("granicus-listing.html"))
    sel = granicus.select(rows, body="city council", date_from="2022-01-01", date_to="2023-12-31")
    assert [r["clip_id"] for r in sel] == ["1003", "1001"]  # by date
    assert granicus.agenda_url("https://x.example.org/", "1", "1001") == "https://x.example.org/AgendaViewer.php?view_id=1&clip_id=1001"
    assert granicus.parse_date("Sept 3, 2022") == "2022-09-03"
    assert granicus.parse_date("no date here") is None


def test_novus_parse_listing_and_select():
    rows = novus.parse_listing(fixture("novus-meetings.html"))
    assert [r["meeting_id"] for r in rows] == ["301", "302", "303"]
    assert rows[0]["title"] == "City Council" and rows[0]["date"] == "2016-02-06"
    assert rows[1]["agenda_href"] == "DisplayAgendaPDF.ashx?MeetingID=302"
    sel = novus.select(rows, body="council", date_from="2016-01-01", date_to="2016-12-31")
    assert [r["meeting_id"] for r in sel] == ["301"]
    assert novus.agenda_url("https://x.example.org/NovusAgenda/AgendaPublic", rows[0]) == "https://x.example.org/NovusAgenda/DisplayAgendaPDF.ashx?MeetingID=301"


def test_agenda_cli_runs_on_a_file(capsys):
    assert granicus.main(["--file", os.path.join(FIXTURES, "granicus-listing.html"), "--json", "--base", "https://x.example.org"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out[0]["agenda_url"].startswith("https://x.example.org/AgendaViewer.php")
    assert novus.main(["--file", os.path.join(FIXTURES, "novus-meetings.html")]) == 0
