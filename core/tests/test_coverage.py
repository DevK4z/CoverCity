"""Ca tính tay và đối chứng vét cạn (N2) cho coverage.py."""
import math

import numpy as np
import pytest

from covercity_core import CoverageInstance, SolverConfig, ValidationError
from covercity_core.coverage import (branch_and_bound, enumerate_all, evaluate, greedy_budget,
                                     greedy_cardinality, greedy_robust)

from .helpers import random_instance

HEURISTICS = [greedy_cardinality, greedy_budget, greedy_robust]


@pytest.fixture
def small():
    #  ô:  0   1   2   3   4
    #  w: 10   5   1   4   2   (s0) ; 0 0 10 10 0 (s1)
    return CoverageInstance.build([[0, 1], [1, 2], [2, 3], [4]], [[10, 5, 1, 4, 2], [0, 0, 10, 10, 0]],
                                  [3, 1, 2, 1])


def test_evaluate_by_hand(small):
    ev = evaluate(small, [0, 1, 2], SolverConfig(6, double_bonus=0.5, overlap_penalty=3))
    assert ev.covered.tolist() == [20, 20]
    assert ev.double.tolist() == [6, 10]
    assert ev.overlap == pytest.approx(2 / 3)
    assert ev.cost == 6 and ev.feasible
    assert ev.objective == pytest.approx(20 + 3 - 2)
    rob = evaluate(small, [0, 3], SolverConfig(6, mode="robust"))
    assert rob.objective == 0 and rob.covered.tolist() == [17, 0]
    second = evaluate(small, [2], SolverConfig(6, nominal_scenario=1))
    assert second.objective == 20


def test_evaluate_feasibility(small):
    assert not evaluate(small, [0, 1, 2], SolverConfig(5.99)).feasible
    assert not evaluate(small, [0, 1], SolverConfig(9, max_stations=1)).feasible
    assert evaluate(small, [0], SolverConfig(9, max_stations=1)).feasible
    # phủ kép ô 1 ở s0: 5/22
    assert evaluate(small, [0, 1], SolverConfig(9, min_double_fraction=5 / 22)).feasible
    assert not evaluate(small, [0, 1], SolverConfig(9, min_double_fraction=0.25)).feasible
    assert evaluate(small, [0, 0], SolverConfig(3)).cost == 3
    for bad in ([4], [-1]):
        with pytest.raises(ValidationError):
            evaluate(small, bad, SolverConfig(9))


def test_exact_by_hand(small):
    for f in (enumerate_all, branch_and_bound):
        r = f(small, SolverConfig(4))
        assert r.status == "optimal" and r.selected_stations == (0, 3) and r.objective == 17
        assert r.lb == r.ub == 17 and r.gap == 0 and r.total_cost == 4
        assert r.guarantee == "optimal" and r.stop_reason == "exhausted" and r.runtime_ms > 0
        assert f(small, SolverConfig(4, mode="robust")).objective == 12  # {1,2,3}: s0 = 5+1+4+2, s1 = 20
        assert f(small, SolverConfig(0)).selected_stations == ()
        assert f(small, SolverConfig(0, min_double_fraction=0.5)).status == "infeasible"


CONFIGS = [
    dict(), dict(mode="robust"), dict(max_stations=2), dict(double_bonus=0.5), dict(overlap_penalty=15.0),
    dict(mode="robust", double_bonus=1.0, overlap_penalty=8.0, max_stations=3), dict(nominal_scenario=2),
    dict(min_double_fraction=0.15), dict(mode="robust", min_double_fraction=0.1),
]


@pytest.mark.parametrize("extra", CONFIGS)
@pytest.mark.parametrize("seed", range(8))
def test_branch_and_bound_matches_enumeration(seed, extra):
    inst = random_instance(np.random.default_rng(seed), nj=9)
    cfg = SolverConfig(17.0, **extra)
    a, b = enumerate_all(inst, cfg), branch_and_bound(inst, cfg)
    assert a.status == b.status
    if a.objective is not None:
        assert b.objective == pytest.approx(a.objective)
        assert evaluate(inst, b.selected_stations, cfg).feasible


@pytest.mark.parametrize("extra", CONFIGS[:7])
@pytest.mark.parametrize("solver", HEURISTICS)
def test_heuristics_are_feasible_and_bracket_optimum(solver, extra):
    for seed in range(12):
        inst = random_instance(np.random.default_rng(100 + seed), nj=9)
        cfg = SolverConfig(15.0, **extra)
        opt = enumerate_all(inst, cfg).objective
        r = solver(inst, cfg)
        ev = evaluate(inst, r.selected_stations, cfg)
        assert ev.feasible and r.objective == r.lb == pytest.approx(ev.objective)
        assert r.lb <= opt + 1e-7 and opt <= r.ub + 1e-7
        assert r.gap == pytest.approx((r.ub - r.lb) / max(1e-9, abs(r.lb)))


