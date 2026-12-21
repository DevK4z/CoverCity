import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from covercity_core import (CoverageInstance, Dataset, DemandGrid, RoadNetwork, SolverConfig, ValidationError)
from covercity_core.analysis import (METHODS, budget_curve, check_submodularity, compare_nominal_robust,
                                     outage_impact, solve)
from covercity_core.io import load_dataset, load_network, save_dataset
from covercity_core.models import relative_gap
from covercity_core.routing import service_areas

from .helpers import random_dataset, random_instance

DATA = Path(__file__).parents[2] / "data" / "caugiay"


@pytest.mark.parametrize("bad", [
    dict(budget=-1), dict(budget=math.nan), dict(budget=1, max_stations=-1), dict(budget=1, mode="x"),
    dict(budget=1, overlap_penalty=-1), dict(budget=1, double_bonus=1.1), dict(budget=1, min_double_fraction=2),
    dict(budget=1, time_limit_s=0), dict(budget=1, mip_gap=-1)])
def test_config_validation(bad):
    with pytest.raises(ValidationError):
        SolverConfig(**bad)


def test_bad_nominal_scenario():
    with pytest.raises(ValidationError):
        solve(random_instance(np.random.default_rng(0)), SolverConfig(5, nominal_scenario=9))


@pytest.mark.parametrize("covers,w,c", [
    ([[0]], [[-1]], [1]), ([[0]], [[math.nan]], [1]), ([[5]], [[1]], [1]), ([[0]], [[1]], [0]), ([[0]], [[1]], [1, 2])])
def test_instance_validation(covers, w, c):
    with pytest.raises(ValidationError):
        CoverageInstance.build(covers, w, c)


def test_instance_shape_and_duplicates():
    one = np.ones(1)
    with pytest.raises(ValidationError):
        CoverageInstance((np.array([0, 0]),), np.ones((1, 1)), one, ("a",))
    with pytest.raises(ValidationError):
        CoverageInstance((np.array([0]),), np.ones((1, 1)), one, ("a", "b"))


def test_network_validation():
    i, f = np.int64, np.float64
    z = np.zeros(2, f)

    def net(ptr, idx, w, lon=z, lat=z):
        return RoadNetwork(np.array(ptr, i), np.array(idx, i), np.array(w, f), lon, lat)

    net([0, 1, 1], [1], [1])
    for args in [([0, 1], [1], [1]), ([0, 1, 1], [1], [1, 2]), ([0, 2, 1], [1], [1]), ([0, 1, 1], [7], [1]),
                 ([0, 1, 1], [1], [-1]), ([0, 1, 1], [1], [math.inf])]:
        with pytest.raises(ValidationError):
            net(*args)
    with pytest.raises(ValidationError):
        RoadNetwork.from_edges(2, [(0, 2, 1.0)])


def test_dataset_and_grid_validation():
    ds, _ = random_dataset(np.random.default_rng(0))
    c = ds.candidates[0]
    for bad in (replace(c, node=999), replace(c, cost=0.0), replace(c, access_s=-1.0)):
        with pytest.raises(ValidationError):
            Dataset(ds.network, ds.grid, (bad,))
    g = ds.grid
    with pytest.raises(ValidationError):
        DemandGrid(g.lon, g.lat[:-1], g.node, g.access_s, g.population, g.scenarios, g.weights)
    with pytest.raises(ValidationError):
        DemandGrid(g.lon, g.lat, g.node, g.access_s, g.population, ("a",), g.weights)


def test_result_dict_and_gap():
    assert relative_gap(100, 110) == pytest.approx(0.1)
    assert relative_gap(5, 4) == 0 and relative_gap(0, 1) == pytest.approx(1e9)
    d = solve(random_instance(np.random.default_rng(0)), SolverConfig(9)).to_dict()
    m4 = {"status", "selected_stations", "objective", "lb", "ub", "gap", "runtime_ms", "solver_info", "stop_reason"}
    assert m4 <= d.keys()
    json.dumps(d)


# ------------------------------------------------------------------ io


@pytest.fixture
def folder(tmp_path):
    ds, _ = random_dataset(np.random.default_rng(0))
    save_dataset(ds, tmp_path)
    return tmp_path


def test_roundtrip(folder):
    ds, _ = random_dataset(np.random.default_rng(0))
    back = load_dataset(folder)
    assert back.candidates == ds.candidates and back.grid.scenarios == ds.grid.scenarios
    assert back.grid.weights == pytest.approx(ds.grid.weights)
    assert [p.tolist() for p in service_areas(back, 9)] == [p.tolist() for p in service_areas(ds, 9)]


