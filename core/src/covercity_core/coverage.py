"""Thuật toán bao phủ cực đại, tự cài đặt (R1, T1, T2).

Mục tiêu chung, với m_i(S) là số trạm trong S phủ ô i:

    f(S) = min_{s active} sum_i w_i^(s) (1[m_i >= 1] + β 1[m_i >= 2]) - λ sum_{j<k in S} o_jk

Khi chỉ có một kịch bản, λ = 0 và 0 <= β <= 1 thì f đơn điệu và dưới môđun; các
bảo đảm lý thuyết chỉ được báo cáo trong đúng phạm vi đó.
"""
from __future__ import annotations

import itertools
import math
import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

import numpy as np

from .models import (CoverageInstance, FloatArray, IntArray, SolveResult, SolverConfig, ValidationError,
                     relative_gap)
from .routing import coverage_matrix, jaccard_matrix

TOL = 1e-9
MAX_ENUM = 20
Rule = Literal["gain", "ratio"]


@dataclass(frozen=True)
class Evaluation:
    """Giá trị của một tập trạm, tính trực tiếp từ định nghĩa."""

    covered: FloatArray  # theo mọi kịch bản
    double: FloatArray
    overlap: float
    cost: float
    objective: float
    feasible: bool


def cost_tolerance(budget: float) -> float:
    return TOL * max(1.0, budget)


def evaluate(inst: CoverageInstance, selected: Iterable[int], cfg: SolverConfig) -> Evaluation:
    """Đánh giá độc lập với mọi bộ giải; dùng để chứng nhận LB."""
    sel = sorted(set(selected))
    if any(not 0 <= j < inst.n_stations for j in sel):
        raise ValidationError("Trạm được chọn không tồn tại")
    count = np.zeros(inst.n_cells, dtype=np.int64)
    for j in sel:
        count[inst.covers[j]] += 1
    covered = inst.weights @ (count >= 1).astype(np.float64)
    double = inst.weights @ (count >= 2).astype(np.float64)
    overlap = 0.0
    if cfg.overlap_penalty > 0:
        for a, b in itertools.combinations(sel, 2):
            inter = len(np.intersect1d(inst.covers[a], inst.covers[b], assume_unique=True))
            union = len(inst.covers[a]) + len(inst.covers[b]) - inter
            overlap += inter / union if union else 0.0
    act = list(cfg.active_scenarios(len(inst.scenarios)))
    objective = float((covered + cfg.double_bonus * double)[act].min()) - cfg.overlap_penalty * overlap
    cost = float(inst.costs[sel].sum())
    total = inst.weights.sum(axis=1)
    feasible = (cost <= cfg.budget + cost_tolerance(cfg.budget)
                and (cfg.max_stations is None or len(sel) <= cfg.max_stations)
                and bool(np.all(double[act] >= cfg.min_double_fraction * total[act] - 1e-6)))
    return Evaluation(covered, double, overlap, cost, objective, feasible)