def test_greedy_picks_by_hand(small):
    r = greedy_cardinality(small, SolverConfig(100, max_stations=2))
    assert r.selected_stations == (0, 2) and r.objective == 20
    assert r.guarantee == "1-1/e" and r.solver_info == "greedy-cardinality"
    assert r.ub == 21 and r.status == "feasible"  # hai lợi ích lớn nhất từ tập rỗng: 15 + 6


def test_ratio_greedy_needs_best_single():
    """Tham lam tỷ số thuần chọn trạm rẻ rồi hết tiền; phần tử đơn cứu nghiệm."""
    inst = CoverageInstance.build([[0], [1]], [[2, 100]], [1, 100])
    r = greedy_budget(inst, SolverConfig(100))
    assert r.selected_stations == (1,) and r.objective == 100
    assert r.guarantee == "1-1/sqrt(e)"


def test_seed_enumeration_beats_plain_ratio():
    better = 0
    for seed in range(60):
        inst = random_instance(np.random.default_rng(seed), nj=9)
        cfg = SolverConfig(18)
        plain, enum = greedy_budget(inst, cfg), greedy_budget(inst, cfg, seed_size=3)
        opt = enumerate_all(inst, cfg).objective
        assert plain.objective <= enum.objective + 1e-9 <= opt + 2e-9
        assert enum.objective >= (1 - 1 / math.e) * opt - 1e-9
        assert enum.guarantee == "1-1/e" and enum.stop_reason == "exhausted"
        better += enum.objective > plain.objective + 1e-9
    assert better > 0


def test_guarantee_only_reported_in_scope(small):
    b = SolverConfig(5)
    assert greedy_cardinality(small, b).guarantee is None  # chi phí khác nhau, ngân sách chặt
    assert greedy_cardinality(small, SolverConfig(7)).guarantee == "1-1/e"  # ngân sách thừa
    assert greedy_cardinality(small, SolverConfig(100, mode="robust")).guarantee is None
    assert greedy_cardinality(small, SolverConfig(100, overlap_penalty=1)).guarantee is None
    assert greedy_budget(small, SolverConfig(5, max_stations=2)).guarantee is None
    assert greedy_budget(small, SolverConfig(5, mode="robust")).guarantee is None
    assert greedy_robust(small, b).guarantee is None
    uniform = CoverageInstance.build([[0], [1], [2]], [[1, 2, 3]], [2, 2, 2])
    r = greedy_cardinality(uniform, SolverConfig(4))
    assert r.guarantee == "1-1/e" and r.selected_stations == (1, 2)


def test_zero_slots_and_empty():
    inst = random_instance(np.random.default_rng(0))
    empty = CoverageInstance.build([], [[1.0, 2.0]], [])
    for f in [*HEURISTICS, enumerate_all, branch_and_bound]:
        assert f(inst, SolverConfig(50, max_stations=0)).selected_stations == ()
        r = f(empty, SolverConfig(5))
        assert r.selected_stations == () and r.objective == 0


def test_local_search_improves_on_greedy_trap():
    """Trạm 0 tốt nhất khi đứng một mình, nhưng cặp (1, 2) mới tối ưu."""
    inst = CoverageInstance.build([[0, 1, 2, 3], [0, 1, 4], [2, 3, 5]], [[3, 3, 3, 3, 5, 5]], [1, 1, 1])
    cfg = SolverConfig(2)
    assert greedy_cardinality(inst, cfg).objective == 17
    r = greedy_robust(inst, cfg)
    assert r.selected_stations == (1, 2) and r.objective == 22 and r.stop_reason == "local_optimum"


def test_robust_beats_nominal_in_worst_case(small):
    cfg = SolverConfig(4, mode="robust")
    r = greedy_robust(small, cfg)
    assert r.objective == enumerate_all(small, cfg).objective == 12


def test_time_limit():
    inst = random_instance(np.random.default_rng(5), nj=60, ni=300, p=0.08)
    cfg = SolverConfig(60, mode="robust", time_limit_s=1e-6)
    r = branch_and_bound(inst, cfg)
    assert r.stop_reason == "time_limit" and r.status == "feasible" and r.lb < r.ub
    assert greedy_robust(inst, cfg).stop_reason == "time_limit"
    r = branch_and_bound(inst, SolverConfig(60, min_double_fraction=0.9, time_limit_s=1e-6))
    assert r.status == "unknown" and r.lb is None and r.ub is not None


def test_unsupported_requests():
    inst = random_instance(np.random.default_rng(0), nj=21)
    with pytest.raises(ValidationError):
        enumerate_all(inst, SolverConfig(5))
    enumerate_all(random_instance(np.random.default_rng(0), nj=3), SolverConfig(5))
    for f in HEURISTICS:
        with pytest.raises(ValidationError):
            f(inst, SolverConfig(5, min_double_fraction=0.1))
    with pytest.raises(ValidationError):
        greedy_budget(inst, SolverConfig(5), seed_size=2)
    with pytest.raises(ValidationError):
        greedy_budget(random_instance(np.random.default_rng(0), nj=41), SolverConfig(5), seed_size=3)
