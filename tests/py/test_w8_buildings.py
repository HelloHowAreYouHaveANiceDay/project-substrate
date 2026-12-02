"""W8: kit/prep_buildings.py (pure geometry) and the string-level checks of shell_from_footprint.cs / key_schedule_fill.cs."""
import json
import math
import os
import re
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
KIT = os.path.join(REPO, "src", "profiles", "ec-model", ".standards", "ec-model", "kit")
sys.path.insert(0, KIT)


def read(name):
    with open(os.path.join(KIT, name), encoding="utf-8") as f:
        return f.read()


def rect(cx, cy, length, width, deg):
    """Corners of a length x width rectangle rotated deg CCW from +X about (cx, cy)."""
    a = math.radians(deg)
    u, v = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    return [[cx + u[0] * s + v[0] * t, cy + u[1] * s + v[1] * t]
            for s, t in ((length / 2, -width / 2), (length / 2, width / 2), (-length / 2, width / 2), (-length / 2, -width / 2))]


def bld(i, cx, cy, length, width, deg, **kw):
    d = dict(id=i, outline=rect(cx, cy, length, width, deg), ground=100.0, eave=9.0, ridge=15.0, roof="gable", units=1)
    d.update(kw)
    return d


def test_min_area_rect_recovers_rotated_rects():
    import prep_buildings as pb
    for deg, L, W in ((45, 52.0, 26.0), (135, 40.0, 30.0), (20, 61.5, 24.25)):
        r = pb.min_area_rect([tuple(p) for p in rect(500, 800, L, W, deg)])
        assert abs(r["len"] - L) < 0.01 and abs(r["wid"] - W) < 0.01
        assert abs(r["azimuth"] - deg) < 0.01 or abs(r["azimuth"] - (deg % 180)) < 0.01


def test_min_area_rect_ignores_jitter_inside_hull():
    import prep_buildings as pb
    pts = [tuple(p) for p in rect(0, 0, 50, 20, 30)]
    pts.insert(1, (pts[0][0] * 0.5 + pts[1][0] * 0.5 + 0.05, pts[0][1] * 0.5 + pts[1][1] * 0.5 - 0.05))
    r = pb.min_area_rect(pts)
    assert abs(r["len"] - 50) < 0.2 and abs(r["wid"] - 20) < 0.2


def test_row_ridge_and_bbox_match_input_within_001():
    import prep_buildings as pb
    rows = pb.prep([bld("A1", 500, 800, 52.0, 26.0, 45, ridge=16.5), bld("A2", 700, 900, 40.0, 30.0, 135, ridge=14.0, eave=8.0)])
    assert len(rows) == 2
    for row, (L, W, ridge, eave) in zip(rows, ((52.0, 26.0, 16.5, 9.0), (40.0, 30.0, 14.0, 8.0))):
        assert abs(row["len"] - L) < 0.01 and abs(row["wid"] - W) < 0.01
        assert abs(row["eave"] + row["slope"] * row["wid"] / 2 - ridge) < 0.01
        assert abs(row["run_in_12"] - 12 * (ridge - eave) / (W / 2)) < 0.01
    assert abs(rows[0]["azimuth"] - 45) < 0.01 and abs(rows[1]["azimuth"] - 135) < 0.01
    assert rows[0]["slope"] != rows[1]["slope"]


def test_row_wall_inset_and_corner_order():
    import prep_buildings as pb
    row = pb.prep([bld("A1", 0, 0, 50, 20, 0)], inset=1.75)[0]
    xs = [p[0] for p in row["walls"]]; ys = [p[1] for p in row["walls"]]
    assert abs((max(xs) - min(xs)) - (50 - 3.5)) < 0.01 and abs((max(ys) - min(ys)) - (20 - 3.5)) < 0.01
    # edges 1 and 3 are the long edges (the gable ridge runs along them)
    r = row["roof"]
    d = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])
    assert d(r[1], r[2]) > d(r[0], r[1]) and d(r[3], r[0]) > d(r[2], r[3])


def test_units_split_parties_and_rooms():
    import prep_buildings as pb
    row = pb.prep([bld("D", 0, 0, 60, 24, 0, units=3)])[0]
    assert len(row["party"]) == 2 and len(row["room_pts"]) == 3
    assert row["room_pts"][0][0] != row["room_pts"][2][0]
    one = pb.prep([bld("S", 0, 0, 60, 24, 0)])[0]
    assert one["party"] == [] and len(one["room_pts"]) == 1


def test_a_end_rule_is_stable():
    import prep_buildings as pb
    ew = pb.prep([bld("E", 0, 0, 50, 20, 0)])[0]
    ns = pb.prep([bld("N", 0, 0, 50, 20, 90)])[0]
    assert ew["uA"][0] < 0          # east-west axis: A end is west
    assert ns["uA"][1] > 0          # otherwise: A end is north


