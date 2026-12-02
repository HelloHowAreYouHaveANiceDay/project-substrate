"""E2: .rte rebuild (EC-NoTitle viewport type, black door/window subcategory colours, permit params), check.cs static-text
drift, and the live-smoke extension. The script text is checked here; the inventory fixture is the report a live
template.cs run produced on the rebuilt .rte (see scripts/smoke-ec-model-kit.sh)."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(REPO, "src", "profiles")
EC = os.path.join(SRC, "ec-model", ".standards", "ec-model")
PC = os.path.join(SRC, "project-core", ".standards", "project-core")
INV = os.path.join(REPO, "tests", "fixtures", "rte-1.1.3-inventory.json")


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


def test_template_cs_creates_the_no_title_viewport_type():
    s = read(EC, "revit", "template.cs")
    assert "EC-NoTitle" in s
    assert "VIEWPORT_ATTR_SHOW_LABEL" in s and "VIEWPORT_ATTR_SHOW_EXTENSION_LINE" in s
    assert "viewport_types" in s


def test_template_cs_sets_door_window_subcategory_colours_to_black():
    s = read(EC, "revit", "template.cs")
    assert "OST_Doors" in s and "SubCategories" in s and "subcat_colors" in s
    assert "new Color(0, 0, 0)" in s


def test_template_cs_reports_permit_params_in_the_bound_set():
    b = json.loads(read(EC, "params", "bindings.json"))
    names = {p["name"] for p in b["parameters"]}
    for n in ("EC_PermitNo", "EC_PermitRecord", "EC_PlanType", "EC_PermitConf", "EC_TypeConf"):
        assert n in names, n


def test_check_cs_compares_static_text_of_the_title_block_family():
    for f in ("check.cs", "apply.cs"):  # the CHECK region is shared, byte for byte
        s = read(PC, "revit", f)
        assert "static-text-drift" in s, f
        assert "EditFamily" in s, f
    s = read(PC, "revit", "check.cs")
    assert "IsModifiable" in s, "EditFamily needs no open transaction: skip it inside apply's transaction"


def test_smoke_script_covers_openings_static_text_and_inventory_diff():
    s = read(REPO, "scripts", "smoke-ec-model-kit.sh")
    assert "openings_from_module.cs" in s and "W W D W | W D W W" in s
    assert "static-text-drift" in s and "check.cs" in s
    assert "rte-1.1.3-inventory.json" in s
    inv = read(REPO, "scripts", "smoke", "inventory.cs")
    assert "viewport_types" in inv and "subcat_colors" in inv


def test_inventory_fixture_from_the_rebuilt_rte():
    inv = json.load(open(INV, encoding="utf-8"))
    assert inv["ok"] is True
    assert "EC-NoTitle" in inv["viewport_types"]
    cols = inv["subcat_colors"]
    assert cols, "no door/window subcategories reported"
    assert all(c == "0,0,0" for c in cols.values()), cols
    assert {"EC-Door 3070", "EC-Window 4030", "EC Viewport Title"} <= set(inv["families"])
    assert {"EC_PermitNo", "EC_PermitRecord", "EC_PlanType", "EC_PermitConf", "EC_TypeConf"} <= set(inv["params_bound"])
    assert inv["static_text_drift"] == 0
    assert not inv["title_block_texts_with"], "the title block still carries a baked 'drawings' note"


def test_openings_script_reads_nested_args_as_objects():
    # live finding: exec hands nested args-json values over as objects, so args[k].ToString() is not JSON ("module is required")
    s = read(EC, "kit", "openings_from_module.cs")
    assert "JsonSerializer.Serialize(args[k])" in s