@pytest.mark.parametrize("name,content", [
    ("meta.json", "{hỏng"), ("meta.json", "{}"), ("meta.json", "[]"), ("meta.json", '{"scenarios": {}}'),
    ("cells.csv", "id,lon\n1,2\n"), ("cells.csv", ""), ("network.npz", "không phải npz"),
    ("candidates.csv", "id,name,kind,lon,lat,node,access_s,cost\n"),
    ("candidates.csv", "id,name,kind,lon,lat,node,access_s,cost\n0,a,b,1,1,0,0,abc\n"),
    ("candidates.csv", "id,name,kind,lon,lat,node,access_s,cost\n0,a,b,1,1,0,0\n"),
    ("candidates.csv", "id,name,kind,lon,lat,node,access_s,cost\n0,a,b,1,1,0,0,nan\n"),
    ("candidates.csv", "id,name,kind,lon,lat,node,access_s,cost\n0,a,b,1,1,9999,0,1\n"),
])
def test_malformed_files(folder, name, content):
    (folder / name).write_text(content, encoding="utf-8")
    with pytest.raises(ValidationError):
        load_dataset(folder)


def test_missing_and_binary_files(folder):
    (folder / "cells.csv").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(ValidationError):
        load_dataset(folder)
    (folder / "cells.csv").unlink()
    with pytest.raises(ValidationError):
        load_dataset(folder)
    np.savez(folder / "n.npz", indptr=np.array([0, 5]), indices=np.array([0]), weights=np.array([1.0]),
             lon=np.zeros(1), lat=np.zeros(1))
    with pytest.raises(ValidationError):
        load_network(folder / "n.npz")


def test_negative_weight_rejected(folder):
    lines = (folder / "cells.csv").read_text().splitlines()
    lines[1] = ",".join(lines[1].split(",")[:-1] + ["-1"])
    (folder / "cells.csv").write_text("\n".join(lines))
    with pytest.raises(ValidationError):
        load_dataset(folder)


def test_packaged_district_meets_n1():
    ds = load_dataset(DATA)
    assert len(ds.candidates) >= 200 and len(ds.grid) >= 2000
    totals = ds.grid.weights.sum(axis=1)
    assert totals == pytest.approx(np.full(len(totals), ds.grid.population.sum()), rel=1e-4)


# ------------------------------------------------------------------ analysis


@pytest.mark.parametrize("method", METHODS)
def test_dispatch(method):
    r = solve(random_instance(np.random.default_rng(1)), SolverConfig(12), method)
    assert r.objective > 0


def test_dispatch_errors_and_greedy_choice():
    inst = random_instance(np.random.default_rng(1))
    with pytest.raises(ValidationError):
        solve(inst, SolverConfig(5), "magic")
    assert "budget" in solve(inst, SolverConfig(5)).solver_info
    assert "robust" in solve(inst, SolverConfig(5, mode="robust")).solver_info
    assert "robust" in solve(inst, SolverConfig(5, overlap_penalty=1)).solver_info


def test_compare():
    for seed in range(5):
        inst = random_instance(np.random.default_rng(seed))
        c = compare_nominal_robust(inst, SolverConfig(12, nominal_scenario=1), "enumerate")
        # mục tiêu tuyệt đối: so trên cùng thang nhu cầu
        total = inst.weights.sum(axis=1)
        assert min(np.array(c.robust_coverage) * total) >= min(np.array(c.nominal_coverage) * total) - 1e-9
        assert c.price_of_robustness >= -1e-9
        assert isinstance(c.worst_case_gain, float)
    with pytest.raises(ValidationError):
        compare_nominal_robust(inst, SolverConfig(0, min_double_fraction=0.9), "enumerate")


def test_curve_monotone_for_exact():
    pts = budget_curve(random_instance(np.random.default_rng(2)), SolverConfig(0), [20, 0, 5, 10], "exact")
    assert [p.budget for p in pts] == [0, 5, 10, 20]
    obj = [p.result.objective for p in pts]
    assert obj == sorted(obj) and obj[0] == 0 and pts[0].n_stations == 0


def test_outage():
    inst = CoverageInstance.build([[0], [1], [1]], [[5, 3]], [1, 1, 1])
    assert outage_impact(inst, [0, 1, 2], SolverConfig(9)) == [(0, 3.0), (1, 8.0), (2, 8.0)]


def test_check_submodularity():
    inst = random_instance(np.random.default_rng(4), nj=5)
    assert check_submodularity(inst, SolverConfig(99, double_bonus=0.5))
    split = CoverageInstance.build([[0], [1]], [[1, 0], [0, 1]], [1, 1])
    assert not check_submodularity(split, SolverConfig(9, mode="robust"))
    nested = CoverageInstance.build([[0], [0]], [[1]], [1, 1])
    assert not check_submodularity(nested, SolverConfig(9, overlap_penalty=5))
    assert check_submodularity(CoverageInstance.build([], [[1]], []), SolverConfig(9))
