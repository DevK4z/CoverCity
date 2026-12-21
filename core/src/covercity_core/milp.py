"""Mô hình MILP đầy đủ (M1, T3), giải bằng HiGHS qua ``scipy.optimize.milp``.

Biến: x_j ∈ {0,1}; z1_i, z2_i ∈ [0,1]; t_jk ∈ [0,1]; η tự do.

* Các ô có cùng tập trạm phủ được gộp lại, cộng trọng số: phép rút gọn chính xác.
* z được khai báo liên tục khi tính nguyên là hệ quả của x nguyên (docs, T3); với
  ràng buộc phủ kép tối thiểu thì hệ quả đó sai nên z phải khai báo nguyên.
* ``strict_links``: thêm z_i >= x_j, t <= x_j, t <= x_k. Chúng không đổi giá trị tối
  ưu (docs, T3) nhưng định nghĩa z, t chính xác tại mọi nghiệm khả thi.
"""
from __future__ import annotations

import math
import time

import numpy as np
import scipy
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix

from .coverage import evaluate
from .models import CoverageInstance, FloatArray, SolveResult, SolverConfig, relative_gap
from .routing import jaccard_matrix


class _Rows:
    """Gom các hàng ràng buộc thưa."""

    def __init__(self) -> None:
        self.r: list[int] = []
        self.c: list[int] = []
        self.v: list[float] = []
        self.lo: list[float] = []
        self.hi: list[float] = []

    def add(self, terms: list[tuple[int, float]], lo: float, hi: float) -> None:
        k = len(self.lo)
        for col, val in terms:
            self.r.append(k)
            self.c.append(col)
            self.v.append(val)
        self.lo.append(lo)
        self.hi.append(hi)


def group_cells(inst: CoverageInstance) -> tuple[list[tuple[int, ...]], FloatArray]:
    """Gộp ô theo tập trạm phủ; bỏ ô không trạm nào phủ được."""
    members: list[list[int]] = [[] for _ in range(inst.n_cells)]
    for j, p in enumerate(inst.covers):
        for i in p.tolist():
            members[i].append(j)
    index: dict[tuple[int, ...], int] = {}
    where = np.full(inst.n_cells, -1, dtype=np.int64)
    for i, m in enumerate(members):
        if m:
            where[i] = index.setdefault(tuple(m), len(index))
    w = np.zeros((len(inst.scenarios), len(index)), dtype=np.float64)
    used = where >= 0
    for s in range(len(inst.scenarios)):
        w[s] = np.bincount(where[used].astype(np.intp), inst.weights[s, used], minlength=len(index))
    return list(index), w


