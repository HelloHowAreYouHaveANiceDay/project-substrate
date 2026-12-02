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
