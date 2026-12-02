#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = [
#   "laspy[lazrs]==2.5.4",
#   "numpy==2.1.3",
#   "scipy==1.14.1",
#   "rasterio==1.4.3",
#   "shapely==2.0.6",
#   "pyproj==3.7.0",
#   "matplotlib==3.9.2",
# ]
# ///
"""Lidar products for one parcel: DEM, contours, building footprints with eave/ridge heights, trees.

    uv run lidar_products.py --parcel parcel.geojson --epsg 2228 --laz tiles/ --out products/

Inputs
  --parcel    GeoJSON polygon(s) of the parcel (Feature, FeatureCollection or Geometry).
              Assumed WGS84 unless --parcel-epsg says otherwise.
  --epsg      Projected CRS of the LAZ tiles and of all computation (for example the state-plane zone).
              Horizontal and vertical units are taken from the CRS (feet or metres); heights are reported in feet.
  --laz       A directory (or a single file) of LAS/LAZ tiles; --laz-glob narrows it (default *.laz and *.las).
  --footprints  Optional GeoJSON (WGS84) of building outlines from another source. Outlines the lidar mask has no
              match for are added to buildings.csv as `source=external-only`.

Outputs (in --out)
  dem.tif          ground DEM, GeoTIFF, --epsg, z in the tile vertical units
  contours.geojson contour lines, WGS84, `elev_ft` and `major` (every 5th interval)
  footprints.geojson  lidar roof outlines whose centroid is inside the parcel, WGS84, `id` matches buildings.csv
  buildings.csv    one row per building: centroid, size, long-axis azimuth, eave/ridge/ground height (ft),
                   `rect_fill` (outline area / area of its minimum rotated rectangle; 1.0 = a plain rectangle,
                   below about 0.8 = an L, Z, T or other irregular plan) and `ridge_offset_ft` (signed distance of the
                   ridge line from the centre line of the long axis; 0 = centred gable, a saltbox is several feet.
                   Positive = ridge to the left of the long axis read at its azimuth in [0,180); empty when no ridge)
  overview.png     roof-height map of the AOI with the parcel, each footprint labelled with its buildings.csv id, trees
  (both csv files carry `parcel_id`: with a FeatureCollection --parcel, the apn (else id, else index) of the feature
  containing the building/tree centroid; otherwise empty)
  trees.csv        tree tops at least --tree-min-ft tall inside the buffered parcel
  summary.json     counts and the parameters used

Method: ground = class 2 (or the lowest point per cell when the tiles are unclassified). The nDSM mask keeps cells
taller than 5 ft and shorter than 24 ft above the DEM, mostly single-return, with low scatter (this rejects canopy).
Eave is the median height along the roof edge; ridge is the 98th percentile of single-return heights.
"""
import argparse
import csv
import glob
import json
import os
import sys
import warnings

import numpy as np

warnings.filterwarnings("ignore")

M_TO_FT = 3.28083333  # US survey feet per metre; close enough for thresholds
GROUND_SKIP = (2, 7, 9, 17, 18)  # ground, noise, water, bridge deck, high noise


class Ctx:
    """Everything derived from the CLI once: CRS units, thresholds in CRS units, grid."""

    def __init__(self, args, parcel, aoi):
        from pyproj import CRS, Transformer
        crs = CRS.from_epsg(args.epsg)
        self.crs = crs
        self.m_per_unit = float(crs.axis_info[0].unit_conversion_factor)
        self.ft_per_unit = self.m_per_unit * M_TO_FT  # ~1.0 for ftUS CRSs, 3.28 for metre CRSs
        self.parcel = parcel
        self.aoi = aoi
        self.minx, self.miny, self.maxx, self.maxy = aoi.bounds
        self.cell = args.cell_m / self.m_per_unit
        self.to4326 = Transformer.from_crs(crs, 4326, always_xy=True).transform
        self.from4326 = Transformer.from_crs(4326, crs, always_xy=True).transform
        self.nx = int(np.ceil((self.maxx - self.minx) / self.cell))
        self.ny = int(np.ceil((self.maxy - self.miny) / self.cell))

    def u(self, ft):
        """A length in feet as CRS units."""
        return ft / self.ft_per_unit

    def ft(self, units):
        return units * self.ft_per_unit

    def sq_u(self, sqft):
        return sqft / (self.ft_per_unit ** 2)

    def transform(self):
        from rasterio.transform import from_origin
        return from_origin(self.minx, self.miny + self.ny * self.cell, self.cell, self.cell)


