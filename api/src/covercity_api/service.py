"""Trạng thái ứng dụng: khu vực đã nạp và bộ nhớ đệm kết quả."""
from __future__ import annotations

import csv
import io
import json
import secrets
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar

import numpy as np
from covercity_core import (Candidate, CoverageInstance, Dataset, DemandGrid, RoadNetwork, SolverConfig,
                            ValidationError)
from covercity_core.analysis import CurvePoint, budget_curve, outage_impact, solve
from covercity_core.coverage import evaluate
from covercity_core.io import load_dataset
from covercity_core.models import SolveResult
from covercity_core.routing import Router, build_instance, isochrone

from . import schemas as sc

T = TypeVar("T")
MAX_CUSTOM = 10
MAX_PARALLEL = 2  # số bài tối ưu chạy cùng lúc
QUEUE_S = 15.0


class NotFound(LookupError):
    pass


class Busy(RuntimeError):
    pass


class _Cache:
    """LRU nhỏ, an toàn luồng (tính trùng thì chỉ tốn công, không sai kết quả)."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.data: OrderedDict[Any, Any] = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key: Any, make: Callable[[], T]) -> T:
        with self.lock:
            if key in self.data:
                self.data.move_to_end(key)
                hit: T = self.data[key]
                return hit
        value = make()
        with self.lock:
            self.data[key] = value
            while len(self.data) > self.size:
                self.data.popitem(last=False)
        return value


class Service:
    def __init__(self, data_dir: Path) -> None:
        self.areas: dict[str, Dataset] = {}
        self.boundaries: dict[str, dict[str, Any]] = {}
        self.instances = _Cache(6)
        self.results = _Cache(256)
        self.routers = _Cache(2)
        self.lock = threading.Lock()
        self.custom: list[str] = []  # khu vực tự nạp, cũ nhất trước
        self.slots = threading.BoundedSemaphore(MAX_PARALLEL)
        for folder in sorted(p for p in data_dir.iterdir() if (p / "meta.json").exists()):
            self.areas[folder.name] = load_dataset(folder)
            b = folder / "boundary.geojson"
            if b.exists():
                self.boundaries[folder.name] = json.loads(b.read_text(encoding="utf-8"))

    def area(self, area_id: str) -> Dataset:
        if area_id not in self.areas:
            raise NotFound(f"Không có khu vực {area_id!r}")
        return self.areas[area_id]

    def public_areas(self) -> list[str]:
        """Khu vực tự nạp không nằm trong danh sách chung: chỉ người nạp biết mã của nó."""
        with self.lock:
            return [a for a in self.areas if a not in self.custom]

    @contextmanager
    def slot(self) -> Iterator[None]:
        """Giữ một chỗ tính toán; quá tải thì báo bận thay vì xếp hàng vô hạn."""
        if not self.slots.acquire(timeout=QUEUE_S):
            raise Busy("Máy chủ đang bận giải bài khác. Hãy thử lại sau ít phút.")
        try:
            yield
        finally:
            self.slots.release()

    def add(self, a: sc.CustomArea, area_id: str | None = None) -> str:
        ns = len(a.scenarios)
        if len(set(a.scenarios)) != ns:
            raise ValidationError("Tên kịch bản bị trùng")
        if any(len(c.weights) != ns for c in a.cells):
            raise ValidationError(f"Mỗi ô phải có đúng {ns} trọng số")
        lon, lat = (np.array(v, dtype=np.float64) for v in zip(*a.nodes))
        w = np.array([c.weights for c in a.cells], dtype=np.float64).T
        grid = DemandGrid(np.array([c.lon for c in a.cells]), np.array([c.lat for c in a.cells]),
                          np.array([c.node for c in a.cells], dtype=np.int64),
                          np.array([c.access_s for c in a.cells], dtype=np.float64), w[0],
                          tuple(a.scenarios), w)
        if bool(np.any(w < 0)):
            raise ValidationError("Trọng số nhu cầu phải không âm")
        cand = tuple(Candidate(j, c.name, c.kind, c.lon, c.lat, c.node, c.access_s, c.cost)
                     for j, c in enumerate(a.candidates))
        ds = Dataset(RoadNetwork.from_edges(len(lon), a.edges, lon, lat), grid, cand,
                     {"name": a.name, "service": a.service, "scenarios": {s: s for s in a.scenarios}})
        with self.lock:
            if len(self.custom) >= MAX_CUSTOM:
                del self.areas[self.custom.pop(0)]
            area_id = area_id or f"custom-{secrets.token_urlsafe(12)}"
            self.custom.append(area_id)
            self.areas[area_id] = ds
        return area_id

    def summary(self, area_id: str) -> sc.AreaSummary:
        ds = self.area(area_id)
        return sc.AreaSummary(
            id=area_id, name=ds.meta.get("name", area_id), service=ds.meta.get("service", ""),
            n_cells=len(ds.grid), n_candidates=len(ds.candidates), n_nodes=ds.network.n_nodes,
            n_arcs=len(ds.network.indices), population=float(ds.grid.population.sum()),
            scenarios=ds.meta["scenarios"])

    def detail(self, area_id: str) -> sc.AreaDetail:
        ds = self.area(area_id)
        return sc.AreaDetail(
            **self.summary(area_id).model_dump(),
            candidates=[sc.CandidateOut(id=j, name=c.name, kind=c.kind, lon=c.lon, lat=c.lat, cost=c.cost)
                        for j, c in enumerate(ds.candidates)],
            cell_lon=ds.grid.lon.tolist(), cell_lat=ds.grid.lat.tolist(), cell_size=cell_size(ds),
            weights=ds.grid.weights.tolist(), boundary=self.boundaries.get(area_id))

    def instance(self, area_id: str, radius_s: float) -> CoverageInstance:
        ds = self.area(area_id)
        return self.instances.get((area_id, radius_s), lambda: build_instance(ds, radius_s))

    def solve(self, area_id: str, q: sc.OptimizeIn, **override: Any) -> tuple[SolverConfig, SolveResult]:
        cfg = config(q, **override)
        inst = self.instance(area_id, q.radius_s)

        def compute() -> SolveResult:
            with self.slot():
                return solve(inst, cfg, q.method)

        return cfg, self.results.get((area_id, q.radius_s, q.method, cfg), compute)

    def optimize(self, area_id: str, q: sc.OptimizeIn, **override: Any) -> sc.OptimizeOut:
        cfg, r = self.solve(area_id, q, **override)
        return self.describe(area_id, q.radius_s, cfg, r)

    def describe(self, area_id: str, radius_s: float, cfg: SolverConfig, r: SolveResult) -> sc.OptimizeOut:
        inst = self.instance(area_id, radius_s)
        ev = evaluate(inst, r.selected_stations, cfg)
        total = np.maximum(inst.weights.sum(axis=1), 1e-12)
        count = np.zeros(inst.n_cells, dtype=np.int64)
        for j in r.selected_stations:
            count[inst.covers[j]] += 1
        return sc.OptimizeOut(
            result=sc.SolveOut(**r.to_dict()), scenarios=list(inst.scenarios),
            coverage=(ev.covered / total).tolist(), double_coverage=(ev.double / total).tolist(),
            cover_count=count.tolist(), outage=outage_impact(inst, r.selected_stations, cfg))

    def compare(self, area_id: str, q: sc.OptimizeIn) -> sc.CompareOut:
        nom, rob = self.optimize(area_id, q, mode="nominal"), self.optimize(area_id, q, mode="robust")
        s = q.nominal_scenario
        return sc.CompareOut(scenarios=nom.scenarios, nominal=nom, robust=rob,
                             worst_case_gain=min(rob.coverage) - min(nom.coverage),
                             price_of_robustness=nom.coverage[s] - rob.coverage[s])

    def curve(self, area_id: str, q: sc.OptimizeIn, budgets: list[float]) -> list[CurvePoint]:
        cfg = config(q)
        inst = self.instance(area_id, q.radius_s)
        key = (area_id, q.radius_s, q.method, cfg, tuple(budgets))

        def compute() -> list[CurvePoint]:
            with self.slot():
                return budget_curve(inst, cfg, budgets, q.method)

        return self.results.get(key, compute)

    def curve_out(self, area_id: str, q: sc.CurveIn) -> list[sc.CurvePointOut]:
        return [sc.CurvePointOut(budget=p.budget, n_stations=p.n_stations, coverage=list(p.coverage),
                                 result=sc.SolveOut(**p.result.to_dict()))
                for p in self.curve(area_id, q, q.budgets)]

    def csv(self, area_id: str, q: sc.OptimizeIn) -> str:
        ds = self.area(area_id)
        inst = self.instance(area_id, q.radius_s)
        _, r = self.solve(area_id, q)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "name", "kind", "lon", "lat", "cost", *(f"demand_{s}" for s in inst.scenarios)])
        for j in r.selected_stations:
            c = ds.candidates[j]
            # Tên lấy từ dữ liệu ngoài: chặn ô bắt đầu bằng ký tự công thức của bảng tính.
            name = "'" + c.name if c.name[:1] in ("=", "+", "-", "@") else c.name
            w.writerow([j, name, c.kind, c.lon, c.lat, c.cost,
                        *(f"{v:.1f}" for v in inst.weights[:, inst.covers[j]].sum(axis=1))])
        return "\ufeff" + buf.getvalue()

    def pdf(self, area_id: str, q: sc.OptimizeIn) -> bytes:
        from .report import build_pdf  # nạp trễ: bản chạy trong trình duyệt chỉ tải ReportLab khi cần

        comparison = self.compare(area_id, q)
        quick = q.model_copy(update={"method": "greedy", "min_double_fraction": 0.0})
        curve = self.curve(area_id, quick, [q.budget * k / 6 for k in range(10)])
        return build_pdf(self.detail(area_id), q, comparison, curve)

    def service_areas(self, area_id: str, radius_s: float) -> sc.ServiceAreasOut:
        inst = self.instance(area_id, radius_s)
        reach = np.zeros(inst.n_cells, dtype=np.bool_)
        for p in inst.covers:
            reach[p] = True
        total = np.maximum(inst.weights.sum(axis=1), 1e-12)
        return sc.ServiceAreasOut(
            radius_s=radius_s, covered_cells=[len(p) for p in inst.covers],
            covered_demand=[inst.weights[:, p].sum(axis=1).tolist() for p in inst.covers],
            reachable_fraction=(inst.weights[:, reach].sum(axis=1) / total).tolist())

    def isochrone(self, area_id: str, stations: list[int], radius_s: float) -> sc.IsochroneOut:
        ds = self.area(area_id)
        router = self.routers.get(area_id, lambda: Router(ds.network.reverse()))
        iso = isochrone(ds, stations, radius_s, router)
        lon, lat = ds.network.lon, ds.network.lat
        inst = self.instance(area_id, radius_s)
        cells = sorted({int(i) for j in stations for i in inst.covers[j]})
        return sc.IsochroneOut(
            segments=[(round(float(lon[a]), 6), round(float(lat[a]), 6), round(float(lon[b]), 6),
                       round(float(lat[b]), 6), round(t, 1)) for a, b, t in iso.segments], cells=cells)


def config(q: sc.OptimizeIn, **override: Any) -> SolverConfig:
    keys = ("budget", "max_stations", "mode", "nominal_scenario", "overlap_penalty", "double_bonus",
            "min_double_fraction", "time_limit_s", "mip_gap")
    return SolverConfig(**{**{k: getattr(q, k) for k in keys}, **override})


def cell_size(ds: Dataset) -> tuple[float, float]:
    """Kích thước ô (độ) = bước nhỏ nhất giữa các tâm khác nhau."""
    out = []
    for v in (ds.grid.lon, ds.grid.lat):
        d = np.diff(np.unique(np.round(v, 6)))
        d = d[d > 5e-5]
        out.append(float(d.min()) if len(d) else 5e-4)
    return out[0], out[1]
