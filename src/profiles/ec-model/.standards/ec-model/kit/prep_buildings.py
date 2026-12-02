#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "shapely",
# ]
# ///
"""prep_buildings.py -- turn building outlines into the rows kit/shell_from_footprint.cs reads. No Revit needed.

  uv run --no-project --with shapely python .standards/ec-model/kit/prep_buildings.py in.json out.json \
        [--inset 1.75] [--shape auto|rect|polygon] [--ff-offset 0.0] [--simplify 3.0]

Input: a JSON list, one object per building, coordinates in model feet (the project's projected CRS):
  id        stable building id (string)
  outline   [[x, y], ...] the roof outline (lidar mask or footprint dataset); any vertex count >= 3
  ground    ground elevation, ft          eave   eave elevation above ground, ft
  ridge     ridge elevation above ground, ft   (or pitch_in_12: rise per 12 run, which wins over ridge)
  ff        finish floor elevation, ft (default ground + --ff-offset)
  roof      "gable" (default) | "hip" | "flat"
  units     number of units in the building (default 1): party walls and room points are split along the long axis
  props     {parameter name: value} written on every element the shell makes (strings, ints, floats)
  shape     per-building override of --shape

--shape auto (default): per building, polygon when (minimum rectangle area / outline area) > 1.15, else rect; every row
carries `shape_reason`. Polygon rows with units >= 2 get party walls and one room point per unit: a Z (2 reflex vertices,
2 units) has its party wall on the line through the reflex pair; an L or anything else is cut perpendicular to the long
axis at equal-area offsets. Units are ordered from the A end, as in rect.
--shape rect: the outline's minimum-area rectangle. Edge i of "roof"/"walls" runs corner i to i+1, A end first;
edges 1 and 3 are the long edges (the gable ridge runs between them). slope = (ridge - eave) / (width / 2), so a gable or
hip roof sloped from the long edges reaches the input ridge. --shape polygon (needs shapely): roof = the simplified
outline, walls = the outline inset by --inset (mitred); slope comes from the inscribed circle.

The A end: for an axis within 10 degrees of east-west it is the west end, otherwise the north end. Units are then
lettered from the A end. Output rows carry azimuth (degrees CCW from +X of the long axis, 0..180).
"""
import argparse
import json
import math
import sys


