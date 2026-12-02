#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "shapely",
# ]
# ///
"""prep_polygons.py -- simplify and split polygons so subdiv_tiled.cs never has to skip one.

  uv run --no-project --with shapely python .standards/project-core/kit/prep_polygons.py in.geojson out.geojson \
        [--tolerance 1.0] [--max-vertices 150]

Input: GeoJSON (FeatureCollection, Feature, Polygon or MultiPolygon) in a projected CRS whose unit is feet.
Each polygon is simplified (Douglas-Peucker, --tolerance in the same unit, topology kept), then any part over
--max-vertices (outer + holes) is cut in half along its longer bbox side until every part fits. Cuts are exact
clips, so the parts tile the simplified polygon with no gap and no overlap. Feature properties are copied to every part.
Output: a FeatureCollection of Polygons. Prints a one-line summary. Needs shapely (lazy import).
"""
import argparse
import json
import sys


def _box():
    try:
        from shapely.geometry import box
    except ImportError:
        sys.exit("prep_polygons.py: needs shapely (uv run --no-project --with shapely ...)")
    return box


def vertex_count(poly):
    return len(poly.exterior.coords) - 1 + sum(len(r.coords) - 1 for r in poly.interiors)


def _polys(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    if hasattr(geom, "geoms"):
        return [p for part in geom.geoms for p in _polys(part)]
    return []


def split(poly, max_vertices, depth=0):
    """Cut poly in half (longer bbox side) until each part has <= max_vertices."""
    if vertex_count(poly) <= max_vertices or depth > 40:
        return [poly]
    box = _box()
    x0, y0, x1, y1 = poly.bounds
    if x1 - x0 >= y1 - y0:
        mid = (x0 + x1) / 2
        halves = [box(x0 - 1, y0 - 1, mid, y1 + 1), box(mid, y0 - 1, x1 + 1, y1 + 1)]
    else:
        mid = (y0 + y1) / 2
        halves = [box(x0 - 1, y0 - 1, x1 + 1, mid), box(x0 - 1, mid, x1 + 1, y1 + 1)]
    out = []
    for h in halves:
        for p in _polys(poly.intersection(h)):
            if p.area > 0:
                out.extend(split(p, max_vertices, depth + 1))
    return out


def prep(poly, tolerance=1.0, max_vertices=150):
    """Simplify one shapely Polygon, then split it. Returns a list of Polygons."""
    s = poly.simplify(tolerance, preserve_topology=True) if tolerance > 0 else poly
    out = []
    for p in _polys(s):
        out.extend(split(p, max_vertices))
    return out


def prep_geojson(doc, tolerance=1.0, max_vertices=150):
    _box()
    from shapely.geometry import shape, mapping
    if doc.get("type") == "FeatureCollection":
        feats = doc["features"]
    elif doc.get("type") == "Feature":
        feats = [doc]
    else:
        feats = [{"type": "Feature", "properties": {}, "geometry": doc}]
    out, n_in, n_split = [], 0, 0
    for f in feats:
        for poly in _polys(shape(f["geometry"])):
            n_in += 1
            parts = prep(poly, tolerance, max_vertices)
            n_split += len(parts) > 1
            for p in parts:
                out.append({"type": "Feature", "properties": dict(f.get("properties") or {}), "geometry": mapping(p)})
    return {"type": "FeatureCollection", "features": out}, {"in": n_in, "out": len(out), "split": n_split}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--tolerance", type=float, default=1.0, help="simplify tolerance in CRS units (feet); 0 = off")
    ap.add_argument("--max-vertices", type=int, default=150)
    a = ap.parse_args(argv)
    with open(a.src, encoding="utf-8") as f:
        doc = json.load(f)
    res, st = prep_geojson(doc, a.tolerance, a.max_vertices)
    with open(a.dst, "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f)
    print("prep_polygons: %(in)d polygons -> %(out)d parts (%(split)d split)" % st)
    return 0


if __name__ == "__main__":
    sys.exit(main())
