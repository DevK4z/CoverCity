"""Phân tích kịch bản, đường cong ngân sách và kiểm tra bất biến (F4, F5, M2)."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np

from .coverage import branch_and_bound, enumerate_all, evaluate, greedy_budget, greedy_cardinality, greedy_robust
from .milp import solve_milp
from .models import CoverageInstance, SolveResult, SolverConfig, ValidationError

Method = Literal["greedy", "greedy-cardinality", "milp", "exact", "enumerate"]
METHODS: tuple[Method, ...] = ("greedy", "greedy-cardinality", "milp", "exact", "enumerate")


def solve(inst: CoverageInstance, cfg: SolverConfig, method: Method = "greedy") -> SolveResult:
    """Điểm vào chung; "greedy" tự chọn bản ngân sách hoặc bền vững."""
    if method == "greedy":
        simple = cfg.mode == "nominal" and cfg.overlap_penalty == 0
        return greedy_budget(inst, cfg) if simple else greedy_robust(inst, cfg)
    if method == "greedy-cardinality":
        return greedy_cardinality(inst, cfg)
    if method == "milp":
        # Bản rút gọn tương đương về giá trị tối ưu; bản đầy đủ dùng ở ca nhỏ.
        return solve_milp(inst, cfg, strict_links=inst.n_stations <= 40)
    if method == "exact":
        return branch_and_bound(inst, cfg)
    if method == "enumerate":
        return enumerate_all(inst, cfg)
    raise ValidationError(f"Thuật toán không hỗ trợ: {method}")


@dataclass(frozen=True)
class Comparison:
    """``table[k][s]``: phần nhu cầu được phủ của nghiệm k ở kịch bản s."""

    scenarios: tuple[str, ...]
    nominal: SolveResult
    robust: SolveResult
    nominal_coverage: tuple[float, ...]
    robust_coverage: tuple[float, ...]

    @property
    def worst_case_gain(self) -> float:
        return min(self.robust_coverage) - min(self.nominal_coverage)

    @property
    def price_of_robustness(self) -> float:
        """Phần bao phủ mất đi ở kịch bản danh định khi chọn nghiệm bền vững."""
        return self.nominal_coverage[self._nominal_index] - self.robust_coverage[self._nominal_index]

    _nominal_index: int = 0


def coverage_fractions(inst: CoverageInstance, selected: Iterable[int], cfg: SolverConfig) -> tuple[float, ...]:
    total = inst.weights.sum(axis=1)
    cov = evaluate(inst, selected, cfg).covered
    return tuple(np.divide(cov, total, out=np.zeros_like(cov), where=total > 0).tolist())


def compare_nominal_robust(inst: CoverageInstance, cfg: SolverConfig, method: Method = "milp") -> Comparison:
    nom_cfg, rob_cfg = replace(cfg, mode="nominal"), replace(cfg, mode="robust")
    nom, rob = solve(inst, nom_cfg, method), solve(inst, rob_cfg, method)
    if nom.objective is None or rob.objective is None:
        raise ValidationError("Không có nghiệm khả thi để so sánh")
    return Comparison(inst.scenarios, nom, rob, coverage_fractions(inst, nom.selected_stations, cfg),
                      coverage_fractions(inst, rob.selected_stations, cfg), cfg.nominal_scenario)


@dataclass(frozen=True)
class CurvePoint:
    budget: float
    n_stations: int
    coverage: tuple[float, ...]
    result: SolveResult


def budget_curve(inst: CoverageInstance, cfg: SolverConfig, budgets: Sequence[float],
                 method: Method = "greedy") -> list[CurvePoint]:
    out = []
    for b in sorted(budgets):
        r = solve(inst, replace(cfg, budget=b), method)
        out.append(CurvePoint(b, len(r.selected_stations), coverage_fractions(inst, r.selected_stations, cfg), r))
    return out


def outage_impact(inst: CoverageInstance, selected: Sequence[int], cfg: SolverConfig) -> list[tuple[int, float]]:
    """Mục tiêu còn lại khi từng trạm ngừng hoạt động, xếp từ tệ nhất."""
    rows = [(j, evaluate(inst, [k for k in selected if k != j], cfg).objective) for j in selected]
    return sorted(rows, key=lambda r: (r[1], r[0]))


def check_submodularity(inst: CoverageInstance, cfg: SolverConfig, trials: int = 200, seed: int = 0) -> bool:
    """Kiểm tra ngẫu nhiên f(A+x)-f(A) >= f(B+x)-f(B) và đơn điệu, với A ⊆ B.

    Trả về False nếu gặp phản ví dụ. Đây là phép thử, không phải chứng minh.
    """
    rng = np.random.default_rng(seed)
    n = inst.n_stations

    def f(s: set[int]) -> float:
        return evaluate(inst, s, cfg).objective

    for _ in range(trials if n else 0):
        big = {j for j in range(n) if rng.random() < 0.5}
        small = {j for j in big if rng.random() < 0.5}
        x = int(rng.integers(n))
        eps = 1e-7 * max(1.0, abs(f(big | {x})))
        if f(big) < f(small) - eps:
            return False
        if x not in big and f(small | {x}) - f(small) < f(big | {x}) - f(big) - eps:
            return False
    return True
