"""R8: điểm nóng khi tính vùng phục vụ, trước và sau tối ưu; so sánh hai chiều (T4)."""
import cProfile
import heapq
import io
import pstats
from dataclasses import replace

import numpy as np
from common import DATA, SMOKE, ms, table, timed, write

from covercity_core.io import load_dataset
from covercity_core.routing import service_areas

ds = load_dataset(DATA)
R = 180.0
REP = 1 if SMOKE else 7
SUB = replace(ds, candidates=ds.candidates[:3 if SMOKE else 40])


def naive(data, radius, bounded):
    """Bản trước tối ưu: đọc thẳng mảng NumPy, không gom nút, quét mọi ô cho mỗi trạm."""
    net = data.network.reverse()
    out = []
    for c in data.candidates:
        dist = np.full(net.n_nodes, np.inf)
        dist[c.node] = 0.0
        heap = [(0.0, c.node)]
        while heap:
            d, u = heapq.heappop(heap)
            if d > dist[u]:
                continue
            for k in range(net.indptr[u], net.indptr[u + 1]):
                v, nd = net.indices[k], d + net.weights[k]
                if nd < dist[v] and (not bounded or nd <= radius + 1e-9):
                    dist[v] = nd
                    heapq.heappush(heap, (nd, v))
        out.append(np.array([i for i in range(len(data.grid))
                             if dist[data.grid.node[i]] + data.grid.access_s[i] + c.access_s <= radius + 1e-9], dtype=np.int64))
    return tuple(out)


def profile(f):
    pr = cProfile.Profile()
    pr.runcall(f)
    s = io.StringIO()
    pstats.Stats(pr, stream=s).sort_stats("tottime").print_stats(6)
    lines = s.getvalue().splitlines()
    start = next(k for k, x in enumerate(lines) if "ncalls" in x)
    return "\n".join(x.replace(str(DATA.parents[1]) + "/", "") for x in lines[start:] if x.strip())


a, t0 = timed(lambda: naive(SUB, R, False), min(REP, 3))
b, t1 = timed(lambda: naive(SUB, R, True), min(REP, 3))
c, t2 = timed(lambda: service_areas(SUB, R, "station"), REP)
assert all(np.array_equal(x, y) and np.array_equal(x, z) for x, y, z in zip(a, b, c)), "kết quả thay đổi sau tối ưu"
n = len(SUB.candidates)
rows = [["Trước: Dijkstra đầy đủ, mảng NumPy", ms(t0), "1×"],
        ["+ cắt bán kính R", ms(t1), f"{t0['median'] / t1['median']:.1f}×"],
        ["+ danh sách kề, gom ô theo nút đường", ms(t2), f"{t0['median'] / t2['median']:.0f}×"]]

nv, ns = len(np.unique(ds.grid.node)), len({x.node for x in ds.candidates})
dir_rows, dirs = [], []
for radius in ([120.0] if SMOKE else [60.0, 180.0, 300.0]):
    x, ts = timed(lambda: service_areas(ds, radius, "station"), REP)
    y, td = timed(lambda: service_areas(ds, radius, "demand"), 1 if SMOKE else 3)
    assert all(np.array_equal(p, q) for p, q in zip(x, y))
    dir_rows.append([f"{radius:.0f}", ms(ts), ms(td), f"{td['median'] / ts['median']:.1f}"])
    dirs.append({"radius_s": radius, "station_ms": ts, "demand_ms": td})
# Trường hợp ngược lại: ít nút nhu cầu hơn trạm.
few_nodes = np.unique(ds.grid.node)[:: max(1, nv // 30)]
idx = np.nonzero(np.isin(ds.grid.node, few_nodes))[0]
g = ds.grid
few = replace(ds, grid=replace(g, lon=g.lon[idx], lat=g.lat[idx], node=g.node[idx], access_s=g.access_s[idx],
                               population=g.population[idx], weights=g.weights[:, idx]))
_, ts = timed(lambda: service_areas(few, R, "station"), REP)
_, td = timed(lambda: service_areas(few, R, "demand"), REP)
write("r8_routing_perf", "R8 – Hiệu năng bước tính vùng phục vụ", {
    "before_after": {"n_stations": n, "full": t0, "bounded": t1, "optimized": t2},
    "directions": dirs, "few_demand_nodes": {"n_nodes": len(few_nodes), "station_ms": ts, "demand_ms": td},
    "distinct_demand_nodes": nv, "distinct_station_nodes": ns},
    [f"## Trước và sau ({n} trạm, R = {R:.0f} giây)", table(["phiên bản", "ms, trung vị", "tăng tốc"], rows),
     "Cả ba phiên bản cho tập phủ trùng khớp từng phần tử.",
     "### cProfile trước tối ưu", "```\n" + profile(lambda: naive(SUB, R, False)) + "\n```",
     "### cProfile sau tối ưu", "```\n" + profile(lambda: service_areas(SUB, R, "station")) + "\n```",
     "## Hai chiều tính (T4)", f"{ns} nút đường có trạm, {nv:,} nút đường có ô nhu cầu.",
     table(["R (giây)", "từ trạm, ms", "từ nhu cầu, ms", "nhu cầu / trạm"], dir_rows),
     f"Khi chỉ còn {len(few_nodes)} nút nhu cầu (ít hơn {ns} nút trạm), từ trạm mất {ms(ts)} ms còn từ nhu cầu mất {ms(td)} ms."])