def solve_milp(inst: CoverageInstance, cfg: SolverConfig, strict_links: bool = True) -> SolveResult:
    t0 = time.perf_counter()
    act = list(cfg.active_scenarios(len(inst.scenarios)))
    groups, w = group_cells(inst)
    nj, ng = inst.n_stations, len(groups)
    double = cfg.double_bonus > 0 or cfg.min_double_fraction > 0
    pairs: list[tuple[int, int, float]] = []
    if cfg.overlap_penalty > 0 and nj:
        o = jaccard_matrix(inst.covers, inst.n_cells)
        a, b = np.nonzero(np.triu(o, 1))
        pairs = list(zip(a.tolist(), b.tolist(), o[a, b].tolist()))
    z1 = nj
    z2 = z1 + ng
    t = z2 + (ng if double else 0)
    eta = t + len(pairs)
    n = eta + 1
    # Chia tỷ lệ theo tổng nhu cầu để HiGHS làm việc với hệ số cỡ 1.
    scale = max(1.0, float(inst.weights[act].sum(axis=1).max()))

    rows = _Rows()
    for s in act:
        terms = [(eta, 1.0)] + [(z1 + g, -w[s, g] / scale) for g in range(ng) if w[s, g] > 0]
        if cfg.double_bonus > 0:
            terms += [(z2 + g, -cfg.double_bonus * w[s, g] / scale) for g in range(ng) if w[s, g] > 0]
        terms += [(t + k, cfg.overlap_penalty * ojk / scale) for k, (_, _, ojk) in enumerate(pairs)]
        rows.add(terms, -math.inf, 0.0)
        if cfg.min_double_fraction > 0:
            need = cfg.min_double_fraction * float(inst.weights[s].sum()) / scale
            rows.add([(z2 + g, w[s, g] / scale) for g in range(ng)], need, math.inf)
    for g, m in enumerate(groups):
        zs = [(z1 + g, 1.0)] + ([(z2 + g, 1.0)] if double else [])
        rows.add(zs + [(j, -1.0) for j in m], -math.inf, 0.0)
        if double:
            rows.add([(z2 + g, 1.0), (z1 + g, -1.0)], -math.inf, 0.0)
        if strict_links:
            for j in m:
                rows.add([(z1 + g, 1.0), (j, -1.0)], 0.0, math.inf)
    for k, (a_, b_, _) in enumerate(pairs):
        rows.add([(t + k, 1.0), (a_, -1.0), (b_, -1.0)], -1.0, math.inf)
        if strict_links:
            rows.add([(t + k, 1.0), (a_, -1.0)], -math.inf, 0.0)
            rows.add([(t + k, 1.0), (b_, -1.0)], -math.inf, 0.0)
    rows.add([(j, float(inst.costs[j])) for j in range(nj)], -math.inf, cfg.budget)
    if cfg.max_stations is not None:
        rows.add([(j, 1.0) for j in range(nj)], -math.inf, float(cfg.max_stations))

    lower, upper = np.zeros(n), np.ones(n)
    lower[eta], upper[eta] = -math.inf, math.inf
    integrality = np.zeros(n)
    integrality[:nj] = 1
    if cfg.min_double_fraction > 0:
        integrality[z1:t] = 1
    objective = np.zeros(n)
    objective[eta] = -1.0
    matrix = csr_matrix((rows.v, (rows.r, rows.c)), shape=(len(rows.lo), n))
    res = milp(objective, integrality=integrality, bounds=Bounds(lower, upper),
               constraints=LinearConstraint(matrix, rows.lo, rows.hi),
               options={"time_limit": cfg.time_limit_s, "mip_rel_gap": cfg.mip_gap})
    info = f"HiGHS (scipy {scipy.__version__}); {n} biến, {len(rows.lo)} ràng buộc, {ng} nhóm ô"
    stop = {0: "optimal", 1: "time_limit", 2: "infeasible", 3: "unbounded"}.get(res.status, "solver_error")
    dual = getattr(res, "mip_dual_bound", None)
    ub = None if dual is None or not math.isfinite(dual) else -float(dual) * scale
    elapsed = (time.perf_counter() - t0) * 1e3
    if res.x is None:
        status = "infeasible" if res.status == 2 else "unknown"
        return SolveResult(status, (), None, None, None if status == "infeasible" else ub, None, elapsed,
                           info, stop)
    chosen = tuple(int(j) for j in np.nonzero(res.x[:nj] > 0.5)[0])
    ev = evaluate(inst, chosen, cfg)  # LB là giá trị tính lại, không lấy từ bộ giải
    lb = ev.objective
    ub = lb if ub is None else max(ub, lb)
    gap = relative_gap(lb, ub)
    if not ev.feasible:
        return SolveResult("unknown", chosen, None, None, ub, None, elapsed, info, "certificate_failed", ev.cost)
    # "Tối ưu" nghĩa là tối ưu trong sai số mip_gap đã khai báo (kèm sai số số học của bộ giải).
    status = "optimal" if res.status == 0 and gap <= max(cfg.mip_gap, 1e-6) * 1.01 else "feasible"
    return SolveResult(status, chosen, lb, lb, ub, gap, elapsed, info, stop, ev.cost,
                       "optimal" if status == "optimal" else None)
