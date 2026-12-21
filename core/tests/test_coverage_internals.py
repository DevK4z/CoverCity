"""So các hàm nội bộ với bản cài ngây thơ viết thẳng từ định nghĩa.

Được bổ sung sau mutation testing: các test hộp đen không phân biệt được tham lam đúng
với nhiều biến thể sai, vì nghiệm heuristic nào cũng "khả thi và không vượt tối ưu".
"""
import itertools
import math
import time

import numpy as np
import pytest
from scipy.optimize import linprog

from covercity_core import CoverageInstance, SolverConfig, ValidationError
from covercity_core.coverage import (_greedy, _local_search, _Problem, branch_and_bound, cost_tolerance,
                                     enumerate_all, evaluate, greedy_budget, greedy_cardinality, greedy_robust)

from .helpers import random_instance

CONFIGS = [
    dict(), dict(mode="robust"), dict(max_stations=2), dict(double_bonus=0.5), dict(overlap_penalty=0.7),
    dict(overlap_penalty=25.0), dict(mode="robust", double_bonus=0.7, overlap_penalty=20.0, max_stations=4),
]


def naive_value(inst, sel, cfg, s):
    """Bao phủ có trọng số ở kịch bản s, không phạt; ``sel`` có thể lặp."""
    out = 0.0
    for i in range(inst.n_cells):
        m = sum(i in inst.covers[j] for j in sel)
        out += inst.weights[s, i] * ((m >= 1) + cfg.double_bonus * (m >= 2))
    return out


def naive_penalty(inst, sel, cfg):
    total = 0.0
    for a, b in itertools.combinations(sel, 2):
        pa, pb = set(inst.covers[a].tolist()), set(inst.covers[b].tolist())
        total += len(pa & pb) / len(pa | pb) if pa | pb else 0.0
    return cfg.overlap_penalty * total


def naive_greedy(inst, cfg, rule, start=()):
    act = cfg.active_scenarios(len(inst.scenarios))
    sel, trace = list(start), [list(start)]
    kmax = inst.n_stations if cfg.max_stations is None else cfg.max_stations
    while len(sel) < kmax:
        base = [naive_value(inst, sel, cfg, s) for s in act]
        best = None
        for j in range(inst.n_stations):
            if j in sel or sum(inst.costs[k] for k in [*sel, j]) > cfg.budget:
                continue
            after = [naive_value(inst, [*sel, j], cfg, s) for s in act]
            extra = naive_penalty(inst, [*sel, j], cfg) - naive_penalty(inst, sel, cfg)
            delta = min(after) - min(base) - extra
            mean = sum(a - b for a, b in zip(after, base)) / len(act) - extra
            if delta > 1e-9 or (delta > -1e-9 and mean > 1e-9):
                c = inst.costs[j] if rule == "ratio" else 1.0
                key = (round(delta / c, 9), round(mean / c, 7), -j)
                if best is None or key > best:
                    best = key
        if best is None:
            break
        sel.append(-best[2])
        trace.append(list(sel))
    return trace


@pytest.mark.parametrize("extra", CONFIGS)
def test_problem_quantities_match_definition(extra):
    for seed in range(6):
        rng = np.random.default_rng(seed)
        inst = random_instance(rng, nj=6, ni=15)
        cfg = SolverConfig(20, **extra)
        p = _Problem(inst, cfg)
        act = cfg.active_scenarios(3)
        sel = rng.permutation(6)[:3].tolist()
        count = p.count(sel)
        assert count.tolist() == [sum(i in inst.covers[j] for j in sel) for i in range(15)]
        base = [naive_value(inst, sel, cfg, s) for s in act]
        assert p.value(count) == pytest.approx(base)
        assert p.penalty(sel) == pytest.approx(naive_penalty(inst, sel, cfg))
        gains, extra_pen = p.gains(count), p.penalty_to(sel)
        for j in set(range(6)) - set(sel):
            assert gains[j] == pytest.approx([naive_value(inst, [*sel, j], cfg, s) - b for s, b in zip(act, base)])
            assert extra_pen[j] == pytest.approx(naive_penalty(inst, [*sel, j], cfg) - naive_penalty(inst, sel, cfg))