def test_pitch_overrides_ridge_and_flat_has_no_slope():
    import prep_buildings as pb
    row = pb.prep([bld("P", 0, 0, 50, 24, 0, pitch_in_12=6)])[0]
    assert abs(row["slope"] - 0.5) < 1e-4 and abs(row["ridge"] - (row["eave"] + 0.5 * 12)) < 0.01
    flat = pb.prep([bld("F", 0, 0, 50, 24, 0, roof="flat")])[0]
    assert flat["slope"] == 0 and flat["roof_kind"] == "flat"


def test_props_and_comments_pass_through():
    import prep_buildings as pb
    row = pb.prep([bld("A", 0, 0, 50, 20, 0, props={"EC_Zone": "R1", "EC_Notes": "x"})])[0]
    assert row["props"] == {"EC_Zone": "R1", "EC_Notes": "x"}
    assert row["ff"] == row["ground"] + 0.0 or row["ff"] > row["ground"] - 1e-9


def test_polygon_mode_insets_walls():
    pytest.importorskip("shapely")
    import prep_buildings as pb
    L = [[0, 0], [60, 0], [60, 20], [25, 20], [25, 45], [0, 45]]
    row = pb.prep([dict(id="L1", outline=L, ground=0, eave=9, ridge=14, roof="hip", units=1)], shape="polygon", inset=1.0)[0]
    assert row["shape"] == "polygon" and len(row["walls"]) >= 6 and len(row["roof"]) >= 6
    from shapely.geometry import Polygon
    assert Polygon(row["walls"]).area < Polygon(row["roof"]).area
    assert Polygon(row["walls"]).contains(__import__("shapely.geometry", fromlist=["Point"]).Point(row["room_pts"][0]))


