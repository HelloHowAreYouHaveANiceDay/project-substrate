"""P5: run.py --allow-no-doc + root-resolved log; build_package skips unreadable PDFs; `plan` doc type."""
import json
import os
import sys

import pytest

CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "profiles", "project-core",
                    ".standards", "project-core")
sys.path.insert(0, os.path.join(CORE, "kit"))
sys.path.insert(0, os.path.join(CORE, "reference"))

import run as runner  # noqa: E402
import build_package as bp  # noqa: E402
import check_reference as cr  # noqa: E402


def _fake(stdout="{}"):
    return lambda cmd: {"cmd": cmd, "code": 0, "seconds": 0.1, "stdout": stdout, "stderr": ""}


def test_allow_no_doc_passthrough(capsys):
    assert runner.main(["s.cs", "--instance", "7", "--allow-no-doc", "--print"]) == 0
    assert "--allow-no-doc" in capsys.readouterr().out
    runner.main(["s.cs", "--instance", "7", "--print"])
    assert "--allow-no-doc" not in capsys.readouterr().out


def test_relative_log_resolves_against_project_root(tmp_path, monkeypatch, capsys):
    (tmp_path / "project.json").write_text("{}")
    sub = tmp_path / "work" / "deep"
    sub.mkdir(parents=True)
    monkeypatch.chdir(sub)
    assert runner.main(["s.cs", "--instance", "7"], runner=_fake('{"ok": true}')) == 0
    log = tmp_path / "model" / "out" / "run.log.jsonl"
    assert log.is_file()
    assert not (sub / "model").exists()
    assert str(log).replace("\\", "/") in capsys.readouterr().out.replace("\\", "/")


def test_relative_log_without_project_root_uses_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    runner.main(["s.cs", "--instance", "7"], runner=_fake())
    assert (tmp_path / "model" / "out" / "run.log.jsonl").is_file()


def test_plan_doc_type_is_in_the_standard():
    std, _ = cr.resolve_standard(os.path.abspath(os.sep), None)
    assert "plan" in std["doc_types"]


def _project(tmp_path, ids):
    root = tmp_path / "proj"
    (root / "reference").mkdir(parents=True)
    cols = ["id", "title", "date", "issuer", "doc_type", "kind", "source_url", "retrieved", "local_path", "terms",
            "supports", "status", "tier"]
    lines = [",".join(cols)]
    for i in ids:
        p = root / "reference" / f"{i}.pdf"
        p.write_bytes(b"%PDF-" + i.encode())
        lines.append(",".join([i, "T " + i, "2026-01-01", "self", "report", "doc", "", "", f"reference/{i}.pdf",
                               "public", "x", "verified", "A"]))
    (root / "reference" / "manifest.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return root


@pytest.fixture
def stub_bim(monkeypatch):
    calls = []

    def fake(*args):
        calls.append(args)
        if args[0] == "info" and "BAD" in args[1]:
            raise SystemExit("bim pdf failed (1): xRefTable error")
        if args[0] == "info":
            return {"pages": 2}
        return {}

    monkeypatch.setattr(bp, "bim", fake)
    # file-producing steps: make `--out` targets exist
    real_copy = bp.shutil.copyfile
    return calls


def _std_ok(monkeypatch):
    pass


def test_unreadable_pdf_is_skipped_not_fatal(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, ["R001", "R045BAD", "R002"])
    calls = []

    def fake(*args):
        calls.append(args)
        if args[0] == "info" and "BAD" in args[1]:
            raise bp.PdfError("xRefTable error")
        if args[0] == "info":
            return {"pages": 2}
        out = args[args.index("--out") + 1] if "--out" in args else None
        if out:
            open(out, "wb").write(b"%PDF-out")
        return {}

    monkeypatch.setattr(bp, "bim", fake)
    out = tmp_path / "pkg.pdf"
    bp.main([str(root), "--out", str(out), "--keep-work"])
    summary = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert summary["skipped"] == 1 and summary["paginated"] == 2
    merge = [c for c in calls if c[:2] == ("page", "merge")][0]
    assert not any("BAD" in p for p in json.loads(merge[2]))
    idx = (root / "work" / "package" / "index.html").read_text(encoding="utf-8")
    assert "not paginated: unreadable PDF (xRefTable error)" in idx


def test_strict_keeps_the_abort(tmp_path, monkeypatch):
    root = _project(tmp_path, ["R001", "R045BAD"])

    def fake(*args):
        if args[0] == "info" and "BAD" in args[1]:
            raise bp.PdfError("xRefTable error")
        return {"pages": 1}

    monkeypatch.setattr(bp, "bim", fake)
    with pytest.raises(SystemExit):
        bp.main([str(root), "--out", str(tmp_path / "p.pdf"), "--strict"])