class _Problem:
    """Dữ liệu tính sẵn để lấy lợi ích biên của mọi trạm bằng một phép nhân ma trận."""

    def __init__(self, inst: CoverageInstance, cfg: SolverConfig) -> None:
        self.inst, self.cfg = inst, cfg
        self.act = list(cfg.active_scenarios(len(inst.scenarios)))
        self.at: FloatArray = coverage_matrix(inst.covers, inst.n_cells).T.astype(np.float64)
        self.w: FloatArray = inst.weights[self.act].T
        self.need = cfg.min_double_fraction * self.w.sum(axis=0)
        self.pen: FloatArray | None = None
        if cfg.overlap_penalty > 0:
            self.pen = cfg.overlap_penalty * jaccard_matrix(inst.covers, inst.n_cells)
        self.limit = cfg.budget + cost_tolerance(cfg.budget)
        self.kmax = inst.n_stations if cfg.max_stations is None else cfg.max_stations

    def count(self, sel: Iterable[int]) -> IntArray:
        c = np.zeros(self.inst.n_cells, dtype=np.int64)
        for j in sel:
            c[self.inst.covers[j]] += 1
        return c

    def gains(self, count: IntArray) -> FloatArray:
        """Ma trận |J| x |S_active| lợi ích biên về bao phủ (chưa trừ phạt)."""
        factor = (count == 0) + self.cfg.double_bonus * (count == 1)
        out: FloatArray = self.at @ (self.w * factor[:, None])
        return out

    def value(self, count: IntArray) -> FloatArray:
        out: FloatArray = ((count >= 1) + self.cfg.double_bonus * (count >= 2)) @ self.w
        return out

    def penalty_to(self, sel: list[int]) -> FloatArray:
        if self.pen is None:
            return np.zeros(self.inst.n_stations)
        out: FloatArray = self.pen[:, sel].sum(axis=1)
        return out

    def penalty(self, sel: list[int]) -> float:
        return 0.0 if self.pen is None else float(self.pen[np.ix_(sel, sel)].sum()) / 2

    def bound(self, sel: list[int], pool: IntArray, budget: float, slots: int) -> float:
        """Cận trên của f(S ∪ T) với T ⊆ pool, c(T) <= budget, |T| <= slots.

        Dưới môđun cho f_s(S ∪ T) <= f_s(S) + sum_{j in T} Δ_s(j | S); nới lỏng tổng
        đó thành ba lô liên tục và thành tổng ``slots`` lợi ích lớn nhất. Phần phạt
        chỉ tăng theo T nên phạt của S vẫn cho cận trên hợp lệ.
        """
        count = self.count(sel)
        base = self.value(count)
        gains = self.gains(count)[pool]
        costs = self.inst.costs[pool]
        fit = costs <= budget
        gains, costs = gains[fit], costs[fit]
        best = math.inf
        for s in range(len(self.act)):
            g = gains[:, s]
            order = np.argsort(-g / costs, kind="stable")
            cum = np.cumsum(costs[order])
            full = int(np.searchsorted(cum, budget, side="right"))
            knap = float(g[order[:full]].sum())
            if full < len(order):
                room = budget - (float(cum[full - 1]) if full else 0.0)
                knap += float(g[order[full]] * room / costs[order[full]])
            top = float(np.sort(g)[::-1][:slots].sum())
            best = min(best, float(base[s]) + min(knap, top))
        return best - self.penalty(sel)

    def global_bound(self, prefixes: Iterable[list[int]]) -> float:
        """Cận trên của OPT: min qua các S của bound(S, J, B, K) bỏ phần phạt.

        Hợp lệ vì f_s(OPT) <= f_s(S ∪ OPT) và phạt không âm.
        """
        everyone = np.arange(self.inst.n_stations)
        return min(self.bound(s, everyone, self.limit, self.kmax) + self.penalty(s) for s in prefixes)


def _result(p: _Problem, sel: Iterable[int], ub: float, t0: float, info: str, stop: str,
            guarantee: str | None = None, proven: bool = False) -> SolveResult:
    chosen = tuple(sorted(sel))
    ev = evaluate(p.inst, chosen, p.cfg)
    lb = ev.objective
    ub = lb if proven else max(ub, lb)
    gap = relative_gap(lb, ub)
    status = "optimal" if proven or ub - lb <= TOL * max(1.0, abs(ub)) else "feasible"
    return SolveResult(status, chosen, lb, lb, ub, gap, (time.perf_counter() - t0) * 1e3, info, stop,
                       ev.cost, guarantee)


def _empty_result(status: str, t0: float, info: str, stop: str, ub: float | None = None) -> SolveResult:
    return SolveResult(status, (), None, None, ub, None, (time.perf_counter() - t0) * 1e3, info, stop)


# --------------------------------------------------------------------------- chính xác


def enumerate_all(inst: CoverageInstance, cfg: SolverConfig) -> SolveResult:
    """Liệt kê mọi tập con: chuẩn đối chứng N2, chỉ cho |J| <= 20."""
    if inst.n_stations > MAX_ENUM:
        raise ValidationError(f"Vét cạn chỉ hỗ trợ tối đa {MAX_ENUM} trạm")
    t0 = time.perf_counter()
    p = _Problem(inst, cfg)
    best: tuple[int, ...] | None = None
    best_value = -math.inf
    for r in range(min(inst.n_stations, p.kmax) + 1):
        for sel in itertools.combinations(range(inst.n_stations), r):
            if inst.costs[list(sel)].sum() > p.limit:
                continue
            ev = evaluate(inst, sel, cfg)
            if ev.feasible and ev.objective > best_value + TOL:
                best, best_value = sel, ev.objective
    if best is None:
        return _empty_result("infeasible", t0, "enumeration", "exhausted")
    return _result(p, best, best_value, t0, "enumeration", "exhausted", "optimal", proven=True)