def _hull(pts):
    pts = sorted(set((float(x), float(y)) for x, y in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def min_area_rect(points):
    """Minimum-area bounding rectangle (rotating calipers over the convex hull edges).

    Returns {centre, u (unit long axis), len, wid, azimuth}; len >= wid, azimuth in degrees CCW from +X, 0..180."""
    h = _hull(points)
    if len(h) < 3:
        raise ValueError("outline needs 3 non-collinear points")
    best = None
    for i in range(len(h)):
        a, b = h[i], h[(i + 1) % len(h)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        if n == 0:
            continue
        u = (dx / n, dy / n)
        v = (-u[1], u[0])
        s = [p[0] * u[0] + p[1] * u[1] for p in h]
        t = [p[0] * v[0] + p[1] * v[1] for p in h]
        l, w = max(s) - min(s), max(t) - min(t)
        if best is None or l * w < best[0] - 1e-9:
            best = (l * w, u, v, (max(s) + min(s)) / 2, (max(t) + min(t)) / 2, l, w)
    _, u, v, sc, tc, l, w = best
    centre = (u[0] * sc + v[0] * tc, u[1] * sc + v[1] * tc)
    if w > l:
        u, l, w = v, w, l
    az = math.degrees(math.atan2(u[1], u[0])) % 180
    return {"centre": centre, "u": u, "len": l, "wid": w, "azimuth": az}


def _r(x, n=3):
    return round(float(x), n)


def _row_rect(b, inset, ff_offset):
    r = min_area_rect(b["outline"])
    L, W, c = r["len"], r["wid"], r["centre"]
    u = r["u"]
    ew = min(r["azimuth"], 180 - r["azimuth"]) <= 10
    uA = u if ((u[0] < 0) if ew else (u[1] > 0)) else (-u[0], -u[1])
    v = (-uA[1], uA[0])

    def pt(s, t):
        return [_r(c[0] + uA[0] * s + v[0] * t), _r(c[1] + uA[1] * s + v[1] * t)]
    Lw, Ww = max(L - 2 * inset, 0.5), max(W - 2 * inset, 0.5)
    n = max(int(b.get("units", 1)), 1)
    parties = [[pt(L / 2 - k * L / n, -Ww / 2), pt(L / 2 - k * L / n, Ww / 2)] for k in range(1, n)]
    rooms = [pt(L / 2 - (k + 0.5) * L / n, 0) for k in range(n)]
    return dict(shape="rect", len=_r(L, 2), wid=_r(W, 2), centre=[_r(c[0]), _r(c[1])], uA=[round(uA[0], 5), round(uA[1], 5)],
                azimuth=_r(r["azimuth"], 3), ew=ew,
                roof=[pt(L / 2, -W / 2), pt(L / 2, W / 2), pt(-L / 2, W / 2), pt(-L / 2, -W / 2)],
                walls=[pt(Lw / 2, -Ww / 2), pt(Lw / 2, Ww / 2), pt(-Lw / 2, Ww / 2), pt(-Lw / 2, -Ww / 2)],
                party=parties, room_pts=rooms), W / 2


def _auto_shape(outline, ratio_max):
    """('rect' | 'polygon', reason): polygon when the minimum rectangle over-covers the outline by more than ratio_max."""
    pts = [(float(x), float(y)) for x, y in outline]
    area = abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))) / 2
    r = min_area_rect(pts)
    ratio = r["len"] * r["wid"] / area if area > 0 else 1.0
    if ratio > ratio_max:
        try:
            import shapely  # noqa: F401
        except ImportError:
            print("prep_buildings.py: outline is irregular (rect/outline area %.2f) but shapely is missing; using rect" % ratio, file=sys.stderr)
            return "rect", "auto: rect/outline area %.2f > %.2f but shapely missing" % (ratio, ratio_max)
        return "polygon", "auto: rect/outline area %.2f > %.2f" % (ratio, ratio_max)
    return "rect", "auto: rect/outline area %.2f <= %.2f" % (ratio, ratio_max)


def _row_polygon(b, inset, simplify):
    try:
        import shapely
        from shapely.geometry import MultiPolygon, Polygon
    except ImportError:
        sys.exit("prep_buildings.py: --shape polygon needs shapely (uv run --no-project --with shapely ...)")
    P = Polygon(b["outline"])
    if not P.is_valid:
        P = P.buffer(0)
    S = P.simplify(simplify) if simplify > 0 else P
    roofP = S if (S.is_valid and not S.is_empty) else P
    wallP = roofP.buffer(-inset, join_style=2, mitre_limit=3)
    if isinstance(wallP, MultiPolygon):
        wallP = max(wallP.geoms, key=lambda g: g.area)
    if wallP.is_empty:
        raise ValueError("outline is too small for inset %s" % inset)
    wallP = wallP.simplify(0.5)

    def ring(poly):
        pts = list(poly.exterior.coords)[:-1]
        return [[_r(x), _r(y)] for x, y in (pts if poly.exterior.is_ccw else pts[::-1])]
    try:
        ic = shapely.maximum_inscribed_circle(roofP)
        inr = ic.length
        cen = wallP.representative_point() if not wallP.contains(shapely.Point(list(ic.coords)[0])) else shapely.Point(list(ic.coords)[0])
    except (AttributeError, Exception):
        inr = min_area_rect(b["outline"])["wid"] / 2
        cen = wallP.representative_point()
    r = min_area_rect(b["outline"])
    n = max(int(b.get("units", 1)), 1)
    uA = _a_end_axis(r)
    parties, parts = _split_units(roofP, wallP, uA, n)
    rooms = [_room_pt(g) for g in parts]
    return dict(shape="polygon", len=_r(r["len"], 2), wid=_r(r["wid"], 2), centre=[_r(r["centre"][0]), _r(r["centre"][1])],
                azimuth=_r(r["azimuth"], 3), roof=ring(roofP), walls=ring(wallP), party=parties,
                room_pts=rooms or [[_r(cen.x), _r(cen.y)]], vertices=len(ring(roofP)), area_roof=_r(roofP.area, 0), area_walls=_r(wallP.area, 0)), inr


