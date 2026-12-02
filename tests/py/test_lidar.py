"""kit/lidar/lidar_products.py on a synthetic tile: one gable-roof box on a sloped plane.

The script runs through `uv run` (PEP 723 deps), so these tests also prove the inline dependency block resolves.
Needs only laspy + numpy in the test interpreter, to write the fixture.
"""
import csv
import json
import os
import shutil
import subprocess

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SCRIPT = os.path.join(REPO, "src", "profiles", "ec-model", ".standards", "ec-model", "kit", "lidar", "lidar_products.py")
UV = shutil.which("uv")

# (epsg, metres per CRS unit, origin x, origin y)
CASES = {
    "utm10n-metres": (32610, 1.0, 560000.0, 4180000.0),
    "ca4-feet": (2228, 1200 / 3937, 5860000.0, 2190000.0),
}
EAVE_FT, RIDGE_FT = 10.0, 14.0
BOX_FT = (40.0, 30.0)  # length (x) and width (y)


def make_tile(path, m_per_unit, ox, oy):
    import laspy
    k = 1.0 / m_per_unit  # CRS units per metre
    ft = 0.3048 / m_per_unit  # CRS units per foot
    rng = np.random.default_rng(7)
    half = 60.0  # metres either side of the origin
    gx, gy = np.meshgrid(np.arange(-half, half, 0.5), np.arange(-half, half, 0.5))
    gx = gx.ravel() + rng.uniform(-.1, .1, gx.size); gy = gy.ravel() + rng.uniform(-.1, .1, gy.size)
    ground = lambda x, y: 100.0 + 0.01 * x + 0.005 * y  # metres of elevation, gentle slope
    # drop ground under the building: a lidar tile has none there
    bl, bw = BOX_FT[0] * 0.3048, BOX_FT[1] * 0.3048
    keep = ~((np.abs(gx) < bl / 2) & (np.abs(gy) < bw / 2))
    gx, gy = gx[keep], gy[keep]
    gz = ground(gx, gy)
    rx, ry = np.meshgrid(np.arange(-bl / 2, bl / 2, 0.25), np.arange(-bw / 2, bw / 2, 0.25))
    rx = rx.ravel(); ry = ry.ravel()
    rise = (EAVE_FT + (RIDGE_FT - EAVE_FT) * (1 - np.abs(ry) / (bw / 2))) * 0.3048
    rz = ground(rx, ry) + rise
    x = np.r_[gx, rx]; y = np.r_[gy, ry]; z = np.r_[gz, rz]
    cls = np.r_[np.full(gx.size, 2, "u1"), np.full(rx.size, 1, "u1")]
    hdr = laspy.LasHeader(point_format=1, version="1.2")
    hdr.scales = [0.001, 0.001, 0.001]
    hdr.offsets = [ox, oy, 0.0]
    las = laspy.LasData(hdr)
    las.x = ox + x * k; las.y = oy + y * k; las.z = z * k
    las.classification = cls
    las.return_number = np.ones(x.size, "u1"); las.number_of_returns = np.ones(x.size, "u1")
    las.write(path)
    # parcel: a 80 m square around the building, in the same CRS
    p = 40.0 * k
    ring = [[ox - p, oy - p], [ox + p, oy - p], [ox + p, oy + p], [ox - p, oy + p], [ox - p, oy - p]]
    return {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [ring]}}, ft


