"""Đường đi ngắn nhất và vùng phục vụ, tự cài đặt (R1, T4).

Quy ước hướng: d(i, j) là thời gian đi từ ô i tới trạm j. Vì vậy

* chiều **trạm** ("station"): Dijkstra từ j trên đồ thị *chuyển vị*, |J| lần;
* chiều **nhu cầu** ("demand"): Dijkstra từ nút chứa ô trên đồ thị *gốc*,
  |V_I| lần, với V_I là tập nút phân biệt có ô gắn vào.
"""
from __future__ import annotations

import heapq
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

import numpy as np

from .models import CoverageInstance, Dataset, FloatArray, IntArray, RoadNetwork, ValidationError

Direction = Literal["station", "demand", "auto"]
EPS = 1e-9


class Router:
    """Dijkstra đa nguồn có giới hạn bán kính trên CSR.

    CSR được trải ra danh sách kề Python một lần: truy cập phần tử NumPy trong
    vòng lặp thuần Python chậm hơn nhiều so với list (đo ở bench_r8).
    """

    def __init__(self, network: RoadNetwork) -> None:
        self.n = network.n_nodes
        ptr = network.indptr.tolist()
        arcs = list(zip(network.indices.tolist(), network.weights.tolist()))
        self._adj: list[list[tuple[int, float]]] = [arcs[a:b] for a, b in zip(ptr, ptr[1:])]

    def distances(self, sources: Iterable[tuple[int, float]], radius: float = math.inf) -> dict[int, float]:
        """Khoảng cách từ nguồn gần nhất tới mọi nút trong ``radius``.

        ``sources`` gồm các cặp (nút, thời gian xuất phát).
        """
        limit = radius + EPS
        best: dict[int, float] = {}
        heap: list[tuple[float, int]] = []
        for v, d0 in sources:
            if not 0 <= v < self.n:
                raise ValidationError(f"Nút nguồn {v} không tồn tại")
            if d0 < 0:
                raise ValidationError("Thời gian xuất phát không được âm")
            if d0 <= limit and d0 < best.get(v, math.inf):
                best[v] = d0
                heap.append((d0, v))
        heapq.heapify(heap)
        adj = self._adj
        pop, push, get, inf = heapq.heappop, heapq.heappush, best.get, math.inf
        while heap:
            d, u = pop(heap)
            if d > best[u]:
                continue
            for v, w in adj[u]:
                nd = d + w
                if nd <= limit and nd < get(v, inf):
                    best[v] = nd
                    push(heap, (nd, v))
        return best


def choose_direction(dataset: Dataset) -> Literal["station", "demand"]:
    """Chọn chiều có ít lần chạy Dijkstra hơn (T4)."""
    n_station = len({c.node for c in dataset.candidates})
    n_demand = len(np.unique(dataset.grid.node))
    return "demand" if n_demand < n_station else "station"


def service_areas(dataset: Dataset, radius_s: float, direction: Direction = "auto") -> tuple[IntArray, ...]:
    """P_j = {i : access_i + d_G(node_i, node_j) + access_j <= R} cho mọi j."""
    if not (math.isfinite(radius_s) and radius_s >= 0):
        raise ValidationError("Bán kính phục vụ phải hữu hạn và không âm")
    if direction not in ("station", "demand", "auto"):
        raise ValidationError(f"Chiều tính không hợp lệ: {direction}")
    if direction == "auto":
        direction = choose_direction(dataset)
    if direction == "station":
        return _from_stations(dataset, radius_s)
    return _from_demand(dataset, radius_s)


def _cells_by_node(grid_node: IntArray) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for i, v in enumerate(grid_node.tolist()):
        out.setdefault(v, []).append(i)
    return out


