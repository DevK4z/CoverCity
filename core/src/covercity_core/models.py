"""Kiểu dữ liệu chuẩn hóa dùng chung (M1, M4)."""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
Mode = Literal["nominal", "robust"]


class ValidationError(ValueError):
    """Dữ liệu hoặc cấu hình đầu vào không hợp lệ."""


@dataclass(frozen=True)
class RoadNetwork:
    """Đồ thị có hướng dạng CSR; trọng số cung là thời gian đi (giây)."""

    indptr: IntArray
    indices: IntArray
    weights: FloatArray
    lon: FloatArray
    lat: FloatArray

    def __post_init__(self) -> None:
        n = len(self.lon)
        if len(self.lat) != n or len(self.indptr) != n + 1:
            raise ValidationError("Mạng đường: kích thước lon/lat/indptr không khớp")
        if len(self.indices) != len(self.weights) or int(self.indptr[-1]) != len(self.indices):
            raise ValidationError("Mạng đường: kích thước indices/weights không khớp")
        if int(self.indptr[0]) != 0 or bool(np.any(np.diff(self.indptr) < 0)):
            raise ValidationError("Mạng đường: indptr phải bắt đầu từ 0 và không giảm")
        if len(self.indices) and (int(self.indices.min()) < 0 or int(self.indices.max()) >= n):
            raise ValidationError("Mạng đường: chỉ số nút ngoài phạm vi")
        if not bool(np.all(np.isfinite(self.weights) & (self.weights >= 0))):
            raise ValidationError("Mạng đường: thời gian đi phải hữu hạn và không âm")

    @property
    def n_nodes(self) -> int:
        return len(self.lon)

    @classmethod
    def from_edges(cls, n: int, edges: Sequence[tuple[int, int, float]],
                   lon: FloatArray | None = None, lat: FloatArray | None = None) -> RoadNetwork:
        for u, v, _ in edges:
            if not (0 <= u < n and 0 <= v < n):
                raise ValidationError(f"Cung ({u}, {v}) ngoài phạm vi 0..{n - 1}")
        src = np.array([e[0] for e in edges], dtype=np.int64)
        order = np.argsort(src, kind="stable")
        dst = np.array([e[1] for e in edges], dtype=np.int64)[order]
        w = np.array([e[2] for e in edges], dtype=np.float64)[order]
        indptr = np.concatenate([[0], np.cumsum(np.bincount(src.astype(np.intp), minlength=n))]).astype(np.int64)
        zero = np.zeros(n, dtype=np.float64)
        return cls(indptr, dst, w, zero if lon is None else lon, zero if lat is None else lat)

    def reverse(self) -> RoadNetwork:
        """Đồ thị chuyển vị: d_rev(a, b) = d(b, a)."""
        src = np.repeat(np.arange(self.n_nodes, dtype=np.int64), np.diff(self.indptr).astype(np.intp))
        order = np.argsort(self.indices, kind="stable")
        counts = np.bincount(self.indices.astype(np.intp), minlength=self.n_nodes)
        indptr = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)
        return RoadNetwork(indptr, src[order], self.weights[order], self.lon, self.lat)


@dataclass(frozen=True)
class DemandGrid:
    """Tập ô nhu cầu I; ``weights[s, i]`` là w_i^(s)."""

    lon: FloatArray
    lat: FloatArray
    node: IntArray
    access_s: FloatArray
    population: FloatArray
    scenarios: tuple[str, ...]
    weights: FloatArray

    def __post_init__(self) -> None:
        n = len(self.lon)
        if any(len(a) != n for a in (self.lat, self.node, self.access_s, self.population)):
            raise ValidationError("Lưới nhu cầu: các cột không cùng độ dài")
        if self.weights.shape != (len(self.scenarios), n):
            raise ValidationError("Lưới nhu cầu: ma trận trọng số phải có dạng |S| x |I|")

    def __len__(self) -> int:
        return len(self.lon)


@dataclass(frozen=True)
class Candidate:
    id: int
    name: str
    kind: str
    lon: float
    lat: float
    node: int
    access_s: float
    cost: float


@dataclass(frozen=True)
class Dataset:
    network: RoadNetwork
    grid: DemandGrid
    candidates: tuple[Candidate, ...]
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        n = self.network.n_nodes
        nodes = [c.node for c in self.candidates] + self.grid.node.tolist()
        if any(not 0 <= v < n for v in nodes):
            raise ValidationError("Ô hoặc trạm gắn vào nút không tồn tại trên mạng đường")
        if any(not (math.isfinite(c.cost) and c.cost > 0) for c in self.candidates):
            raise ValidationError("Chi phí trạm phải dương")
        acc = [c.access_s for c in self.candidates] + self.grid.access_s.tolist()
        if any(not (math.isfinite(a) and a >= 0) for a in acc):
            raise ValidationError("Thời gian tiếp cận phải hữu hạn và không âm")


