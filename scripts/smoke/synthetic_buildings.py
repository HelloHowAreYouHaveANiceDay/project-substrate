"""Synthetic buildings for the kit smoke: two rectangles (one rotated 45 degrees) and an L-shaped polygon. No project data.
  python synthetic_buildings.py <out.json>"""
import json
import math
import sys


def rect(cx, cy, length, width, deg):
    a = math.radians(deg)
    u, v = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    return [[round(cx + u[0] * s + v[0] * t, 3), round(cy + u[1] * s + v[1] * t, 3)]
            for s, t in ((length / 2, -width / 2), (length / 2, width / 2), (-length / 2, width / 2), (-length / 2, -width / 2))]


# L shape, 6 vertices, every edge under 45 ft: the case that used to float a flat roof at ridge height (polygon path)
L_SHAPE = [[600, 600], [640, 600], [640, 616], [616, 616], [616, 640], [600, 640]]

# Z shape, 8 vertices, 2 reflex vertices (30,12) and (14,12), 2 units: --shape auto must pick polygon and cut a party wall
Z_SHAPE = [[900 + x, 600 + y] for x, y in ((0, 0), (30, 0), (30, 12), (44, 12), (44, 24), (14, 24), (14, 12), (0, 12))]

rows = [
    {"id": "T1", "outline": rect(500, 800, 52, 26, 45), "ground": 100.0, "eave": 9.0, "ridge": 16.5, "roof": "gable", "units": 2,
     "props": {"EC_BuildingId": "T1", "EC_BuildingType": "A", "EC_Confidence": "measured"}},
    {"id": "T2", "outline": rect(700, 900, 40, 30, 0), "ground": 101.0, "eave": 8.0, "ridge": 14.0, "roof": "hip", "units": 1,
     "props": {"EC_BuildingId": "T2", "EC_BuildingType": "B", "EC_Confidence": "drawn"}},
 {"id": "T3", "outline": L_SHAPE, "ground": 100.0, "eave": 9.0, "ridge": 15.0, "roof": "gable", "units": 1, "shape": "polygon",
     "props": {"EC_BuildingId": "T3", "EC_BuildingType": "C", "EC_Confidence": "measured"}},
    {"id": "T4", "outline": Z_SHAPE, "ground": 100.0, "eave": 9.0, "ridge": 15.0, "roof": "gable", "units": 2,
     "props": {"EC_BuildingId": "T4", "EC_BuildingType": "D", "EC_Confidence": "measured"}},
]
json.dump(rows, open(sys.argv[1], "w"), indent=1)
print("wrote", sys.argv[1], len(rows))
