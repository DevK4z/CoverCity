"""Bất biến M2 bằng Hypothesis."""
import math

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from covercity_core import CoverageInstance, SolverConfig
from covercity_core.coverage import (branch_and_bound, enumerate_all, evaluate, greedy_budget,
                                     greedy_cardinality, greedy_robust)
from covercity_core.milp import solve_milp

SLOW = settings(max_examples=60, deadline=None)


@st.composite
def instances(draw, max_j=7, uniform=False):
    ni, nj, ns = draw(st.integers(1, 10)), draw(st.integers(1, max_j)), draw(st.integers(1, 3))
    covers = draw(st.lists(st.sets(st.integers(0, ni - 1)), min_size=nj, max_size=nj))
    w = draw(st.lists(st.lists(st.integers(0, 50), min_size=ni, max_size=ni), min_size=ns, max_size=ns))
    costs = [1] * nj if uniform else draw(st.lists(st.integers(1, 9), min_size=nj, max_size=nj))
    return CoverageInstance.build([sorted(c) for c in covers], w, costs)


@given(instances(), st.data(), st.floats(0, 1), st.floats(0, 40))
def test_monotone_and_submodular(inst, data, beta, lam):
    n = inst.n_stations
    b = data.draw(st.sets(st.integers(0, n - 1)))
    a = data.draw(st.sets(st.sampled_from(sorted(b)))) if b else set()
    x = data.draw(st.integers(0, n - 1))

    def f(s, **kw):
        return evaluate(inst, s, SolverConfig(1e6, double_bonus=beta, **kw)).objective

    assert f(set()) == 0
    assert f(a) <= f(b) + 1e-7
    if x not in b:
        assert f(a | {x}) - f(a) >= f(b | {x}) - f(b) - 1e-7
        # phạt chồng lấn giữ tính dưới môđun (nhưng làm mất tính đơn điệu)
        p = {"overlap_penalty": lam}
        assert f(a | {x}, **p) - f(a, **p) >= f(b | {x}, **p) - f(b, **p) - 1e-6


@SLOW
@given(instances(uniform=True), st.integers(1, 7))
def test_cardinality_guarantee(inst, k):
    cfg = SolverConfig(1e6, max_stations=k)
    r = greedy_cardinality(inst, cfg)
    assert r.guarantee == "1-1/e"
    k = min(k, inst.n_stations)
    assert r.objective >= (1 - (1 - 1 / k) ** k) * enumerate_all(inst, cfg).objective - 1e-7


@SLOW
@given(instances(), st.integers(1, 30))
def test_budget_guarantee(inst, budget):
    cfg = SolverConfig(budget)
    opt = enumerate_all(inst, cfg).objective
    r = greedy_budget(inst, cfg)
    assert r.guarantee == "1-1/sqrt(e)"
    assert r.objective >= (1 - math.exp(-0.5)) * opt - 1e-7
    assert greedy_budget(inst, cfg, 3).objective >= (1 - 1 / math.e) * opt - 1e-7


CONFIG = st.builds(SolverConfig, budget=st.integers(0, 25), max_stations=st.none() | st.integers(0, 5),
                   mode=st.sampled_from(["nominal", "robust"]),
                   overlap_penalty=st.sampled_from([0.0, 1.0, 12.5]),
                   double_bonus=st.sampled_from([0.0, 0.4, 1.0]))


@SLOW
@given(instances(), CONFIG)
def test_every_solver_brackets_the_optimum(inst, cfg):
    opt = enumerate_all(inst, cfg).objective
    tol = 1e-5 * max(1, abs(opt))
    for solver in (greedy_robust, greedy_budget, greedy_cardinality, branch_and_bound, solve_milp):
        r = solver(inst, cfg)
        assert evaluate(inst, r.selected_stations, cfg).feasible
        assert r.lb - tol <= opt <= r.ub + tol
        if r.status == "optimal":
            assert abs(r.objective - opt) <= tol


@given(st.integers(0, 1), st.integers(0, 1), st.floats(-2, 2))
def test_fortet(x, y, t):
    feasible = t >= x + y - 1 and t <= x and t <= y and t >= 0
    assert feasible == (t == x * y)


@given(st.lists(st.integers(0, 1), max_size=8), st.floats(-1, 2))
def test_union_linearization(xs, z):
    feasible = z <= sum(xs) and all(z >= x for x in xs) and 0 <= z <= 1
    assert feasible == (z == (1 if any(xs) else 0))


def test_max_min_is_not_submodular():
    """Phản ví dụ T1(c): min của hai hàm bao phủ không dưới môđun."""
    inst = CoverageInstance.build([[0], [1]], [[1, 0], [0, 1]], [1, 1])

    def f(s):
        return evaluate(inst, s, SolverConfig(9, mode="robust")).objective

    assert f({0}) - f(set()) == 0 < f({0, 1}) - f({1}) == 1
    # và tham lam theo tỷ số thuần có thể tệ tùy ý khi ngân sách không đồng đều
    bad = CoverageInstance.build([[0], [1]], [[2, 1000]], [1, 1000])
    assert evaluate(bad, [0], SolverConfig(1000)).objective == 2
    assert np.isclose(enumerate_all(bad, SolverConfig(1000)).objective, 1000)
