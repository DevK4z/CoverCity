"""Schema Pydantic của API."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MethodName = Literal["greedy", "greedy-cardinality", "milp", "exact", "enumerate"]
ModeName = Literal["nominal", "robust"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class RadiusIn(Strict):
    radius_s: float = Field(180, ge=0, le=1800, description="Bán kính thời gian đi lại R (giây)")


class IsochroneIn(RadiusIn):
    stations: list[int] = Field(max_length=2000)


class OptimizeIn(RadiusIn):
    budget: float = Field(80, ge=0, le=1e9)
    max_stations: int | None = Field(None, ge=0)
    mode: ModeName = "nominal"
    nominal_scenario: int = Field(0, ge=0)
    method: MethodName = "greedy"
    overlap_penalty: float = Field(0, ge=0, description="λ: nhu cầu bị trừ trên một đơn vị Jaccard")
    double_bonus: float = Field(0, ge=0, le=1, description="β: trọng số phủ bậc hai")
    min_double_fraction: float = Field(0, ge=0, le=1, description="ρ: phần nhu cầu phải được phủ kép")
    time_limit_s: float = Field(30, gt=0, le=120)
    mip_gap: float = Field(1e-4, ge=0, le=0.5)


class CurveIn(OptimizeIn):
    budgets: list[float] = Field(min_length=1, max_length=25)


class SolveOut(BaseModel):
    """Kết quả chuẩn M4."""

    status: str
    selected_stations: list[int]
    objective: float | None
    lb: float | None
    ub: float | None
    gap: float | None
    runtime_ms: float
    solver_info: str
    stop_reason: str
    total_cost: float
    guarantee: str | None


class OptimizeOut(BaseModel):
    result: SolveOut
    scenarios: list[str]
    coverage: list[float]
    double_coverage: list[float]
    cover_count: list[int] = Field(description="Số trạm được chọn phủ từng ô")
    outage: list[tuple[int, float]] = Field(description="(trạm, mục tiêu còn lại nếu trạm đó ngừng)")


class CompareOut(BaseModel):
    scenarios: list[str]
    nominal: OptimizeOut
    robust: OptimizeOut
    worst_case_gain: float
    price_of_robustness: float


class CurvePointOut(BaseModel):
    budget: float
    n_stations: int
    coverage: list[float]
    result: SolveOut


class AreaSummary(BaseModel):
    id: str
    name: str
    service: str
    n_cells: int
    n_candidates: int
    n_nodes: int
    n_arcs: int
    population: float
    scenarios: dict[str, str]


class CandidateOut(BaseModel):
    id: int
    name: str
    kind: str
    lon: float
    lat: float
    cost: float


class AreaDetail(AreaSummary):
    candidates: list[CandidateOut]
    cell_lon: list[float]
    cell_lat: list[float]
    cell_size: tuple[float, float]
    weights: list[list[float]]
    boundary: dict[str, Any] | None


class ServiceAreasOut(BaseModel):
    radius_s: float
    covered_cells: list[int]
    covered_demand: list[list[float]]
    reachable_fraction: list[float]


class IsochroneOut(BaseModel):
    segments: list[tuple[float, float, float, float, float]] = Field(description="lon1, lat1, lon2, lat2, giây")
    cells: list[int]


class CustomCell(Strict):
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)
    node: int = Field(ge=0)
    access_s: float = Field(0, ge=0)
    weights: list[float] = Field(min_length=1, max_length=10)


class CustomCandidate(Strict):
    name: str = Field(max_length=200)
    kind: str = Field("parking", max_length=50)
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)
    node: int = Field(ge=0)
    access_s: float = Field(0, ge=0)
    cost: float = Field(gt=0)


class CustomArea(Strict):
    """Khu vực do người dùng nạp; mọi chỉ số ``node`` trỏ vào danh sách ``nodes``."""

    name: str = Field(min_length=1, max_length=200)
    service: str = Field("Trạm dịch vụ", max_length=200)
    scenarios: list[str] = Field(min_length=1, max_length=10)
    nodes: list[tuple[float, float]] = Field(min_length=1, max_length=200_000)
    edges: list[tuple[int, int, float]] = Field(max_length=600_000, description="(từ, đến, giây), có hướng")
    cells: list[CustomCell] = Field(min_length=1, max_length=50_000)
    candidates: list[CustomCandidate] = Field(min_length=1, max_length=2_000)