def test_cli_roundtrip(tmp_path):
    src = tmp_path / "in.json"; out = tmp_path / "out.json"
    src.write_text(json.dumps([bld("A1", 0, 0, 50, 20, 45)]))
    r = subprocess.run([sys.executable, os.path.join(KIT, "prep_buildings.py"), str(src), str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = json.loads(out.read_text())
    assert rows[0]["id"] == "A1" and "1 building" in r.stdout


def test_cli_rejects_bad_outline(tmp_path):
    src = tmp_path / "in.json"; out = tmp_path / "out.json"
    src.write_text(json.dumps([{"id": "X", "outline": [[0, 0], [1, 1]], "ground": 0, "eave": 9, "ridge": 12}]))
    r = subprocess.run([sys.executable, os.path.join(KIT, "prep_buildings.py"), str(src), str(out)], capture_output=True, text=True)
    assert r.returncode != 0 and "X" in r.stderr


# ---- C# scripts: string-level (no Revit here; live check is X-smoke)

def test_shell_script_builds_and_rolls_back_per_building():
    s = read("shell_from_footprint.cs")
    for needle in ("Level.Create", "Floor.Create", "Wall.Create", "NewFootPrintRoof", "SubTransaction", "RollBack",
                   "new ModelCurveArray()", "set_DefinesSlope", "set_SlopeAngle", "NewRoom("):
        assert needle in s, needle


def test_shell_rooms_use_phase_existing():
    s = read("shell_from_footprint.cs")
    assert "Existing" in s and "ROOM_PHASE" in s and "NewRoom(" in s


def test_shell_takes_everything_from_args_and_rows():
    s = read("shell_from_footprint.cs")
    assert 'args.ContainsKey' in s and '"input"' in s
    assert 'Name == "EC-' not in s, "type names come from args with defaults, never hard-wired in a lookup"
    assert "hip" in s and "gable" in s and "flat" in s
    assert "conflict" in s.lower()


def test_shell_dry_and_idempotent():
    s = read("shell_from_footprint.cs")
    assert '"dry"' in s and "already" in s


def test_key_schedule_fill_script():
    s = read("key_schedule_fill.cs")
    assert "InsertRow" in s and "REF_TABLE_ELEM_NAME" in s and "GetSectionData(SectionType.Body)" in s
    assert 'A("csv")' in s and 'A("schedule")' in s


def test_copy_proto_header_points_to_shell_script():
    s = read("copy_proto.cs")
    head = "\n".join(s.splitlines()[:14])
    assert "shell_from_footprint" in head and "identical" in head


def test_no_project_data_in_new_files():
    for n in ("shell_from_footprint.cs", "key_schedule_fill.cs", "prep_buildings.py"):
        s = read(n)
        assert not re.search(r"[A-Za-z]:[\/]", s) and "/Users/" not in s, n


def test_shell_polygon_without_a_sloped_edge_never_floats_a_flat_roof():
    # regression: a polygon whose edges were all shorter than long_edge got no slope edge, and the ridge lift then raised
    # the flat slab to ridge height, above the walls. Slope edges are decided before the walls, all-edges fallback, flat never lifted.
    s = read("shell_from_footprint.cs")
    assert "slopeEdge" in s and "every edge slopes" in s
    assert "if (!anySlope) kind = \"flat\"" in s
    assert s.index("slopeEdge[i] =") < s.index("double topAbs")


# --- SB-P7: --shape auto, polygon party wall and per-half room points --------------------------------------------------

# a Z: two 40x20 bars offset by 20 ft along x, overlapping 20 ft; reflex vertices at (20,20) and (40,20)
Z_OUTLINE = [[0, 0], [40, 0], [40, 20], [60, 20], [60, 40], [20, 40], [20, 20], [0, 20]]
L_OUTLINE = [[0, 0], [60, 0], [60, 20], [20, 20], [20, 60], [0, 60]]  # one reflex vertex
NEAR_RECT = [[0, 0], [60, 0], [60, 20], [30, 21.5], [0, 20]]  # rect_area / outline_area about 1.05


def _auto(outline, units, **kw):
    import prep_buildings as pb
    d = dict(id="Z", outline=outline, ground=100.0, eave=9.0, ridge=15.0, roof="gable", units=units)
    d.update(kw)
    return pb.prep([d], shape="auto")[0]


def _halves(row):
    """Split the wall ring along the party segment (extended 0.5 ft each end); returns the two shapely parts."""
    import math
    from shapely.geometry import LineString, Polygon
    from shapely.ops import split
    (a, b), = row["party"]
    n = math.hypot(b[0] - a[0], b[1] - a[1])
    d = ((b[0] - a[0]) / n * 0.5, (b[1] - a[1]) / n * 0.5)
    cut = LineString([(a[0] - d[0], a[1] - d[1]), (b[0] + d[0], b[1] + d[1])])
    parts = list(split(Polygon(row["walls"]), cut).geoms)
    assert len(parts) == 2
    return parts


def _one_point_per_half(row, parts):
    from shapely.geometry import Point
    assert len(row["room_pts"]) == 2
    for part in parts:
        assert sum(1 for p in row["room_pts"] if part.buffer(0.01).contains(Point(p))) == 1


def test_auto_z_with_two_units_is_polygon_with_party_between_reflex_vertices():
    pytest.importorskip("shapely")
    row = _auto(Z_OUTLINE, 2)
    assert row["shape"] == "polygon" and row["shape_reason"]
    assert len(row["party"]) == 1
    # the party wall runs along the line through the two reflex vertices (20,20)-(40,20), trimmed to the wall centrelines
    (a, b), = row["party"]
    assert abs(a[1] - 20.0) < 0.01 and abs(b[1] - 20.0) < 0.01
    assert 20.0 <= min(a[0], b[0]) < 24.0 and 36.0 < max(a[0], b[0]) <= 40.0
    parts = _halves(row)
    assert abs(parts[0].area - parts[1].area) / max(p.area for p in parts) < 0.10
    _one_point_per_half(row, parts)


def test_auto_l_with_two_units_cuts_into_halves_within_10_percent():
    pytest.importorskip("shapely")
    row = _auto(L_OUTLINE, 2)
    assert row["shape"] == "polygon" and len(row["party"]) == 1
    parts = _halves(row)
    assert abs(parts[0].area - parts[1].area) / max(p.area for p in parts) < 0.10
    _one_point_per_half(row, parts)


def test_auto_near_rect_stays_rect():
    row = _auto(NEAR_RECT, 2)
    assert row["shape"] == "rect" and row["shape_reason"]
    assert len(row["party"]) == 1 and len(row["room_pts"]) == 2


def test_auto_is_the_cli_default(tmp_path):
    pytest.importorskip("shapely")
    src = tmp_path / "in.json"; out = tmp_path / "out.json"
    src.write_text(json.dumps([dict(id="Z", outline=Z_OUTLINE, ground=100.0, eave=9.0, ridge=15.0, units=2)]))
    r = subprocess.run([sys.executable, os.path.join(KIT, "prep_buildings.py"), str(src), str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(out.read_text())[0]["shape"] == "polygon"


def test_explicit_shape_rect_is_forced():
    import prep_buildings as pb
    d = dict(id="Z", outline=Z_OUTLINE, ground=100.0, eave=9.0, ridge=15.0, units=2)
    row = pb.prep([d], shape="rect")[0]
    assert row["shape"] == "rect" and row["shape_reason"] == "forced"
