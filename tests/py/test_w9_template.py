"""W9: .rte 1.1.0 (template.cs additions), kit/plan_section.cs, and the committed X-smoke inventory. No Revit needed here:
the script text is checked, and the inventory JSON is the report a live template.cs run produced."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
EC = os.path.join(REPO, "src", "profiles", "ec-model", ".standards", "ec-model")
INV = os.path.join(REPO, "tests", "fixtures", "rte-1.1.0-inventory.json")


def read(*p):
    with open(os.path.join(EC, *p), encoding="utf-8") as f:
        return f.read()


def test_zone_and_address_are_bound_like_building_id():
    b = json.loads(read("params", "bindings.json"))
    by = {p["name"]: p for p in b["parameters"]}
    for n in ("EC_Zone", "EC_Address"):
        assert n in by, n
        assert by[n]["type"] == "TEXT" and by[n]["group"] == "EC"
        assert "OST_Subdivision" in by[n]["categories"] and "OST_Walls" in by[n]["categories"]
    shared = read("params", "EC_SharedParams.txt")
    assert re.search(r"PARAM\t[0-9a-f-]{36}\tEC_Zone\tTEXT", shared) and "\tEC_Address\tTEXT" in shared


def test_template_cs_builds_types_families_filters_graphics_and_seed_schedules():
    s = read("revit", "template.cs")
    for name in ("EC-Ext 6in generic", "EC-Roof gable", "EC-Roof hip", "EC-Floor slab 4in", "EC-Door 3070", "EC-Window 4030",
                 "EC-BuildingTag", "EC Viewport Title", "EC-PropertyLine", "EC Seed Schedule", "EC Sheet List"):
        assert name in s, name
    for f in ("ECF-Support", "ECF-Context", "ECF-Type-", "ECF-Conf-"):
        assert f in s, f
    assert "ParameterFilterElement.Create" in s and "SetFilterOverrides" in s and "SetLineWeight" in s
    assert "Door.rft" in s and "Window.rft" in s and "NewFamilyDocument" in s and "LoadFamily" in s
    assert "CreateSheetList" in s


def test_template_cs_is_rerun_safe_and_reports_an_inventory():
    s = read("revit", "template.cs")
    # every new item is looked up first, and the reply carries the inventory the test fixture is built from
    for key in ("wall_types", "roof_types", "floor_types", "families", "filters", "graphics", "seed_schedules", "hand_steps", "blank_row"):
        assert re.search(r"\b" + key + r"\b", s), key
    assert "families" in s and "args.families" in s or 'A("families")' in s
    assert "hand step" in s.lower()


def test_template_cs_has_no_project_data_or_host_paths():
    s = read("revit", "template.cs")
    assert not re.search(r"[A-Z]:\\\\|[A-Z]:/(?:Users|working)|TLDR|Westley|\bD1s\b|COMMUNITY", s)


def test_plan_section_cs_shape():
    s = read("kit", "plan_section.cs")
    assert "ViewSection.CreateSection" in s and "Regenerate" in s
    for a in ("bid", "azimuth", "cut", "depth", "margin"):
        assert re.search(r'A\("' + a + r'"\)|D\("' + a + r'"', s), a
    assert "EC_BuildingId" in s and "HideElements" in s and "TextNote.Create" in s
    assert "RightDirection" in s and "UpDirection" in s and "ViewDirection" in s
    # four sign combinations are tried and the result says which one worked
    assert s.count("(-1, 1)") >= 1 and "(1, -1)" in s and "orientation" in s
    assert not re.search(r"[A-Z]:\\\\|TLDR|Westley", s)


def test_inventory_fixture_from_the_live_template_run():
    inv = json.load(open(INV, encoding="utf-8"))
    assert inv["ok"] is True
    assert set(inv["wall_types"]) >= {"EC-Ext 6in generic"}
    assert set(inv["roof_types"]) >= {"EC-Roof gable", "EC-Roof hip"}
    assert set(inv["floor_types"]) >= {"EC-Floor slab 4in"}
    assert {"EC-Door 3070", "EC-Window 4030"} <= set(inv["families"])
    assert len([f for f in inv["filters"] if f.startswith("ECF-")]) == 10
    assert len(inv["view_templates"]) == 12 and "EC Conflicts" in inv["schedules"]
    assert "EC Seed Schedule" in inv["seed_schedules"] and "EC Sheet List" in inv["seed_schedules"]
    assert inv["bound"] >= 24


def test_shell_from_footprint_opens_its_own_transaction_before_its_subtransactions():
    # live smoke finding: exec skips its auto transaction for a script that writes `new Transaction`, and a SubTransaction
    # needs an open Transaction ("A sub-transaction can only be active inside an open Transaction")
    s = read("kit", "shell_from_footprint.cs")
    assert s.index("new Transaction(doc") < s.index("new SubTransaction(doc")
    assert s.count("new Transaction(doc") == 1, "a second Transaction inside the first would throw"
    assert "tx.Commit()" in s and "tx.RollBack()" in s


def test_schedule_ui_script_and_open_helper_exist():
    ui = read("revit", "schedule_ui.py")
    assert "Blank row before data" in ui and "--check" in ui and 'backend="win32"' in ui
    op = read("revit", "schedule_open.cs")
    assert "RequestViewChange" in op
    compile(ui, "schedule_ui.py", "exec")


def test_label_families_are_committed_and_have_no_host_path():
    for f in ("EC-BuildingTag.rfa", "EC Viewport Title.rfa"):
        p = os.path.join(EC, "revit", "families", f)
        b = open(p, "rb").read()
        assert b[:8] == bytes([0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]), f
        assert 100_000 < len(b) < 5_000_000
