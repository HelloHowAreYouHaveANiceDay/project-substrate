"""Synthetic buildings for the kit smoke: two rectangles, one rotated 45 degrees. No project data.
  python synthetic_buildings.py <out.json>"""
import json
import math
import sys


def rect(cx, cy, length, width, deg):
    a = math.radians(deg)
    u, v = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    return [[round(cx + u[0] * s + v[0] * t, 3), round(cy + u[1] * s + v[1] * t, 3)]
            for s, t in ((length / 2, -width / 2), (length / 2, width / 2), (-length / 2, width / 2), (-length / 2, -width / 2))]


rows = [
    {"id": "T1", "outline": rect(500, 800, 52, 26, 45), "ground": 100.0, "eave": 9.0, "ridge": 16.5, "roof": "gable", "units": 2,
     "props": {"EC_BuildingId": "T1", "EC_BuildingType": "A", "EC_Confidence": "measured"}},
    {"id": "T2", "outline": rect(700, 900, 40, 30, 0), "ground": 101.0, "eave": 8.0, "ridge": 14.0, "roof": "hip", "units": 1,
     "props": {"EC_BuildingId": "T2", "EC_BuildingType": "B", "EC_Confidence": "drawn"}},
]
json.dump(rows, open(sys.argv[1], "w"), indent=1)
print("wrote", sys.argv[1], len(rows))
