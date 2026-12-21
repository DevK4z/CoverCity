import numpy as np
import pytest

from covercity_core import CoverageInstance, SolverConfig
from covercity_core.coverage import enumerate_all, evaluate
from covercity_core.milp import group_cells, solve_milp

from .helpers import random_instance

CONFIGS = [
    dict(), dict(mode="robust"), dict(max_stations=3), dict(double_bonus=0.6), dict(double_bonus=1.0, mode="robust"),
    dict(overlap_penalty=20.0), dict(overlap_penalty=10.0, mode="robust", double_bonus=0.3),
    dict(min_double_fraction=0.2), dict(min_double_fraction=0.15, mode="robust", double_bonus=0.5),
]


@pytest.mark.parametrize("extra", CONFIGS)
@pytest.mark.parametrize("strict", [True, False])
def test_matches_enumeration(extra, strict):
    for seed in range(6):
        inst = random_instance(np.random.default_rng(seed), nj=9 + seed % 3)
        cfg = SolverConfig(18, **extra)
        ref, r = enumerate_all(inst, cfg), solve_milp(inst, cfg, strict)
        assert r.status == ref.status
        if ref.objective is not None:
            assert r.objective == pytest.approx(ref.objective, rel=1e-6)
            assert r.gap <= 1.01e-6 and r.lb <= r.ub


def test_largest_enumerable_size():
    inst = random_instance(np.random.default_rng(42), nj=16, ni=40)
    cfg = SolverConfig(20, mode="robust")
    assert solve_milp(inst, cfg).objective == pytest.approx(enumerate_all(inst, cfg).objective)


def test_group_cells_preserves_weight():
    inst = random_instance(np.random.default_rng(1), nj=4, ni=60)
    groups, w = group_cells(inst)
    assert len(set(groups)) == len(groups) < 60
    union = np.unique(np.concatenate(inst.covers))
    assert w.sum(axis=1) == pytest.approx(inst.weights[:, union].sum(axis=1))


def test_infeasible_and_empty():
    inst = random_instance(np.random.default_rng(0))
    r = solve_milp(inst, SolverConfig(0, min_double_fraction=0.5))
    assert r.status == r.stop_reason == "infeasible" and r.lb is None and r.ub is None
    nothing = CoverageInstance.build([[]], [[1.0]], [1])
    assert solve_milp(nothing, SolverConfig(5)).objective == 0


def test_time_limit_reports_valid_bracket():
    inst = random_instance(np.random.default_rng(3), nj=90, ni=900, p=0.05)
    cfg = SolverConfig(70, mode="robust", time_limit_s=0.4)
    r = solve_milp(inst, cfg)
    assert r.stop_reason == "time_limit" and r.status in ("feasible", "unknown")
    if r.lb is not None:
        assert evaluate(inst, r.selected_stations, cfg).feasible and r.lb <= r.ub