@pytest.mark.parametrize("extra", CONFIGS)
def test_bound_equals_linear_programs(extra):
    """bound = min_s [f_s(S) + min(LP ba lô, tổng slots lợi ích lớn nhất)] - phạt(S)."""
    for seed in range(8):
        inst = random_instance(np.random.default_rng(seed), nj=8)
        cfg = SolverConfig(40, **extra)
        p = _Problem(inst, cfg)
        sel, pool = [0, 1], np.arange(2, 8)
        for budget, slots in [(0.5, 3), (float(inst.costs[2]), 6), (11.0, 6), (17.5, 2), (500.0, 6)]:
            values = []
            for s in cfg.active_scenarios(3):
                b = naive_value(inst, sel, cfg, s)
                g = [naive_value(inst, [*sel, j], cfg, s) - b if inst.costs[j] <= budget else 0.0 for j in pool]
                lp = linprog(-np.array(g), A_ub=[inst.costs[pool]], b_ub=[budget], bounds=(0, 1))
                values.append(b + min(-lp.fun, sum(sorted(g, reverse=True)[:slots])))
            expected = min(values) - naive_penalty(inst, sel, cfg)
            assert p.bound(sel, pool, budget, slots) == pytest.approx(expected, abs=1e-6)
            everyone = np.arange(8)
        kmax = 8 if cfg.max_stations is None else cfg.max_stations
        assert p.global_bound([[], sel]) == pytest.approx(min(
            p.bound([], everyone, 40, kmax), p.bound(sel, everyone, 40, kmax) + p.penalty(sel)))


@pytest.mark.parametrize("extra", CONFIGS)
@pytest.mark.parametrize("rule", ["ratio", "gain"])
def test_greedy_trace_matches_naive(rule, extra):
    for seed in range(12):
        inst = random_instance(np.random.default_rng(seed), nj=9)
        for budget in (12, 30, 1000):
            cfg = SolverConfig(budget, **extra)
            assert _greedy(_Problem(inst, cfg), rule) == naive_greedy(inst, cfg, rule)
            if inst.costs[[3, 5]].sum() <= budget:
                assert _greedy(_Problem(inst, cfg), rule, (3, 5)) == naive_greedy(inst, cfg, rule, (3, 5))


def test_greedy_never_repeats_a_station():
    inst = CoverageInstance.build([[0, 1], [2]], [[9, 9, 1]], [1, 1])
    assert _greedy(_Problem(inst, SolverConfig(9, double_bonus=1.0)), "gain")[-1] == [0, 1]


def test_max_min_plateau_uses_mean():
    """Mỗi trạm chỉ giúp một kịch bản: min chưa tăng ở bước đầu nhưng vẫn phải đi tiếp."""
    inst = CoverageInstance.build([[0], [1], [2]], [[5, 0, 0], [0, 7, 1]], [1, 1, 1])
    cfg = SolverConfig(2, mode="robust")
    assert _greedy(_Problem(inst, cfg), "gain") == [[], [1], [1, 0]]


@pytest.mark.parametrize("extra", CONFIGS)
def test_budget_greedy_pool(extra):
    """Nghiệm phải bằng giá trị tốt nhất của đúng họ ứng viên mà thuật toán quy định."""
    for seed in range(8):
        inst = random_instance(np.random.default_rng(seed), nj=7)
        cfg = SolverConfig(14, **extra)
        kmax = cfg.max_stations or 7

        def ok(s):
            return len(s) <= kmax and inst.costs[list(s)].sum() <= 14

        pool = [naive_greedy(inst, cfg, "ratio")[-1]] + [[j] for j in range(7) if ok([j])]
        value = max(evaluate(inst, s, cfg).objective for s in pool)
        assert greedy_budget(inst, cfg).objective == pytest.approx(value)
        pool += [list(s) for s in itertools.combinations(range(7), 2) if ok(s)]
        pool += [naive_greedy(inst, cfg, "ratio", s)[-1] for s in itertools.combinations(range(7), 3) if ok(s)]
        value = max(evaluate(inst, s, cfg).objective for s in pool)
        assert greedy_budget(inst, cfg, 3).objective == pytest.approx(value)