def read_geojson_geoms(path):
    from shapely.geometry import shape
    from shapely.ops import unary_union
    with open(path, encoding="utf-8") as f:
        gj = json.load(f)
    if gj.get("type") == "FeatureCollection":
        geoms = [shape(x["geometry"]) for x in gj["features"] if x.get("geometry")]
    elif gj.get("type") == "Feature":
        geoms = [shape(gj["geometry"])]
    else:
        geoms = [shape(gj)]
    if not geoms:
        raise SystemExit(f"{path}: no geometry")
    return unary_union(geoms)


def read_parcel_ids(path):
    """[(parcel_id, shapely geom)] when `path` is a FeatureCollection, else [].

    parcel_id is the feature's properties.apn, else properties.id, else its index."""
    from shapely.geometry import shape
    with open(path, encoding="utf-8") as f:
        gj = json.load(f)
    if gj.get("type") != "FeatureCollection":
        return []
    out = []
    for i, x in enumerate(gj["features"]):
        if not x.get("geometry"):
            continue
        pr = x.get("properties") or {}
        pid = next((str(pr[k]) for k in ("apn", "id") if pr.get(k) not in (None, "")), str(i))
        out.append((pid, shape(x["geometry"])))
    return out


def parcel_id_of(pt, parcels):
    """parcel_id of the first parcel containing the point, else ''."""
    for pid, g in parcels:
        if pt.within(g):
            return pid
    return ""


def reproject(geom, src_epsg, dst_epsg):
    if src_epsg == dst_epsg:
        return geom
    from pyproj import Transformer
    from shapely.ops import transform
    return transform(Transformer.from_crs(src_epsg, dst_epsg, always_xy=True).transform, geom)


def list_tiles(laz, pattern):
    if os.path.isfile(laz):
        return [laz]
    pats = [pattern] if pattern else ["*.laz", "*.las", "*.LAZ", "*.LAS"]
    out = []
    for p in pats:
        out += glob.glob(os.path.join(laz, p))
    return sorted(set(out))


def load_points(files, ctx):
    """Points of every tile that touches the AOI box, clipped to it."""
    import laspy
    cols = {k: [] for k in ("x", "y", "z", "c", "rn", "nr")}
    used = 0
    for f in files:
        with laspy.open(f) as r:
            h = r.header
            if h.maxs[0] < ctx.minx or h.mins[0] > ctx.maxx or h.maxs[1] < ctx.miny or h.mins[1] > ctx.maxy:
                continue
            used += 1
            for ch in r.chunk_iterator(2_000_000):
                m = (ch.x >= ctx.minx) & (ch.x <= ctx.maxx) & (ch.y >= ctx.miny) & (ch.y <= ctx.maxy)
                if m.any():
                    cols["x"].append(np.asarray(ch.x[m])); cols["y"].append(np.asarray(ch.y[m]))
                    cols["z"].append(np.asarray(ch.z[m])); cols["c"].append(np.asarray(ch.classification[m]))
                    cols["rn"].append(np.asarray(ch.return_number[m])); cols["nr"].append(np.asarray(ch.number_of_returns[m]))
    if not cols["x"]:
        raise SystemExit("no lidar points fall inside the parcel buffer: check --epsg and --laz")
    return {k: np.concatenate(v) for k, v in cols.items()}, used