@pytest.fixture(params=sorted(CASES))
def products(request, tmp_path):
    if UV is None:
        pytest.skip("uv not on PATH")
    epsg, mpu, ox, oy = CASES[request.param]
    tiles = tmp_path / "tiles"; tiles.mkdir()
    parcel, _ = make_tile(str(tiles / "tile.laz"), mpu, ox, oy)
    pf = tmp_path / "parcel.geojson"; pf.write_text(json.dumps(parcel))
    out = tmp_path / "out"
    r = subprocess.run([UV, "run", "--script", SCRIPT, "--parcel", str(pf), "--parcel-epsg", str(epsg),
                        "--epsg", str(epsg), "--laz", str(tiles), "--out", str(out)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    return out


def test_one_footprint_with_ridge_within_half_foot(products):
    gj = json.loads((products / "footprints.geojson").read_text())
    assert len(gj["features"]) == 1
    rows = list(csv.DictReader(open(products / "buildings.csv", encoding="utf-8")))
    assert len(rows) == 1
    b = rows[0]
    assert b["source"] == "lidar"
    assert abs(float(b["ridge_ft"]) - RIDGE_FT) <= 0.5
    assert abs(float(b["eave_ft"]) - EAVE_FT) <= 1.0
    assert abs(float(b["length_ft"]) - BOX_FT[0]) <= 5.0  # the mask dilates one cell per side
    assert abs(float(b["width_ft"]) - BOX_FT[1]) <= 5.0
    assert abs(float(b["long_axis_az_deg"]) - 90.0) <= 3.0  # the long side runs east-west


def test_other_products_written(products):
    assert (products / "dem.tif").stat().st_size > 0
    assert json.loads((products / "contours.geojson").read_text())["features"]
    assert (products / "trees.csv").exists()
    s = json.loads((products / "summary.json").read_text())
    assert s["buildings_lidar"] == 1 and s["footprints"] == 1


# --- SB-P8: a FeatureCollection --parcel gives every building and tree a parcel_id -------------------------------------

def make_two_box_tile(path, ox, oy):
    """Two 40x30 ft gable boxes 60 m apart (UTM metres), one in each of two square parcels."""
    import laspy
    rng = np.random.default_rng(11)
    centres = (-30.0, 30.0)
    gx, gy = np.meshgrid(np.arange(-70, 70, 0.5), np.arange(-40, 40, 0.5))
    gx = gx.ravel() + rng.uniform(-.1, .1, gx.size); gy = gy.ravel() + rng.uniform(-.1, .1, gy.size)
    bl, bw = BOX_FT[0] * 0.3048, BOX_FT[1] * 0.3048
    keep = np.ones(gx.size, bool)
    for c in centres:
        keep &= ~((np.abs(gx - c) < bl / 2) & (np.abs(gy) < bw / 2))
    gx, gy = gx[keep], gy[keep]
    gz = 100.0 + 0.0 * gx
    xs, ys, zs = [gx], [gy], [gz]
    rx, ry = np.meshgrid(np.arange(-bl / 2, bl / 2, 0.25), np.arange(-bw / 2, bw / 2, 0.25))
    rx = rx.ravel(); ry = ry.ravel()
    rise = (EAVE_FT + (RIDGE_FT - EAVE_FT) * (1 - np.abs(ry) / (bw / 2))) * 0.3048
    for c in centres:
        xs.append(rx + c); ys.append(ry); zs.append(100.0 + rise)
    x, y, z = np.concatenate(xs), np.concatenate(ys), np.concatenate(zs)
    cls = np.r_[np.full(gx.size, 2, "u1"), np.full(rx.size * 2, 1, "u1")]
    hdr = laspy.LasHeader(point_format=1, version="1.2")
    hdr.scales = [0.001, 0.001, 0.001]
    hdr.offsets = [ox, oy, 0.0]
    las = laspy.LasData(hdr)
    las.x = ox + x; las.y = oy + y; las.z = z
    las.classification = cls
    las.return_number = np.ones(x.size, "u1"); las.number_of_returns = np.ones(x.size, "u1")
    las.write(path)

    def sq(cx):
        return [[ox + cx - 25, oy - 25], [ox + cx + 25, oy - 25], [ox + cx + 25, oy + 25], [ox + cx - 25, oy + 25], [ox + cx - 25, oy - 25]]
    return sq(centres[0]), sq(centres[1])


def run_two_parcels(tmp_path, props_w, props_e):
    if UV is None:
        pytest.skip("uv not on PATH")
    ox, oy = 560000.0, 4180000.0
    tiles = tmp_path / "tiles"; tiles.mkdir()
    west, east = make_two_box_tile(str(tiles / "tile.laz"), ox, oy)
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": props_w, "geometry": {"type": "Polygon", "coordinates": [west]}},
        {"type": "Feature", "properties": props_e, "geometry": {"type": "Polygon", "coordinates": [east]}}]}
    pf = tmp_path / "parcels.geojson"; pf.write_text(json.dumps(fc))
    out = tmp_path / "out"
    r = subprocess.run([UV, "run", "--script", SCRIPT, "--parcel", str(pf), "--parcel-epsg", "32610",
                        "--epsg", "32610", "--laz", str(tiles), "--out", str(out)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    return list(csv.DictReader(open(out / "buildings.csv", encoding="utf-8"))), out


def test_featurecollection_parcel_gives_buildings_parcel_id(tmp_path):
    rows, _ = run_two_parcels(tmp_path, {"apn": "111-001"}, {"apn": "222-002"})
    assert len(rows) == 2
    by_x = sorted(rows, key=lambda r: float(r["cx"]))
    assert [r["parcel_id"] for r in by_x] == ["111-001", "222-002"]


def test_parcel_id_falls_back_to_id_then_index(tmp_path):
    rows, out = run_two_parcels(tmp_path, {"id": "west"}, {})
    by_x = sorted(rows, key=lambda r: float(r["cx"]))
    assert [r["parcel_id"] for r in by_x] == ["west", "1"]
    assert "parcel_id" in open(out / "trees.csv", encoding="utf-8").readline()


# --- SB-E6: rect_fill, ridge_offset_ft, overview.png on synthetic masks ------------------------------------------------

def make_roof_tile(path, inside, rise_ft, ox=560000.0, oy=4180000.0, span=(-30.0, 30.0)):
    """Flat-ground UTM tile with one roof. `inside(x_ft, y_ft)` is the roof mask, `rise_ft(x_ft, y_ft)` its height."""
    import laspy
    rng = np.random.default_rng(5)
    f = 0.3048
    g = np.arange(span[0], span[1], 0.5)
    gx, gy = np.meshgrid(g, g)
    gx = gx.ravel() + rng.uniform(-.1, .1, gx.size); gy = gy.ravel() + rng.uniform(-.1, .1, gy.size)
    keep = ~inside(gx / f, gy / f)
    gx, gy = gx[keep], gy[keep]
    rx, ry = np.meshgrid(np.arange(span[0], span[1], 0.25), np.arange(span[0], span[1], 0.25))
    rx, ry = rx.ravel(), ry.ravel()
    m = inside(rx / f, ry / f)
    rx, ry = rx[m], ry[m]
    x = np.r_[gx, rx]; y = np.r_[gy, ry]
    z = np.r_[np.full(gx.size, 100.0), 100.0 + rise_ft(rx / f, ry / f) * f]
    cls = np.r_[np.full(gx.size, 2, "u1"), np.full(rx.size, 1, "u1")]
    hdr = laspy.LasHeader(point_format=1, version="1.2")
    hdr.scales = [0.001] * 3
    hdr.offsets = [ox, oy, 0.0]
    las = laspy.LasData(hdr)
    las.x = ox + x; las.y = oy + y; las.z = z
    las.classification = cls
    las.return_number = np.ones(x.size, "u1"); las.number_of_returns = np.ones(x.size, "u1")
    las.write(path)
    p = 35.0
    ring = [[ox - p, oy - p], [ox + p, oy - p], [ox + p, oy + p], [ox - p, oy + p], [ox - p, oy - p]]
    return {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [ring]}}


def run_roof(tmp_path, inside, rise_ft):
    if UV is None:
        pytest.skip("uv not on PATH")
    tiles = tmp_path / "tiles"; tiles.mkdir()
    pf = tmp_path / "parcel.geojson"
    pf.write_text(json.dumps(make_roof_tile(str(tiles / "t.laz"), inside, rise_ft)))
    out = tmp_path / "out"
    r = subprocess.run([UV, "run", "--script", SCRIPT, "--parcel", str(pf), "--parcel-epsg", "32610",
                        "--epsg", "32610", "--laz", str(tiles), "--out", str(out)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    rows = list(csv.DictReader(open(out / "buildings.csv", encoding="utf-8")))
    return rows, out


def gable(off_ft):
    """40x30 ft box (long axis east-west), ridge `off_ft` north of the centre line, eave 10 ft, ridge 14 ft."""
    inside = lambda x, y: (np.abs(x) < 20) & (np.abs(y) < 15)

    def rise(x, y):
        d = np.where(y >= off_ft, 15 - off_ft, 15 + off_ft)
        return EAVE_FT + (RIDGE_FT - EAVE_FT) * (1 - np.abs(y - off_ft) / d)
    return inside, rise


def test_l_shaped_roof_has_low_rect_fill(tmp_path):
    inside = lambda x, y: (((x > -20) & (x < 20) & (y > -8) & (y < 8)) | ((x > -20) & (x < -4) & (y >= 8) & (y < 30)))
    rows, _ = run_roof(tmp_path, inside, lambda x, y: np.full(x.shape, 10.0))
    assert len(rows) == 1
    assert float(rows[0]["rect_fill"]) < 0.8


def test_plain_box_has_high_rect_fill_and_centred_ridge(tmp_path):
    rows, _ = run_roof(tmp_path, *gable(0.0))
    assert float(rows[0]["rect_fill"]) > 0.9
    assert abs(float(rows[0]["ridge_offset_ft"])) <= 0.5


@pytest.mark.parametrize("off", [4.0, -4.0])
def test_off_centre_gable_ridge_offset_within_half_foot(tmp_path, off):
    rows, _ = run_roof(tmp_path, *gable(off))
    assert abs(float(rows[0]["long_axis_az_deg"]) - 90.0) <= 3.0
    assert abs(float(rows[0]["ridge_offset_ft"]) - off) <= 0.5  # + = north of the east-west axis (left of it)


def test_overview_png_written(tmp_path):
    _, out = run_roof(tmp_path, *gable(0.0))
    png = out / "overview.png"
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and png.stat().st_size > 5000