@dataclass(frozen=True)
class CoverageInstance:
    """Bài toán tổ hợp thuần: P_j, w_i^(s), c_j (không còn phụ thuộc bản đồ)."""

    covers: tuple[IntArray, ...]
    weights: FloatArray
    costs: FloatArray
    scenarios: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.weights.ndim != 2 or self.weights.shape[0] != len(self.scenarios) or not self.scenarios:
            raise ValidationError("Trọng số phải có dạng |S| x |I| với |S| >= 1")
        if not bool(np.all(np.isfinite(self.weights) & (self.weights >= 0))):
            raise ValidationError("Trọng số nhu cầu phải hữu hạn và không âm")
        if len(self.costs) != len(self.covers):
            raise ValidationError("Số chi phí khác số trạm")
        if not bool(np.all(np.isfinite(self.costs) & (self.costs > 0))):
            raise ValidationError("Chi phí trạm phải dương")
        for p in self.covers:
            if len(p) and (int(p.min()) < 0 or int(p.max()) >= self.n_cells):
                raise ValidationError("Tập phủ chứa ô ngoài phạm vi")
            if len(np.unique(p)) != len(p):
                raise ValidationError("Tập phủ chứa ô lặp")

    @classmethod
    def build(cls, covers: Sequence[Sequence[int]], weights: Any, costs: Sequence[float],
              scenarios: Sequence[str] | None = None) -> CoverageInstance:
        w = np.atleast_2d(np.asarray(weights, dtype=np.float64))
        names = tuple(scenarios) if scenarios else tuple(f"s{k}" for k in range(len(w)))
        return cls(tuple(np.array(sorted(set(p)), dtype=np.int64) for p in covers), w,
                   np.asarray(costs, dtype=np.float64), names)

    @property
    def n_cells(self) -> int:
        return int(self.weights.shape[1])

    @property
    def n_stations(self) -> int:
        return len(self.covers)


@dataclass(frozen=True)
class SolverConfig:
    """Tham số tối ưu.

    ``overlap_penalty`` (λ) tính theo đơn vị nhu cầu trên một đơn vị Jaccard;
    ``double_bonus`` (β) là trọng số phủ bậc hai; ``min_double_fraction`` (ρ)
    buộc phần nhu cầu phủ kép tối thiểu trong mọi kịch bản được xét.
    """

    budget: float
    max_stations: int | None = None
    mode: Mode = "nominal"
    nominal_scenario: int = 0
    overlap_penalty: float = 0.0
    double_bonus: float = 0.0
    min_double_fraction: float = 0.0
    time_limit_s: float = 60.0
    mip_gap: float = 1e-6

    def __post_init__(self) -> None:
        if not (math.isfinite(self.budget) and self.budget >= 0):
            raise ValidationError("Ngân sách phải hữu hạn và không âm")
        if self.max_stations is not None and self.max_stations < 0:
            raise ValidationError("Giới hạn số trạm không được âm")
        if self.mode not in ("nominal", "robust"):
            raise ValidationError(f"Chế độ không hợp lệ: {self.mode}")
        if not (math.isfinite(self.overlap_penalty) and self.overlap_penalty >= 0):
            raise ValidationError("Hệ số phạt chồng lấn phải hữu hạn và không âm")
        if not 0 <= self.double_bonus <= 1:
            raise ValidationError("Trọng số phủ kép phải thuộc [0, 1] (để hàm mục tiêu dưới môđun)")
        if not 0 <= self.min_double_fraction <= 1:
            raise ValidationError("Tỷ lệ phủ kép tối thiểu phải thuộc [0, 1]")
        if not self.time_limit_s > 0:
            raise ValidationError("Giới hạn thời gian phải dương")
        if not self.mip_gap >= 0:
            raise ValidationError("Sai số tối ưu không được âm")

    def active_scenarios(self, n: int) -> tuple[int, ...]:
        if self.mode == "robust":
            return tuple(range(n))
        if not 0 <= self.nominal_scenario < n:
            raise ValidationError("Kịch bản danh định không tồn tại")
        return (self.nominal_scenario,)


def relative_gap(lb: float, ub: float) -> float:
    """gap = (UB - LB) / max(1e-9, |LB|) (M4)."""
    return max(0.0, ub - lb) / max(1e-9, abs(lb))


@dataclass(frozen=True)
class SolveResult:
    """Kết quả chuẩn M4. ``status``: optimal | feasible | infeasible | unknown."""

    status: str
    selected_stations: tuple[int, ...]
    objective: float | None
    lb: float | None
    ub: float | None
    gap: float | None
    runtime_ms: float
    solver_info: str
    stop_reason: str
    total_cost: float = 0.0
    guarantee: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["selected_stations"] = list(self.selected_stations)
        return d