def _a_end_axis(r):
    """Unit long axis pointing at the A end: west for an axis within 10 degrees of east-west, otherwise north."""
    u = r["u"]
    ew = min(r["azimuth"], 180 - r["azimuth"]) <= 10
    return u if ((u[0] < 0) if ew else (u[1] > 0)) else (-u[0], -u[1])


def _reflex_points(poly):
    """Reflex (interior angle > 180) vertices of a simplified outline."""
    pts = list(poly.exterior.coords)[:-1]
    if not poly.exterior.is_ccw:
        pts = pts[::-1]
    out = []
    for i, p in enumerate(pts):
        a, c = pts[i - 1], pts[(i + 1) % len(pts)]
        cr = (p[0] - a[0]) * (c[1] - p[1]) - (p[1] - a[1]) * (c[0] - p[0])
        if cr < -1e-6 * max(math.hypot(p[0] - a[0], p[1] - a[1]) * math.hypot(c[0] - p[0], c[1] - p[1]), 1e-9):
            out.append(p)
    return out


def _half_plane(wallP, uA, s0, keep_ahead):
    """wallP clipped to s >= s0 (keep_ahead) or s <= s0, with s = distance along uA."""
    from shapely.geometry import Polygon
    big = 10 * (max(wallP.bounds[2] - wallP.bounds[0], wallP.bounds[3] - wallP.bounds[1]) + abs(s0) + 100)
    v = (-uA[1], uA[0])
    far = big if keep_ahead else -big
    q = [(uA[0] * s0 + v[0] * t, uA[1] * s0 + v[1] * t) for t in (-big, big)]
    q += [(uA[0] * far + v[0] * t, uA[1] * far + v[1] * t) for t in (big, -big)]
    return wallP.intersection(Polygon(q))


def _largest(g):
    return max(g.geoms, key=lambda x: x.area) if hasattr(g, "geoms") else g


def _room_pt(part):
    import shapely
    part = _largest(part)
    try:
        c = shapely.Point(list(shapely.maximum_inscribed_circle(part).coords)[0])
        if not part.contains(c):
            c = part.representative_point()
    except Exception:
        c = part.representative_point()
    return [_r(c.x), _r(c.y)]


def _split_units(roofP, wallP, uA, n):
    """Party-wall segments and the n unit parts of wallP, A end first. n == 1: no party, one part.

    n == 2 with exactly 2 reflex vertices (a Z): the party wall joins them. Anything else (an L, or n > 2): cuts
    perpendicular to the long axis at equal-area offsets."""
    from shapely.geometry import LineString
    from shapely.ops import split
    if n <= 1:
        return [], [wallP]
    parties, parts = [], None
    refl = _reflex_points(roofP)
    if n == 2 and len(refl) == 2:
        (ax, ay), (bx, by) = refl
        d = math.hypot(bx - ax, by - ay)
        if d > 0:
            k = 10 * max(wallP.bounds[2] - wallP.bounds[0], wallP.bounds[3] - wallP.bounds[1])
            ux, uy = (bx - ax) / d, (by - ay) / d
            line = LineString([(ax - ux * k, ay - uy * k), (bx + ux * k, by + uy * k)])
            seg = wallP.intersection(line)
            segs = [g for g in (seg.geoms if hasattr(seg, "geoms") else [seg]) if g.geom_type == "LineString" and g.length > 0.5]
            pieces = list(split(wallP, line).geoms)
            if len(segs) == 1 and len(pieces) == 2:
                parties, parts = [list(segs[0].coords)], pieces
    if parts is None:
        s_of = lambda p: p[0] * uA[0] + p[1] * uA[1]
        ss = [s_of(p) for p in wallP.exterior.coords]
        lo, hi = min(ss), max(ss)
        cuts = []
        for j in range(1, n):
            target = wallP.area * j / n
            a, b = lo, hi
            for _ in range(60):  # area ahead of the cut (the A side) falls as s rises
                m = (a + b) / 2
                if _half_plane(wallP, uA, m, True).area > target:
                    a = m
                else:
                    b = m
            cuts.append((a + b) / 2)
        cuts = sorted(cuts, reverse=True)
        edges = [hi + 1.0] + cuts + [lo - 1.0]
        parts = [_largest(_half_plane(wallP, uA, edges[i + 1], True).intersection(_half_plane(wallP, uA, edges[i], False))) for i in range(n)]
        v = (-uA[1], uA[0])
        big = 10 * (max(wallP.bounds[2] - wallP.bounds[0], wallP.bounds[3] - wallP.bounds[1]) + 100)
        for c in cuts:
            line = LineString([(uA[0] * c - v[0] * big, uA[1] * c - v[1] * big), (uA[0] * c + v[0] * big, uA[1] * c + v[1] * big)])
            seg = wallP.intersection(line)
            parties += [list(g.coords) for g in (seg.geoms if hasattr(seg, "geoms") else [seg]) if g.geom_type == "LineString" and g.length > 0.5]
    parts = sorted(parts, key=lambda g: -(g.centroid.x * uA[0] + g.centroid.y * uA[1]))
    parties = [[[_r(x), _r(y)] for x, y in seg] for seg in parties]
    return parties, parts