def branch_and_bound(inst: CoverageInstance, cfg: SolverConfig) -> SolveResult:
    """Nhánh cận theo chiều sâu với cận trên dưới môđun ``_Problem.bound``."""
    t0 = time.perf_counter()
    p = _Problem(inst, cfg)
    order = np.argsort(-p.gains(p.count([])).min(axis=1, initial=math.inf) / inst.costs, kind="stable")
    best: list[int] | None = None
    best_value = -math.inf
    if cfg.min_double_fraction == 0:
        best = _greedy(p, "ratio")[-1]
        best_value = evaluate(inst, best, cfg).objective
    # Ngăn xếp: (vị trí tiếp theo trong order, tập đã chọn, cận trên của nút cha)
    stack: list[tuple[int, list[int], float]] = [(0, [], math.inf)]
    nodes = 0
    while stack:
        if time.perf_counter() - t0 > cfg.time_limit_s:
            ub = max(best_value, max(b for _, _, b in stack), 0.0)
            ub = min(ub, p.global_bound([[]]))
            info = f"branch-and-bound, {nodes} nút"
            if best is None:
                return _empty_result("unknown", t0, info, "time_limit", ub)
            return _result(p, best, ub, t0, info, "time_limit")
        pos, sel, parent = stack.pop()
        nodes += 1
        if parent <= best_value + TOL:
            continue
        ev = evaluate(inst, sel, cfg)
        if ev.feasible and ev.objective > best_value + TOL:
            best, best_value = sel, ev.objective
        if pos == len(order) or len(sel) == p.kmax:
            continue
        bound = p.bound(sel, order[pos:], p.limit - ev.cost, p.kmax - len(sel))
        if bound <= best_value + TOL:
            continue
        j = int(order[pos])
        stack.append((pos + 1, sel, bound))
        if ev.cost + inst.costs[j] <= p.limit:
            stack.append((pos + 1, [*sel, j], bound))
    info = f"branch-and-bound, {nodes} nút"
    if best is None:
        return _empty_result("infeasible", t0, info, "exhausted")
    return _result(p, best, best_value, t0, info, "exhausted", "optimal", proven=True)


# --------------------------------------------------------------------------- tham lam


def _greedy(p: _Problem, rule: Rule, start: Iterable[int] = ()) -> list[list[int]]:
    """Tham lam; trả về dãy các tập trung gian (phần tử cuối là nghiệm).

    ``gain`` chọn lợi ích biên lớn nhất, ``ratio`` chọn lợi ích/chi phí lớn nhất.
    Với max–min, trạm hòa được phân định bằng lợi ích trung bình các kịch bản.
    """
    sel = list(start)
    trace = [list(sel)]
    spent = float(p.inst.costs[sel].sum())
    count = p.count(sel)
    while len(sel) < p.kmax:
        gains = p.gains(count)
        base = p.value(count)
        extra = p.penalty_to(sel)
        delta = (base + gains).min(axis=1) - base.min() - extra
        mean = gains.mean(axis=1) - extra
        ok = p.inst.costs <= p.limit - spent
        ok[sel] = False
        ok &= (delta > TOL) | ((delta > -TOL) & (mean > TOL))
        if not ok.any():
            break
        scale = p.inst.costs if rule == "ratio" else np.ones(p.inst.n_stations)
        idx = np.nonzero(ok)[0]
        first, second = np.round(delta[idx] / scale[idx], 9), mean[idx] / scale[idx]
        j = int(idx[np.lexsort((idx, -second, -first))[0]])
        sel.append(j)
        spent += float(p.inst.costs[j])
        count[p.inst.covers[j]] += 1
        trace.append(list(sel))
    return trace


def _require_greedy(cfg: SolverConfig) -> None:
    if cfg.min_double_fraction > 0:
        raise ValidationError("Tham lam không hỗ trợ ràng buộc phủ kép tối thiểu; hãy dùng MILP")


def _submodular(p: _Problem) -> bool:
    return len(p.act) == 1 and p.pen is None


def greedy_cardinality(inst: CoverageInstance, cfg: SolverConfig) -> SolveResult:
    """Tham lam chuẩn theo lợi ích biên (Nemhauser–Wolsey–Fisher 1978)."""
    _require_greedy(cfg)
    t0 = time.perf_counter()
    p = _Problem(inst, cfg)
    trace = _greedy(p, "gain")
    # Ngân sách không ảnh hưởng (hoặc chỉ là một ràng buộc số lượng) thì mới có 1 - 1/e.
    uniform = inst.n_stations == 0 or bool(np.ptp(inst.costs) <= TOL)
    slack = float(np.sort(inst.costs)[::-1][:p.kmax].sum()) <= p.limit
    ok = _submodular(p) and (uniform or slack)
    return _result(p, trace[-1], p.global_bound(trace), t0, "greedy-cardinality", "no_candidate",
                   "1-1/e" if ok else None)


