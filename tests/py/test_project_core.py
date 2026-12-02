import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PC = os.path.join(HERE, "..", "..", "src", "profiles", "project-core", ".standards", "project-core")
sys.path.insert(0, os.path.join(PC, "export"))
sys.path.insert(0, os.path.join(PC, "kit"))
sys.path.insert(0, PC)

import check_export as ce  # noqa: E402
import check_project as cp  # noqa: E402
import contact  # noqa: E402
import render_pdf  # noqa: E402
import run as runner  # noqa: E402


# ---------- check_export: set order, page labels, media box, raster ----------

def test_set_numbers_accepts_strings_and_objects():
    spec = {"sheet": {"set": ["G-001", {"number": "A-101", "name": "Plan"}]}}
    assert ce.set_numbers(spec) == ["G-001", "A-101"]


def test_set_order_ok():
    assert ce.check_set_order(["G-001", "A-101"], ["G-001", "A-101"])["ok"]


def test_set_order_reports_missing_extra_and_misorder():
    r = ce.check_set_order(["A-101", "G-001", "Z-9"], ["G-001", "A-101", "C-1"])
    assert not r["ok"]
    assert r["missing"] == ["C-1"] and r["extra"] == ["Z-9"]
    assert r["first_misordered_index"] == 0


def test_page_labels_empty_expectation_is_skipped():
    assert ce.check_page_labels(["1", "2"], [])["ok"]


def test_page_labels_mismatch():
    r = ce.check_page_labels(["G-001", "A-102"], ["G-001", "A-101"])
    assert not r["ok"] and r["bad"] == [{"page": 2, "label": "A-102", "expected": "A-101"}]


def test_media_box_tolerance():
    assert ce.check_media_box([[1224.0, 792.0]], [1224, 792], 1.0)["ok"]
    assert ce.check_media_box([[1224.0, 792.0], [612.0, 792.0]], [1224, 792], 1.0)["bad_pages"] == [2]


def test_raster_waivers_skip_pages():
    assert not ce.check_raster([0, 1], 0)["ok"]
    assert ce.check_raster([0, 1], 0, waived_pages={2})["ok"]


def test_check_export_end_to_end_on_a_generated_pdf(tmp_path):
    import pymupdf
    pdf = tmp_path / "p.pdf"
    doc = pymupdf.open()
    doc.new_page(width=1224, height=792)
    doc.new_page(width=1224, height=792)
    doc.save(str(pdf))
    spec = tmp_path / "standard.json"
    spec.write_text(json.dumps({"export": {"media_box_pt": [1224, 792], "media_box_tol_pt": 1, "raster_images_per_page": 0}}))
    assert ce.main(["--spec", str(spec), "--pdf", str(pdf)]) == 0
    spec.write_text(json.dumps({"export": {"media_box_pt": [792, 612], "media_box_tol_pt": 1, "raster_images_per_page": 0}}))
    assert ce.main(["--spec", str(spec), "--pdf", str(pdf)]) == 1


def test_check_export_resolves_the_extends_chain(tmp_path):
    # The export settings live in the firm file a project's standard.json extends (found by the X5 smoke: KeyError 'export').
    import pymupdf
    pdf = tmp_path / "p.pdf"
    doc = pymupdf.open()
    doc.new_page(width=1224, height=792)
    doc.save(str(pdf))
    (tmp_path / "firm.json").write_text(json.dumps({"export": {"media_box_pt": [1224, 792], "media_box_tol_pt": 1, "raster_images_per_page": 0},
                                                      "sheet": {"set": [], "set_order": ["G"]}}))
    (tmp_path / "standard.json").write_text(json.dumps({"extends": "firm.json", "sheet": {"set": ["G-000"]}}))
    assert ce.load_spec(str(tmp_path / "standard.json"))["export"]["media_box_pt"] == [1224, 792]
    assert ce.load_spec(str(tmp_path / "standard.json"))["sheet"] == {"set": ["G-000"], "set_order": ["G"]}
    assert ce.main(["--spec", str(tmp_path / "standard.json"), "--pdf", str(pdf)]) == 0