def prep(buildings, inset=1.75, shape="auto", ff_offset=0.0, simplify=3.0, auto_ratio=1.15):
    rows = []
    for b in buildings:
        bid = str(b.get("id", "?"))
        try:
            if len(b.get("outline") or []) < 3:
                raise ValueError("outline needs at least 3 points")
            kind = b.get("roof", "gable")
            if kind not in ("gable", "hip", "flat"):
                raise ValueError("roof must be gable, hip or flat")
            sh = b.get("shape", shape)
            if sh == "auto":
                sh, reason = _auto_shape(b["outline"], auto_ratio)
            else:
                reason = "forced"
            geom, half = _row_rect(b, inset, ff_offset) if sh == "rect" else _row_polygon(b, inset, simplify)
            geom["shape_reason"] = reason
            ground, eave = float(b["ground"]), float(b["eave"])
            if kind == "flat":
                slope, ridge = 0.0, eave
            elif b.get("pitch_in_12") is not None:
                slope = float(b["pitch_in_12"]) / 12.0
                ridge = eave + slope * half
            else:
                ridge = float(b["ridge"])
                slope = (ridge - eave) / half
            row = dict(id=bid, roof_kind=kind, units=int(b.get("units", 1)), inset=inset,
                       ground=ground, ff=float(b["ff"]) if b.get("ff") is not None else ground + ff_offset,
                       eave=eave, ridge=_r(ridge, 3), slope=round(slope, 5), run_in_12=round(12 * slope, 2),
                       props=dict(b.get("props") or {}))
            row.update(geom)
            rows.append(row)
        except (KeyError, ValueError) as e:
            raise SystemExit("prep_buildings.py: building %s: %s" % (bid, e if not isinstance(e, KeyError) else "missing " + str(e)))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="building outlines -> shell_from_footprint rows")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--inset", type=float, default=1.75, help="wall centreline inset from the roof outline, ft (default 1.75)")
    ap.add_argument("--shape", choices=("auto", "rect", "polygon"), default="auto",
                    help="auto (default): polygon when rect area / outline area > 1.15, else rect")
    ap.add_argument("--ff-offset", type=float, default=0.0, help="finish floor above ground when a building has no ff")
    ap.add_argument("--simplify", type=float, default=3.0, help="polygon mode: Douglas-Peucker tolerance, ft")
    a = ap.parse_args(argv)
    with open(a.input, encoding="utf-8") as f:
        data = json.load(f)
    rows = prep(data, a.inset, a.shape, a.ff_offset, a.simplify)
    with open(a.output, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=0)
    runs = [r["run_in_12"] for r in rows]
    print("%d building rows" % len(rows) if len(rows) != 1 else "1 building row", "; run/12 min/max", min(runs, default=0), max(runs, default=0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