def build_dem(d, ctx, out_path):
    from scipy import ndimage
    from scipy.interpolate import griddata
    import rasterio
    nx, ny, cell = ctx.nx, ctx.ny, ctx.cell
    g = d["c"] == 2
    if g.sum() < 10:  # unclassified tiles: lowest point per cell is the ground estimate
        g = np.zeros(len(d["z"]), bool)
        col = ((d["x"] - ctx.minx) / cell).astype(int); row = ((ctx.miny + ny * cell - d["y"]) / cell).astype(int)
        key = row * nx + col
        order = np.lexsort((d["z"], key))
        first = np.r_[True, key[order][1:] != key[order][:-1]]
        g[order[first]] = True
    gx, gy, gz = d["x"][g], d["y"][g], d["z"][g]
    col = ((gx - ctx.minx) / cell).astype(int); row = ((ctx.miny + ny * cell - gy) / cell).astype(int)
    key = row * nx + col
    order = np.argsort(key); key_s = key[order]
    _, idx = np.unique(key_s, return_index=True)
    cnt = np.diff(np.append(idx, len(key_s)))
    zs = np.add.reduceat(gz[order], idx) / cnt
    xs = np.add.reduceat(gx[order], idx) / cnt
    ys = np.add.reduceat(gy[order], idx) / cnt
    X, Y = np.meshgrid(ctx.minx + (np.arange(nx) + .5) * cell, ctx.miny + ny * cell - (np.arange(ny) + .5) * cell)
    dem = griddata((xs, ys), zs, (X, Y), method="linear")
    nanm = np.isnan(dem)
    if nanm.any():
        dem[nanm] = griddata((xs, ys), zs, (X[nanm], Y[nanm]), method="nearest")
    dem = ndimage.gaussian_filter(dem, 1.0)  # light smoothing: takes grass noise out before contouring
    prof = dict(driver="GTiff", height=ny, width=nx, count=1, dtype="float32", crs=f"EPSG:{ctx.crs.to_epsg()}",
                transform=ctx.transform(), nodata=-9999, compress="deflate")
    with rasterio.open(out_path, "w", **prof) as dst:
        dst.write(dem.astype("float32"), 1)
    return dem, int(g.sum())


def contours(dem, ctx, interval_ft, out_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from shapely.geometry import LineString, mapping
    from shapely.ops import transform as shp_transform
    cell = ctx.cell
    X, Y = np.meshgrid(ctx.minx + (np.arange(ctx.nx) + .5) * cell, ctx.miny + ctx.ny * cell - (np.arange(ctx.ny) + .5) * cell)
    step = ctx.u(interval_ft)
    lo, hi = np.floor(dem.min() / step) * step, np.ceil(dem.max() / step) * step
    levels = np.arange(lo, hi + step, step)
    cs = plt.contour(X, Y, dem, levels=levels)
    feats = []
    for lvl, segs in zip(cs.levels, cs.allsegs):
        for s in segs:
            if len(s) < 4:
                continue
            ln = LineString(s).intersection(ctx.aoi)
            if ln.is_empty:
                continue
            ln = ln.simplify(ctx.u(0.15))
            geoms = [ln] if ln.geom_type == "LineString" else [g for g in getattr(ln, "geoms", []) if g.geom_type == "LineString"]
            for g in geoms:
                elev_ft = float(round(ctx.ft(lvl), 3))
                feats.append({"type": "Feature",
                              "properties": {"elev_ft": elev_ft, "major": int(round(elev_ft / interval_ft) % 5 == 0)},
                              "geometry": mapping(shp_transform(ctx.to4326, g))})
    plt.close("all")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f)
    return len(feats)


def sample(dem, ctx, x, y):
    col = np.clip(((x - ctx.minx) / ctx.cell).astype(int), 0, dem.shape[1] - 1)
    row = np.clip(((ctx.miny + ctx.ny * ctx.cell - y) / ctx.cell).astype(int), 0, dem.shape[0] - 1)
    return dem[row, col]


def cell_stats(d, dem, ctx):
    """Per-cell stats of non-ground points: max height above the DEM, multi-return fraction, scatter."""
    nx, ny, cell = ctx.nx, ctx.ny, ctx.cell
    m = ~np.isin(d["c"], GROUND_SKIP)
    col = ((d["x"][m] - ctx.minx) / cell).astype(int); row = ((ctx.miny + ny * cell - d["y"][m]) / cell).astype(int)
    ok = (col >= 0) & (col < nx) & (row >= 0) & (row < ny)
    col, row = col[ok], row[ok]
    h = ctx.ft(d["z"][m][ok] - dem[row, col])  # feet above ground from here on
    multi = (d["nr"][m][ok] > 1).astype("float32")
    key = row * nx + col
    cnt = np.bincount(key, minlength=nx * ny).astype("float32").reshape(ny, nx)
    msum = np.bincount(key, weights=multi, minlength=nx * ny).astype("float32").reshape(ny, nx)
    hmax = np.full(ny * nx, -99, "float32"); np.maximum.at(hmax, key, h.astype("float32")); hmax = hmax.reshape(ny, nx)
    hsum = np.bincount(key, weights=h, minlength=nx * ny).astype("float32").reshape(ny, nx)
    hsq = np.bincount(key, weights=h * h, minlength=nx * ny).astype("float32").reshape(ny, nx)
    with np.errstate(invalid="ignore", divide="ignore"):
        mf = np.where(cnt > 0, msum / cnt, 0)
        mean = np.where(cnt > 0, hsum / cnt, 0)
        sd = np.sqrt(np.maximum(np.where(cnt > 0, hsq / cnt - mean ** 2, 0), 0))
    return dict(cnt=cnt, hmax=hmax, mf=mf, sd=sd)