@pytest.mark.parametrize("extra", CONFIGS)
def test_robust_heuristic_is_local_optimum(extra):
    """Không phép thêm/đổi một trạm nào cải thiện nghiệm; và không kém mọi khởi đầu tham lam."""
    for seed in range(15):
        inst = random_instance(np.random.default_rng(seed), nj=10)
        cfg = SolverConfig(16, **extra)
        r = greedy_robust(inst, cfg)
        assert r.stop_reason == "local_optimum"
        for out in [None, *r.selected_stations]:
            keep = [k for k in r.selected_stations if k != out]
            for j in set(range(10)) - set(keep):
                ev = evaluate(inst, [*keep, j], cfg)
                assert not ev.feasible or ev.objective <= r.objective + 1e-4
        for rule in ("ratio", "gain"):
            assert r.objective >= evaluate(inst, naive_greedy(inst, cfg, rule)[-1], cfg).objective - 1e-7


def test_local_search_moves():
    inst = CoverageInstance.build([[0], [1], [2]], [[9, 1, 2]], [1, 1, 1])
    far = time.perf_counter() + 60
    p = _Problem(inst, SolverConfig(2))
    assert sorted(_local_search(p, [1], far)[0]) == [0, 2]  # thêm 0 rồi đổi 1 lấy 2; đúng bằng ngân sách
    full = _Problem(inst, SolverConfig(9, max_stations=1))
    assert _local_search(full, [1], far) == ([0], "local_optimum")  # chỉ được đổi, không được thêm


def test_cost_tolerance():
    assert cost_tolerance(0) == cost_tolerance(1) == 1e-9
    assert cost_tolerance(1000) == pytest.approx(1e-6)


# ------------------------------------------------------------------ nhãn kết quả (M4)


@pytest.fixture
def inst():
    return random_instance(np.random.default_rng(11), nj=8)


def test_result_labels(inst):
    cfg = SolverConfig(15)
    cases = [(enumerate_all, "enumeration", "exhausted"), (greedy_cardinality, "greedy-cardinality", "no_candidate"),
             (greedy_budget, "greedy-budget(seed=0)", "no_candidate"),
             (greedy_robust, "greedy-robust+local-search", "local_optimum")]
    for f, info, stop in cases:
        t = time.perf_counter()
        r = f(inst, cfg)
        wall = (time.perf_counter() - t) * 1e3
        assert (r.solver_info, r.stop_reason) == (info, stop)
        assert 0.02 * wall < r.runtime_ms <= wall
    r = greedy_budget(inst, cfg, 3)
    assert r.solver_info == "greedy-budget(seed=3)" and r.status in ("optimal", "feasible")
    r = enumerate_all(inst, SolverConfig(0, min_double_fraction=0.9))
    assert r.selected_stations == () and r.solver_info == "enumeration" and r.stop_reason == "exhausted"
    assert (r.objective, r.lb, r.ub, r.gap) == (None,) * 4 and 0 < r.runtime_ms < 1000


def test_heuristic_reports_optimal_only_when_bound_closes():
    one = CoverageInstance.build([[0, 1]], [[3, 4]], [1])
    r = greedy_cardinality(one, SolverConfig(5))
    assert r.status == "optimal" and r.lb == r.ub == 7 and r.gap == 0


def test_branch_and_bound_prunes_and_reports_nodes():
    def nodes(r):
        return int(r.solver_info.split(", ")[1].split()[0])

    counts = []
    for seed in range(6):
        inst = random_instance(np.random.default_rng(seed), nj=14, ni=60)
        r = branch_and_bound(inst, SolverConfig(25))
        assert r.solver_info.startswith("branch-and-bound, ") and r.solver_info.endswith(" nút")
        counts.append(nodes(r))
    assert all(1 <= n for n in counts)
    # cây đầy đủ có tới 2^15 - 1 nút; cận và thứ tự tốt phải giảm hàng chục lần
    assert sum(counts) / len(counts) < 1000
    r = branch_and_bound(inst, SolverConfig(0, min_double_fraction=0.9))
    assert r.solver_info == "branch-and-bound, 15 nút" and r.stop_reason == "exhausted"