def greedy_budget(inst: CoverageInstance, cfg: SolverConfig, seed_size: int = 0) -> SolveResult:
    """Tham lam có ngân sách (Khuller–Moss–Naor 1999).

    ``seed_size=0``: tham lam theo tỷ số, so với phần tử đơn tốt nhất.
    ``seed_size=3``: duyệt mọi tập khởi đầu tới 3 phần tử, đạt 1 - 1/e nhưng tốn
    O(|J|^3) lần tham lam, nên chỉ dùng cho ca nhỏ.
    """
    _require_greedy(cfg)
    if seed_size not in (0, 3):
        raise ValidationError("seed_size phải là 0 hoặc 3")
    if seed_size == 3 and inst.n_stations > 40:
        raise ValidationError("Duyệt bộ 3 chỉ hỗ trợ tối đa 40 trạm")
    t0 = time.perf_counter()
    p = _Problem(inst, cfg)
    trace = _greedy(p, "ratio")
    pool = [trace[-1]]
    stop = "no_candidate"
    if p.kmax >= 1:
        pool += [[j] for j in range(inst.n_stations) if inst.costs[j] <= p.limit]
    if seed_size == 3:
        for r in (2, 3):
            for seed in itertools.combinations(range(inst.n_stations), r):
                if r > p.kmax or inst.costs[list(seed)].sum() > p.limit:
                    continue
                pool.append(_greedy(p, "ratio", seed)[-1] if r == 3 else list(seed))
        stop = "exhausted"
    best = max(pool, key=lambda s: evaluate(inst, s, cfg).objective)
    guarantee = None
    if _submodular(p) and cfg.max_stations is None:
        guarantee = "1-1/e" if seed_size == 3 else "1-1/sqrt(e)"
    return _result(p, best, p.global_bound(trace), t0, f"greedy-budget(seed={seed_size})", stop, guarantee)


def _local_search(p: _Problem, sel: list[int], deadline: float) -> tuple[list[int], str]:
    """Cải thiện bằng thêm / đổi một trạm cho tới cực trị địa phương."""
    current = evaluate(p.inst, sel, p.cfg).objective
    while True:
        best_move: list[int] | None = None
        best_value = current + 1e-7 * max(1.0, abs(current))
        for out in [None, *sel]:
            if time.perf_counter() > deadline:
                return sel, "time_limit"
            keep = [j for j in sel if j != out]
            if len(keep) >= p.kmax:
                continue
            count = p.count(keep)
            value = (p.value(count) + p.gains(count)).min(axis=1) - p.penalty(keep) - p.penalty_to(keep)
            value[p.inst.costs > p.limit - p.inst.costs[keep].sum()] = -math.inf
            value[keep] = -math.inf
            j = int(np.argmax(value)) if len(value) else -1
            if j >= 0 and value[j] > best_value:
                best_value, best_move = float(value[j]), [*keep, j]
        if best_move is None:
            return sel, "local_optimum"
        sel, current = best_move, best_value


def greedy_robust(inst: CoverageInstance, cfg: SolverConfig) -> SolveResult:
    """Heuristic max–min: nhiều khởi đầu tham lam rồi tìm kiếm địa phương.

    Không có bảo đảm xấp xỉ (min của các hàm dưới môđun nói chung không dưới
    môđun); chất lượng được chứng nhận hậu nghiệm bằng cận trên trong kết quả.
    """
    _require_greedy(cfg)
    t0 = time.perf_counter()
    p = _Problem(inst, cfg)
    traces = [_greedy(p, "ratio"), _greedy(p, "gain")]
    for s in p.act:
        single = SolverConfig(cfg.budget, cfg.max_stations, "nominal", s, cfg.overlap_penalty, cfg.double_bonus)
        traces.append(_greedy(_Problem(inst, single), "ratio"))
    starts = sorted((t[-1] for t in traces), key=lambda s: -evaluate(inst, s, cfg).objective)
    deadline = t0 + cfg.time_limit_s
    done = [_local_search(p, s, deadline) for s in starts[:2]]
    best, stop = max(done, key=lambda r: evaluate(inst, r[0], cfg).objective)
    prefixes = [s for t in traces for s in t]
    return _result(p, best, p.global_bound(prefixes), t0, "greedy-robust+local-search", stop)