def building_mask(st, ctx):
    from scipy import ndimage
    h = st["hmax"]
    k = max(int(round(5 / (ctx.cell * ctx.ft_per_unit))), 1)  # ~5 ft smoothing window for canopy rejection
    mf = ndimage.uniform_filter(st["mf"], k)
    sd = ndimage.uniform_filter(st["sd"], max(k - 2, 1))
    m = (st["cnt"] > 0) & (h > 5) & (h < 24) & (mf < 0.12) & (sd < 1.5)
    m = ndimage.binary_closing(m, iterations=2)
    m = ndimage.binary_fill_holes(m)
    m = ndimage.binary_opening(m, iterations=1)
    m = ndimage.binary_dilation(m, iterations=1)
    return m


def mask_footprints(mask, ctx, min_sf):
    from rasterio import features
    from shapely.geometry import shape
    polys = []
    tr = ctx.transform()
    for geom, _ in features.shapes(mask.astype("uint8"), mask=mask, transform=tr):
        p = shape(geom)
        if p.area >= ctx.sq_u(min_sf):
            polys.append(p.simplify(ctx.u(0.5)))
    return polys


def dims_orient(poly, ctx):
    mrr = poly.minimum_rotated_rectangle
    cs = list(mrr.exterior.coords)
    e = [np.hypot(cs[i + 1][0] - cs[i][0], cs[i + 1][1] - cs[i][1]) for i in range(2)]
    i = int(np.argmax(e))
    dx, dy = cs[i + 1][0] - cs[i][0], cs[i + 1][1] - cs[i][1]
    az = float(np.degrees(np.arctan2(dx, dy)) % 180)  # long axis, degrees clockwise from grid north
    return ctx.ft(max(e)), ctx.ft(min(e)), az


def rect_fill(poly):
    """Outline area over the area of its minimum rotated rectangle (0..1). An L or Z plan scores well under 0.8."""
    a = poly.minimum_rotated_rectangle.area
    return float(poly.area / a) if a > 0 else 1.0


def ridge_offset_ft(poly, x, y, z, az_deg, ctx, bin_ft=0.5, tol_ft=0.15):
    """Signed offset (ft) of the ridge line from the centre line of the outline's long axis.

    Points (x, y, z in CRS units) are binned by their across-axis position; the ridge is the bin(s) with the highest
    median height (within `tol_ft`); a two-slope roof uses the intersection of its slope lines instead. Positive = left of the long axis taken at azimuth `az_deg` in [0,180).
    Returns None with too few points."""
    if len(z) < 10:
        return None
    c = poly.minimum_rotated_rectangle.centroid
    a = np.radians(az_deg)
    nx_, ny_ = -np.cos(a), np.sin(a)  # left normal of the axis direction (sin a, cos a)
    t = ctx.ft((x - c.x) * nx_ + (y - c.y) * ny_)
    t = t - 0.5 * (np.percentile(t, 0.5) + np.percentile(t, 99.5))  # centre on the roof points: the mask is grid-quantised
    hz = ctx.ft(z)
    bins = np.floor(t / bin_ft).astype(int)
    ub = np.unique(bins)
    med = np.array([np.median(hz[bins == b]) for b in ub])
    cnt = np.array([(bins == b).sum() for b in ub])
    good = cnt >= max(3, 0.25 * np.median(cnt))  # skip sparse edge bins
    if not good.any():
        return None
    tc = (ub + 0.5) * bin_ft
    hi = med[good].max()
    top = good & (med >= hi - tol_ft)
    plateau = float(np.mean(tc[top]))
    # Gable: fit a line to each roof slope (bins at least 0.5 ft below the top) and intersect them. This stays unbiased
    # when the two slopes differ (a saltbox), where the "highest bin" estimate drifts toward the gentler slope.
    pk = float(np.mean(tc[good & (med >= hi - 1e-9)]))
    lo_m = good & (med <= hi - 0.5)
    L, R = lo_m & (tc < pk), lo_m & (tc > pk)
    if L.sum() >= 3 and R.sum() >= 3:
        a1, b1 = np.polyfit(tc[L], med[L], 1)
        a2, b2 = np.polyfit(tc[R], med[R], 1)
        if a1 > 0.02 and a2 < -0.02:
            t0 = (b2 - b1) / (a1 - a2)
            if tc[good].min() <= t0 <= tc[good].max():
                return float(t0)
    return plateau