def test_branch_and_bound_timeout_bounds(inst):
    p = _Problem(inst, SolverConfig(15))
    root = p.global_bound([[]])
    r = branch_and_bound(inst, SolverConfig(15, time_limit_s=1e-9))
    assert r.ub == pytest.approx(max(root, r.lb)) and "0 nút" in r.solver_info
    r = branch_and_bound(inst, SolverConfig(15, min_double_fraction=0.9, time_limit_s=1e-9))
    assert (r.status, r.stop_reason) == ("unknown", "time_limit") and r.ub == pytest.approx(root)
    assert r.solver_info == "branch-and-bound, 0 nút"


def test_exact_budget_is_usable():
    """Tổng chi phí đúng bằng ngân sách là khả thi với mọi bộ giải."""
    inst = CoverageInstance.build([[0], [1], [2]], [[4, 5, 6]], [2, 3, 4])
    cfg = SolverConfig(9)
    for f in (enumerate_all, branch_and_bound, greedy_budget, greedy_cardinality, greedy_robust):
        assert f(inst, cfg).selected_stations == (0, 1, 2)
    one = CoverageInstance.build([[0]], [[4]], [2])
    assert greedy_budget(one, SolverConfig(2, max_stations=1)).selected_stations == (0,)


def test_size_limits_are_inclusive():
    enumerate_all(CoverageInstance.build([[0]] * 20, [[1]], [9] * 20), SolverConfig(9))
    r = greedy_budget(CoverageInstance.build([[0]] * 40, [[1]], [9] * 40), SolverConfig(9), 3)
    assert r.objective == 1


def test_guarantee_with_tight_uniform_slack():
    inst = CoverageInstance.build([[0], [1], [2]], [[1, 2, 3]], [1, 2, 3])
    assert greedy_cardinality(inst, SolverConfig(5, max_stations=2)).guarantee == "1-1/e"  # 2 + 3 = 5
    assert greedy_cardinality(inst, SolverConfig(4.9, max_stations=2)).guarantee is None


def test_error_messages(inst):
    big = random_instance(np.random.default_rng(0), nj=41)
    for call, text in [
        (lambda: evaluate(inst, [99], SolverConfig(1)), "Trạm được chọn không tồn tại"),
        (lambda: enumerate_all(big, SolverConfig(1)), "Vét cạn chỉ hỗ trợ tối đa 20 trạm"),
        (lambda: greedy_budget(inst, SolverConfig(1), 1), "seed_size phải là 0 hoặc 3"),
        (lambda: greedy_budget(big, SolverConfig(1), 3), "Duyệt bộ 3 chỉ hỗ trợ tối đa 40 trạm"),
        (lambda: greedy_robust(inst, SolverConfig(1, min_double_fraction=1)),
         "Tham lam không hỗ trợ ràng buộc phủ kép tối thiểu; hãy dùng MILP"),
    ]:
        with pytest.raises(ValidationError) as e:
            call()
        assert str(e.value) == text


def test_reported_values_are_consistent(inst):
    for f in (greedy_robust, greedy_budget, enumerate_all, branch_and_bound):
        r = f(inst, SolverConfig(12, mode="robust", overlap_penalty=3))
        assert r.gap == pytest.approx(max(0, r.ub - r.lb) / abs(r.lb)) and math.isfinite(r.gap)
        assert r.total_cost == inst.costs[list(r.selected_stations)].sum()


def test_evaluate_penalty_for_small_lambda_and_empty_covers():
    inst = CoverageInstance.build([[0, 1], [1, 2], [], []], [[1, 1, 1]], [1] * 4)
    ev = evaluate(inst, [0, 1, 2, 3], SolverConfig(9, overlap_penalty=0.5))
    assert ev.overlap == pytest.approx(1 / 3) and ev.objective == pytest.approx(3 - 1 / 6)