def test_check_export_takes_the_media_box_from_the_layout_size(tmp_path):
    import pymupdf
    pdf = tmp_path / "p.pdf"
    doc = pymupdf.open()
    doc.new_page(width=1224, height=792)
    doc.save(str(pdf))
    std = {"layout": "ansi-b", "sheet": {"sizes": {"ansi-b": {"media_box_pt": [1224, 792]}, "arch-d": {"media_box_pt": [2592, 1728]}}},
           "export": {"media_box_tol_pt": 0.5, "raster_images_per_page": 0}}
    (tmp_path / "standard.json").write_text(json.dumps(std))
    assert ce.main(["--spec", str(tmp_path / "standard.json"), "--pdf", str(pdf)]) == 0
    std["layout"] = "arch-d"
    (tmp_path / "standard.json").write_text(json.dumps(std))
    assert ce.main(["--spec", str(tmp_path / "standard.json"), "--pdf", str(pdf)]) == 1


# ---------- check_project ----------

def make_project(tmp_path, **pj):
    for d in ["reference/" + a for a in cp.AREAS] + ["work", "model", "issued"]:
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    (tmp_path / "project.json").write_text(json.dumps({"name": "demo", "model": "model/rvt/demo.rvt", **pj}))
    return str(tmp_path)


def test_check_project_clean(tmp_path):
    assert cp.check(make_project(tmp_path)) == []


@pytest.mark.parametrize("model", ["C:" + "/models/x.rvt", "/abs/x.rvt", "../x.rvt", "~/x.rvt"])
def test_check_project_rejects_absolute_or_escaping_model(tmp_path, model):
    errs = cp.check(make_project(tmp_path, model=model))
    assert any("relative" in e for e in errs)


def test_check_project_missing_tree_and_file(tmp_path):
    assert cp.check(str(tmp_path)) == ["project.json: missing"]
    root = make_project(tmp_path)
    os.rmdir(os.path.join(root, "issued"))
    assert any("issued" in e for e in cp.check(root))


# ---------- kit: run.py ----------

def test_run_pins_instance_timeout_and_dialogs():
    cmd = runner.build_cmd("rv1", "s.cs", 300, "@a.json")
    assert cmd[:5] == ["bim", "revit", "exec", "--instance", "rv1"]
    assert "--dismiss-stale-dialogs" in cmd and cmd[cmd.index("--timeout") + 1] == "300"
    assert cmd[cmd.index("--args-json") + 1] == "@a.json"


def test_run_requires_instance(capsys):
    with pytest.raises(SystemExit):
        runner.main(["s.cs"])


def test_run_rollback_first_stops_when_the_dry_run_fails(tmp_path):
    calls = []

    def fake(cmd):
        calls.append(cmd)
        return {"cmd": cmd, "code": 3 if "--rollback" in cmd else 0, "seconds": 0, "stdout": "", "stderr": "boom"}

    log = tmp_path / "l.jsonl"
    code = runner.main(["s.cs", "--instance", "rv1", "--rollback-first", "--log", str(log)], runner=fake)
    assert code == 3 and len(calls) == 1
    assert json.loads(log.read_text().splitlines()[0])["step"] == "rollback"


def test_run_rollback_first_then_real(tmp_path):
    calls = []

    def fake(cmd):
        calls.append(cmd)
        return {"cmd": cmd, "code": 0, "seconds": 0, "stdout": "", "stderr": ""}

    assert runner.main(["s.cs", "--instance", "rv1", "--rollback-first", "--log", str(tmp_path / "l")], runner=fake) == 0
    assert ["--rollback" in c for c in calls] == [True, False]


# ---------- kit: render_pdf.py and contact.py ----------

def test_render_then_contact(tmp_path):
    import pymupdf
    pdf = tmp_path / "p.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page(width=300, height=200)
    doc.save(str(pdf))
    out = tmp_path / "r"
    files = render_pdf.render(str(pdf), str(out), dpi=40, pages="1,3")
    assert [os.path.basename(f) for f in files] == ["p01.png", "p03.png"]
    names = contact.build(str(out), str(out / "contact.png"), cols=2, tile=120)
    assert names == ["p01.png", "p03.png"] and (out / "contact.png").stat().st_size > 0
    assert contact.list_images(str(out)) == ["p01.png", "p03.png"]  # contact.png is not re-tiled


def test_render_rejects_out_of_range(tmp_path):
    with pytest.raises(SystemExit):
        render_pdf.parse_pages("9", 3)