def building_metrics(poly, d, dem, ctx):
    """Eave and ridge height (ft) above the median DEM in a ring around the footprint, from single-return points."""
    from shapely import contains_xy
    inner = poly.buffer(-ctx.u(1.0)) if poly.buffer(-ctx.u(1.0)).area > ctx.sq_u(50) else poly
    bx0, by0, bx1, by1 = poly.bounds
    sel = ((d["x"] >= bx0) & (d["x"] <= bx1) & (d["y"] >= by0) & (d["y"] <= by1)
           & (~np.isin(d["c"], GROUND_SKIP)) & (d["nr"] == 1))
    x, y, z = d["x"][sel], d["y"][sel], d["z"][sel]
    inside = contains_xy(inner, x, y)
    x, y, z = x[inside], y[inside], z[inside]
    ring = poly.buffer(ctx.u(8)).difference(poly.buffer(ctx.u(2)))
    rg = ring if ring.geom_type == "Polygon" else max(ring.geoms, key=lambda g: g.area)
    rx, ry = np.array(rg.exterior.coords.xy)
    ground = float(np.median(sample(dem, ctx, rx, ry)))
    if len(z) < 10:
        return None
    h = ctx.ft(z - ground)
    ridge = float(np.percentile(h, 98))
    top = h >= ridge - 1.0
    if top.sum() >= 5:
        pts = np.c_[x[top], y[top]]; pts = pts - pts.mean(0)
        w, v = np.linalg.eigh(np.cov(pts.T)); ax = v[:, np.argmax(w)]
        rid_az = float(np.degrees(np.arctan2(ax[0], ax[1])) % 180)
    else:
        rid_az = float("nan")
    ro = ridge_offset_ft(poly, x, y, z, dims_orient(poly, ctx)[2], ctx)
    edge = poly.buffer(ctx.u(0.5)).difference(poly.buffer(-ctx.u(2.0)))
    ein = contains_xy(edge, x, y) if len(x) else np.array([], bool)
    eave = float(np.median(h[ein])) if ein.sum() >= 5 else float(np.percentile(h, 10))
    return dict(npts=int(len(z)), ground=ctx.ft(ground), eave=eave, ridge=ridge, rid_az=rid_az, ridge_offset=ro)


def trees_from(d, st, bmask, ctx, min_ft):
    from scipy import ndimage
    veg = (st["mf"] >= 0.12) | (st["sd"] >= 1.5)
    chm = np.where(veg & ~bmask & (st["cnt"] > 0), st["hmax"], 0).astype("float32")
    chm = ndimage.gaussian_filter(chm, 1.5)
    win = int(ctx.u(12) / ctx.cell) | 1
    mx = ndimage.maximum_filter(chm, size=win)
    pk = np.argwhere((chm == mx) & (chm >= min_ft))
    out = []
    for r, c in pk:
        x = ctx.minx + (c + .5) * ctx.cell
        y = ctx.miny + ctx.ny * ctx.cell - (r + .5) * ctx.cell
        crown = float((chm[max(r - 8, 0):r + 9, max(c - 8, 0):c + 9] > 0.5 * chm[r, c]).sum() * (ctx.cell * ctx.ft_per_unit) ** 2)
        out.append((x, y, float(chm[r, c]), crown))
    return out


