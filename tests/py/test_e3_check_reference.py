"""E3: check_reference --fix-cells / --suggest-issuers / doc types in errors; PEP 723 headers on kit scripts."""
import ast
import csv
import hashlib
import os
import re
import sys

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
CORE = os.path.join(ROOT, "src", "profiles", "project-core", ".standards", "project-core")
sys.path.insert(0, os.path.join(CORE, "reference"))

import check_reference as cr  # noqa: E402

COLS = ["id", "title", "date", "issuer", "doc_type", "kind", "source_url", "retrieved", "local_path", "terms",
        "supports", "status", "tier", "sha256"]


def _project(tmp_path, name, issuer, doc_type, date="2026-01-01"):
    root = tmp_path / "proj"
    (root / "reference" / "docs").mkdir(parents=True)
    (root / "reference" / "docs" / name).write_bytes(b"%PDF-x")
    row = ["R001", "T", date, issuer, doc_type, "document", "http://x", "2026-01-02", f"reference/docs/{name}",
           "public-record", "x", "active", "T3", hashlib.sha256(b"%PDF-x").hexdigest()]
    with open(root / "reference" / "manifest.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLS)
        w.writerow(row)
    return root


def _cells(root):
    with open(root / "reference" / "manifest.csv", encoding="utf-8", newline="") as f:
        return next(csv.DictReader(f))


def test_fix_cells_dry_run_changes_nothing(tmp_path, capsys):
    root = _project(tmp_path, "2026-01-01_self_report_x.pdf", "self", "staff-rpt")
    cr.main([str(root), "--fix-cells"])
    out = capsys.readouterr().out
    assert "would fix R001: doc_type 'staff-rpt' -> 'report'" in out
    assert _cells(root)["doc_type"] == "staff-rpt"


def test_fix_cells_write_gives_zero_errors(tmp_path, capsys):
    root = _project(tmp_path, "2026-01-01_self_report_x.pdf", "self", "staff-rpt")
    assert cr.main([str(root)]) == 1
    capsys.readouterr()
    assert cr.main([str(root), "--fix-cells", "--write"]) == 0
    assert _cells(root)["doc_type"] == "report"
    assert cr.main([str(root)]) == 0


def test_write_needs_fix_cells(tmp_path):
    root = _project(tmp_path, "2026-01-01_self_report_x.pdf", "self", "report")
    with pytest.raises(SystemExit):
        cr.main([str(root), "--write"])


def test_suggest_issuers_lists_unknown_ids(tmp_path, capsys):
    root = _project(tmp_path, "2026-01-01_ceqanet_report_x.pdf", "ceqanet", "report")
    cr.main([str(root), "--suggest-issuers"])
    out = capsys.readouterr().out
    assert '"ceqanet"' in out and '"issuers"' in out
    assert '"self"' not in out


def test_suggest_issuers_json(tmp_path, capsys):
    root = _project(tmp_path, "2026-01-01_self_report_x.pdf", "self", "report")
    cr.main([str(root), "--suggest-issuers", "--json"])
    assert '"suggested_issuers": []' in capsys.readouterr().out


def test_unknown_doc_type_error_names_the_allowed_ones(tmp_path, capsys):
    root = _project(tmp_path, "2026-01-01_self_staffreport_x.pdf", "self", "report")
    cr.main([str(root)])
    out = capsys.readouterr().out
    assert "unknown doc type 'staffreport' (allowed:" in out and "staff-rpt" in out


THIRD_PARTY = {"pymupdf", "fitz", "pypdf", "shapely", "laspy", "PIL", "numpy"}


def _third_party_imports(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    found = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            found |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            found.add(n.module.split(".")[0])
    return found & THIRD_PARTY


def _kit_scripts():
    for prof in ("project-core", "ec-model"):
        for dp, _, fns in os.walk(os.path.join(ROOT, "src", "profiles", prof)):
            for fn in fns:
                if fn.endswith(".py"):
                    yield os.path.join(dp, fn)


def test_every_kit_script_with_third_party_imports_has_a_pep723_block():
    checked = 0
    for path in _kit_scripts():
        if not _third_party_imports(path):
            continue
        checked += 1
        text = open(path, encoding="utf-8").read()
        m = re.search(r"^# /// script\n((?:#.*\n)+?)# ///$", text, re.M)
        assert m, f"{path}: no PEP 723 block"
        assert "requires-python" in m[1] and "dependencies" in m[1], path
    assert checked >= 5