def _from_stations(ds: Dataset, radius: float) -> tuple[IntArray, ...]:
    router = Router(ds.network.reverse())
    at_node = _cells_by_node(ds.grid.node)
    access = ds.grid.access_s.tolist()
    stations: dict[int, list[int]] = {}
    for j, c in enumerate(ds.candidates):
        stations.setdefault(c.node, []).append(j)
    out: list[IntArray] = [np.empty(0, dtype=np.int64)] * len(ds.candidates)
    # Mỗi nhãn Dijkstra chỉ sống trong một vòng lặp: giữ tất cả tốn hơn 1 GB khi R = 10 phút.
    for node, js in stations.items():
        near = [(d + access[i], i) for v, d in router.distances([(node, 0.0)], radius).items()
                if v in at_node for i in at_node[v]]
        for j in js:
            room = radius + EPS - ds.candidates[j].access_s
            out[j] = np.array(sorted(i for t, i in near if t <= room), dtype=np.int64)
    return tuple(out)


def _from_demand(ds: Dataset, radius: float) -> tuple[IntArray, ...]:
    router = Router(ds.network)
    access = ds.grid.access_s.tolist()
    stations: dict[int, list[int]] = {}
    for j, c in enumerate(ds.candidates):
        stations.setdefault(c.node, []).append(j)
    covers: list[list[int]] = [[] for _ in ds.candidates]
    for v, cells in _cells_by_node(ds.grid.node).items():
        dist = router.distances([(v, 0.0)], radius)
        for node, js in stations.items():
            d = dist.get(node)
            if d is None:
                continue
            for j in js:
                room = radius + EPS - ds.candidates[j].access_s
                covers[j].extend(i for i in cells if d + access[i] <= room)
    return tuple(np.array(sorted(p), dtype=np.int64) for p in covers)


@dataclass(frozen=True)
class Isochrone:
    """Phần mạng đường tới được trạm gần nhất trong R, kèm thời gian."""

    nodes: dict[int, float]
    segments: list[tuple[int, int, float]]


def isochrone(dataset: Dataset, stations: Iterable[int], radius_s: float,
              router: Router | None = None) -> Isochrone:
    """Isochrone đa nguồn: thời gian tới trạm gần nhất trong ``stations``.

    ``router`` (nếu có) phải dựng trên đồ thị chuyển vị.
    """
    if not (math.isfinite(radius_s) and radius_s >= 0):
        raise ValidationError("Bán kính phục vụ phải hữu hạn và không âm")
    sources = []
    for j in stations:
        if not 0 <= j < len(dataset.candidates):
            raise ValidationError(f"Trạm {j} không tồn tại")
        sources.append((dataset.candidates[j].node, dataset.candidates[j].access_s))
    rt = router or Router(dataset.network.reverse())
    dist = rt.distances(sources, radius_s)
    segments: dict[tuple[int, int], float] = {}
    for u, du in dist.items():
        for v, w in rt._adj[u]:
            if v in dist and du + w <= radius_s + EPS:
                key = (min(u, v), max(u, v))
                t = max(du, dist[v])
                segments[key] = min(t, segments.get(key, math.inf))
    return Isochrone(dist, [(a, b, t) for (a, b), t in segments.items()])


def coverage_matrix(covers: tuple[IntArray, ...], n_cells: int) -> np.ndarray[tuple[int, int], np.dtype[np.bool_]]:
    """a_ij dạng nhị phân, |I| x |J|."""
    a = np.zeros((n_cells, len(covers)), dtype=np.bool_)
    for j, p in enumerate(covers):
        a[p, j] = True
    return a


def jaccard_matrix(covers: tuple[IntArray, ...], n_cells: int) -> FloatArray:
    """o_jk = |P_j ∩ P_k| / |P_j ∪ P_k|; quy ước 0 nếu hợp rỗng; đường chéo 0."""
    a = coverage_matrix(covers, n_cells).astype(np.float32)
    inter = (a.T @ a).astype(np.float64)
    size = inter.diagonal().copy()
    union = size[:, None] + size[None, :] - inter
    out: FloatArray = np.divide(inter, union, out=np.zeros_like(inter), where=union > 0)
    np.fill_diagonal(out, 0.0)
    return out


def build_instance(dataset: Dataset, radius_s: float, direction: Direction = "auto") -> CoverageInstance:
    return CoverageInstance(service_areas(dataset, radius_s, direction), dataset.grid.weights,
                            np.array([c.cost for c in dataset.candidates], dtype=np.float64),
                            dataset.grid.scenarios)