def write_overview(path, st, ctx, polys, labels, trees, parcel):
    """overview.png: roof-height map (ft above ground) of the AOI, parcel outline, labelled footprints, tree tops."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 9 * ctx.ny / max(ctx.nx, 1) + 0.5))
    h = np.where(st["cnt"] > 0, np.clip(st["hmax"], 0, 40), np.nan)
    im = ax.imshow(h, extent=(ctx.minx, ctx.minx + ctx.nx * ctx.cell, ctx.miny, ctx.miny + ctx.ny * ctx.cell),
                   cmap="viridis", interpolation="nearest")
    fig.colorbar(im, ax=ax, shrink=0.6, label="height above ground (ft)")
    for g in getattr(parcel, "geoms", [parcel]):
        ax.plot(*g.exterior.xy, color="white", lw=1.5, ls="--")
    for p, lab in zip(polys, labels):
        ax.plot(*p.exterior.xy, color="red", lw=1.5)
        ax.annotate(lab, (p.centroid.x, p.centroid.y), color="white", fontsize=9, ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.2", fc="red", ec="none", alpha=0.8))
    if trees:
        ax.scatter([t[0] for t in trees], [t[1] for t in trees], s=12, c="orange", marker="^", label="tree top")
        ax.legend(loc="upper right")
    ax.set_aspect("equal")
    ax.set_title("lidar overview: footprints labelled with buildings.csv id")
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)


def write_csv(path, rows, keys=None):
    keys = keys or (list(rows[0].keys()) if rows else [])
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)


BUILDING_KEYS = ["id", "source", "external_id", "cx", "cy", "lon", "lat", "area_sf", "length_ft", "width_ft",
                 "long_axis_az_deg", "ridge_az_deg", "eave_ft", "ridge_ft", "ground_elev_ft", "npts", "parcel_id", "rect_fill", "ridge_offset_ft"]


def run(args):
    from shapely.geometry import Point, mapping, shape
    from shapely.ops import transform as shp_transform
    os.makedirs(args.out, exist_ok=True)
    parcel_raw = read_geojson_geoms(args.parcel)
    from pyproj import CRS
    m_per_unit = float(CRS.from_epsg(args.epsg).axis_info[0].unit_conversion_factor)
    parcel = reproject(parcel_raw, args.parcel_epsg, args.epsg)
    parcels = [(pid, reproject(g, args.parcel_epsg, args.epsg)) for pid, g in read_parcel_ids(args.parcel)]
    aoi = parcel.buffer(args.buffer_m / m_per_unit)
    ctx = Ctx(args, parcel, aoi)

    files = list_tiles(args.laz, args.laz_glob)
    if not files:
        raise SystemExit(f"no LAS/LAZ tiles under {args.laz}")
    d, used = load_points(files, ctx)
    print(f"tiles used {used}/{len(files)}, points {len(d['x'])}", flush=True)

    dem, nground = build_dem(d, ctx, os.path.join(args.out, "dem.tif"))
    print(f"ground points {nground}, DEM {ctx.nx}x{ctx.ny}", flush=True)
    ncont = contours(dem, ctx, args.contour_ft, os.path.join(args.out, "contours.geojson"))

    st = cell_stats(d, dem, ctx)
    bm = building_mask(st, ctx)
    outlines = mask_footprints(bm, ctx, args.min_area_sf)
    inpar = [p for p in outlines if p.centroid.within(parcel)]
    kept = sorted([q for q in inpar if ctx.ft(ctx.ft(q.area)) >= args.min_building_sf or dims_orient(q, ctx)[0] >= 25],
                  key=lambda q: (-q.centroid.y, q.centroid.x))

    ext = []
    if args.footprints:
        with open(args.footprints, encoding="utf-8") as f:
            for i, ft in enumerate(json.load(f)["features"]):
                if ft.get("geometry"):
                    ext.append((str((ft.get("properties") or {}).get("id", i)), shp_transform(ctx.from4326, shape(ft["geometry"]))))

    def row_for(id_, src, ext_id, p):
        m = building_metrics(p, d, dem, ctx)
        L, W, az = dims_orient(p, ctx)
        lon, lat = ctx.to4326(p.centroid.x, p.centroid.y)
        ok = m is not None
        return dict(id=id_, source=src, external_id=ext_id, cx=round(p.centroid.x, 2), cy=round(p.centroid.y, 2),
                    lon=round(lon, 7), lat=round(lat, 7), area_sf=round(ctx.ft(ctx.ft(p.area)), 0),
                    length_ft=round(L, 1), width_ft=round(W, 1), long_axis_az_deg=round(az, 0),
                    ridge_az_deg=round(m["rid_az"], 0) if ok and m["rid_az"] == m["rid_az"] else "",
                    eave_ft=round(m["eave"], 1) if ok else "", ridge_ft=round(m["ridge"], 1) if ok else "",
                    ground_elev_ft=round(m["ground"], 1) if ok else "", npts=m["npts"] if ok else 0,
                    parcel_id=parcel_id_of(p.centroid, parcels), rect_fill=round(rect_fill(p), 3),
                    ridge_offset_ft=round(m["ridge_offset"], 1) if ok and m["ridge_offset"] is not None else "")

    rows, used_ext = [], set()
    for k, q in enumerate(kept):
        best, bd = None, 1e18
        for eid, p in ext:
            dd = p.centroid.distance(q.centroid)
            if dd < bd:
                best, bd = (eid, p), dd
        match = best is not None and ctx.ft(bd) < 25
        if match:
            used_ext.add(best[0])
        rows.append(row_for(f"B{k:03d}", "lidar", best[0] if match else "", q))
    n_lidar = len(rows)
    for eid, p in sorted(ext, key=lambda t: (-t[1].centroid.y, t[1].centroid.x)):
        if eid in used_ext or not p.centroid.within(parcel):
            continue
        rows.append(row_for(f"B{len(rows):03d}", "external-only", eid, p))
    write_csv(os.path.join(args.out, "buildings.csv"), rows, BUILDING_KEYS)
    feats = [{"type": "Feature", "properties": {"id": f"B{k:03d}", "area_sf": rows[k]["area_sf"]},
              "geometry": mapping(shp_transform(ctx.to4326, q))} for k, q in enumerate(kept)]
    with open(os.path.join(args.out, "footprints.geojson"), "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f)

    trees = trees_from(d, st, bm, ctx, args.tree_min_ft)
    trows = []
    for x, y, h, cr in sorted(trees, key=lambda t: -t[2]):
        if not aoi.contains(Point(x, y)):
            continue
        lo, la = ctx.to4326(x, y)
        trows.append(dict(id=f"T{len(trows):03d}", lon=round(lo, 7), lat=round(la, 7), x=round(x, 2), y=round(y, 2),
                          height_ft=round(h, 1), crown_sf=round(cr), in_parcel=parcel.contains(Point(x, y)),
                          parcel_id=parcel_id_of(Point(x, y), parcels)))
    write_csv(os.path.join(args.out, "trees.csv"), trows,
              ["id", "lon", "lat", "x", "y", "height_ft", "crown_sf", "in_parcel", "parcel_id"])

    write_overview(os.path.join(args.out, "overview.png"), st, ctx, kept, [r["id"] for r in rows[:n_lidar]],
                   [t for t in trees if aoi.contains(Point(t[0], t[1]))], parcel)

    summary = dict(tiles_used=used, tiles_found=len(files), epsg=args.epsg, buildings_lidar=n_lidar,
                   buildings_external_only=len(rows) - n_lidar, footprints=len(feats), trees=len(trows),
                   contour_features=ncont, cell_m=args.cell_m, buffer_m=args.buffer_m, contour_ft=args.contour_ft)
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary), flush=True)
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--parcel", required=True, help="parcel GeoJSON")
    ap.add_argument("--parcel-epsg", type=int, default=4326, help="CRS of --parcel (default 4326)")
    ap.add_argument("--epsg", type=int, required=True, help="projected CRS of the LAZ tiles")
    ap.add_argument("--laz", required=True, help="directory or file of LAS/LAZ tiles")
    ap.add_argument("--laz-glob", default=None, help="tile filename pattern inside --laz (default *.laz, *.las)")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--footprints", help="optional WGS84 GeoJSON of external building outlines")
    ap.add_argument("--buffer-m", type=float, default=20.0, help="AOI buffer around the parcel (default 20)")
    ap.add_argument("--cell-m", type=float, default=0.5, help="DEM cell size (default 0.5)")
    ap.add_argument("--contour-ft", type=float, default=1.0, help="contour interval in feet (default 1)")
    ap.add_argument("--min-area-sf", type=float, default=120.0, help="smallest mask blob kept (default 120)")
    ap.add_argument("--min-building-sf", type=float, default=400.0, help="smallest building unless 25 ft long (default 400)")
    ap.add_argument("--tree-min-ft", type=float, default=12.0, help="smallest tree height (default 12)")
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    main()
