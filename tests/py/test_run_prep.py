"""W6: run.py --no-transaction / --quiet, and kit/prep_polygons.py."""
import json
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "profiles",
                                "project-core", ".standards", "project-core", "kit"))

import run as runner


# ---------- run.py ----------

def test_no_transaction_passthrough(capsys):
    assert runner.main(["s.cs", "--instance", "7", "--no-transaction", "--print"]) == 0
    out = capsys.readouterr().out
    assert "--no-transaction" in out and "--instance 7" in out


def test_no_transaction_default_off(capsys):
    runner.main(["s.cs", "--instance", "7", "--print"])
    assert "--no-transaction" not in capsys.readouterr().out


def test_no_transaction_refused_with_rollback_first(capsys):
    with pytest.raises(SystemExit):
        runner.main(["s.cs", "--instance", "7", "--no-transaction", "--rollback-first", "--print"])
    assert "no-transaction" in capsys.readouterr().err


def test_no_transaction_refused_with_many_elements():
    with pytest.raises(SystemExit):
        runner.main(["s.cs", "--instance", "7", "--no-transaction", "--elements", "50", "--print"])


def _fake(stdout):
    return lambda cmd: {"cmd": cmd, "code": 0, "seconds": 0.1, "stdout": stdout, "stderr": ""}


def test_quiet_prints_summary_and_logs_full_reply(tmp_path, capsys):
    big = json.dumps({"ok": True, "created": 12, "failed": 0, "ids": list(range(200000))})
    log = tmp_path / "run.log.jsonl"
    assert runner.main(["s.cs", "--instance", "7", "--quiet", "--log", str(log)], runner=_fake(big)) == 0
    out = capsys.readouterr().out
    assert len(out) < 2048
    assert "ok" in out and "created=12" in out and "ids" not in out
    assert len(log.read_text()) > 100000  # the full reply is in the log


def test_quiet_reports_errors(tmp_path, capsys):
    reply = json.dumps({"ok": False, "failed": 2, "errors": ["boom 1", "boom 2"], "log": ["x"] * 5000})
    runner.main(["s.cs", "--instance", "7", "--quiet", "--log", str(tmp_path / "l")], runner=_fake(reply))
    out = capsys.readouterr().out
    assert len(out) < 2048 and "boom 1" in out and "failed=2" in out


def test_quiet_non_json_is_truncated(tmp_path, capsys):
    runner.main(["s.cs", "--instance", "7", "--quiet", "--log", str(tmp_path / "l")], runner=_fake("x" * 50000))
    assert len(capsys.readouterr().out) < 2048


def test_default_still_echoes(tmp_path, capsys):
    runner.main(["s.cs", "--instance", "7", "--log", str(tmp_path / "l")], runner=_fake("hello"))
    assert capsys.readouterr().out == "hello"


# ---------- prep_polygons ----------

pytest.importorskip("shapely")
from shapely.geometry import Polygon  # noqa: E402

import prep_polygons as pp  # noqa: E402


def _blob(n=1701, r=500.0):
    pts = [(r * math.cos(2 * math.pi * i / n) * (1 + 0.01 * math.sin(7 * i)),
            r * math.sin(2 * math.pi * i / n) * (1 + 0.01 * math.sin(7 * i))) for i in range(n)]
    return Polygon(pts)


def test_big_polygon_split_under_cap_area_kept():
    poly = _blob()
    assert pp.vertex_count(poly) == 1701
    parts = pp.prep(poly, 1.0, 150)
    assert len(parts) > 1
    assert all(pp.vertex_count(p) <= 150 for p in parts)
    total = sum(p.area for p in parts)
    assert abs(total - poly.area) / poly.area < 0.005


def test_small_polygon_untouched():
    sq = Polygon([(0, 0), (100, 0), (100, 100), (0, 100)])
    parts = pp.prep(sq, 1.0, 150)
    assert len(parts) == 1 and abs(parts[0].area - 10000) < 1e-6


def test_parts_do_not_overlap():
    parts = pp.prep(_blob(), 1.0, 150)
    total = sum(p.area for p in parts)
    from shapely.ops import unary_union
    assert abs(unary_union(parts).area - total) / total < 1e-6


def test_cli_roundtrip(tmp_path, capsys):
    src, dst = tmp_path / "in.geojson", tmp_path / "out.geojson"
    src.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"type": "paving"}, "geometry": json.loads(json.dumps(_blob().__geo_interface__))}]}))
    assert pp.main([str(src), str(dst), "--max-vertices", "150"]) == 0
    res = json.loads(dst.read_text())
    assert len(res["features"]) > 1
    assert all(f["properties"] == {"type": "paving"} for f in res["features"])
    assert "split" in capsys.readouterr().out
