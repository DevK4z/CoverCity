"""Sinh khu vực mẫu tổng hợp (lưới đường 12x12) cho chức năng "Nạp khu vực khác"."""
import json
import random
from pathlib import Path

rng = random.Random(7)
N, LON, LAT, STEP = 12, 105.80, 21.00, 0.0018
nodes = [[round(LON + x * STEP, 6), round(LAT + y * STEP, 6)] for y in range(N) for x in range(N)]
edges = []
for y in range(N):
    for x in range(N):
        for dx, dy in ((1, 0), (0, 1)):
            if x + dx < N and y + dy < N and rng.random() < 0.93:
                a, b, t = y * N + x, (y + dy) * N + x + dx, round(rng.uniform(25, 60), 1)
                edges += [[a, b, t], [b, a, t]]
cells = [{"lon": p[0], "lat": p[1], "node": k, "weights": [rng.randint(5, 120), rng.randint(5, 120)]}
         for k, p in enumerate(nodes)]
spots = rng.sample(range(N * N), 14)
cand = [{"name": f"Vị trí mẫu {i + 1}", "kind": rng.choice(["parking", "fuel", "school", "mall"]), "lon": nodes[k][0],
         "lat": nodes[k][1], "node": k, "cost": rng.randint(4, 12)} for i, k in enumerate(spots)]
out = Path(__file__).parents[1] / "data" / "examples" / "khu-vuc-mau.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps({"name": "Khu vực mẫu (dữ liệu tổng hợp)", "service": "Máy khử rung tim (AED)",
                           "scenarios": ["Ban ngày", "Ban đêm"], "nodes": nodes, "edges": edges, "cells": cells,
                           "candidates": cand}, ensure_ascii=False))
