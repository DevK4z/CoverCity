import math

import networkx as nx
import numpy as np
import pytest

from covercity_core import RoadNetwork, ValidationError
from covercity_core.routing import (Router, build_instance, choose_direction, coverage_matrix, isochrone,
                                    jaccard_matrix, service_areas)

from .helpers import random_dataset


def to_nx(n, edges):
    g = nx.DiGraph()
    g.add_nodes_from(range(n))
    for u, v, w in edges:
        if not g.has_edge(u, v) or g[u][v]["weight"] > w:
            g.add_edge(u, v, weight=w)
    return g


@pytest.mark.parametrize("seed", range(25))
@pytest.mark.parametrize("radius", [math.inf, 12.0, 0.0])
def test_dijkstra_matches_networkx(seed, radius):
    ds, edges = random_dataset(np.random.default_rng(seed))
    ref = nx.single_source_dijkstra_path_length(to_nx(40, edges), 3,
                                                cutoff=None if radius == math.inf else radius)
    got = Router(ds.network).distances([(3, 0.0)], radius)
    assert got.keys() == ref.keys()
    assert all(got[v] == pytest.approx(ref[v]) for v in ref)


@pytest.mark.parametrize("seed", range(10))
def test_multi_source_is_min_over_sources(seed):
    ds, _ = random_dataset(np.random.default_rng(seed))
    r = Router(ds.network)
    src = [(1, 2.0), (5, 0.5), (9, 0.0), (1, 4.0)]
    each = [r.distances([s], 15) for s in src]
    got = r.distances(src, 15)
    assert got.keys() == set().union(*each)
    for v, d in got.items():
        assert d == pytest.approx(min(e.get(v, math.inf) for e in each))


@pytest.mark.parametrize("seed", range(20))
def test_service_areas_from_definition(seed):
    """Hai chiều T4 trùng nhau và trùng định nghĩa d(i, j) <= R tính bằng networkx."""
    ds, edges = random_dataset(np.random.default_rng(seed))
    g = to_nx(40, edges)
    dist = dict(nx.all_pairs_dijkstra_path_length(g))
    R = 14.0
    expected = [[i for i in range(len(ds.grid))
                 if dist[ds.grid.node[i]].get(c.node, math.inf) + ds.grid.access_s[i] + c.access_s <= R]
                for c in ds.candidates]
    for direction in ("station", "demand", "auto"):
        assert [p.tolist() for p in service_areas(ds, R, direction)] == expected


def test_direction_matters_on_oneway():
    """Đường một chiều 0 -> 1: ô ở nút 0 tới được trạm ở nút 1, ngược lại thì không."""
    from covercity_core import Candidate, Dataset, DemandGrid
    net = RoadNetwork.from_edges(2, [(0, 1, 5.0)])
    grid = DemandGrid(np.zeros(2), np.zeros(2), np.array([0, 1]), np.zeros(2), np.ones(2), ("s",), np.ones((1, 2)))
    ds = Dataset(net, grid, tuple(Candidate(v, "", "", 0, 0, v, 0.0, 1.0) for v in (0, 1)))
    for d in ("station", "demand"):
        assert [p.tolist() for p in service_areas(ds, 5.0, d)] == [[0], [0, 1]]
        assert [p.tolist() for p in service_areas(ds, 4.9, d)] == [[0], [1]]


def test_choose_direction():
    ds, _ = random_dataset(np.random.default_rng(0), cells=4, stations=30)
    assert choose_direction(ds) == "demand"
    ds, _ = random_dataset(np.random.default_rng(0), cells=60, stations=3)
    assert choose_direction(ds) == "station"


def test_reverse_twice_is_same_graph():
    ds, _ = random_dataset(np.random.default_rng(1))
    a = Router(ds.network).distances([(0, 0.0)])
    b = Router(ds.network.reverse().reverse()).distances([(0, 0.0)])
    assert a == pytest.approx(b)


def test_isochrone_consistent_with_distances():
    ds, _ = random_dataset(np.random.default_rng(2))
    iso = isochrone(ds, [0, 1], 12.0)
    ref = Router(ds.network.reverse()).distances([(ds.candidates[j].node, ds.candidates[j].access_s)
                                                  for j in (0, 1)], 12.0)
    assert iso.nodes == ref
    assert iso.segments
    for a, b, t in iso.segments:
        assert a <= b and t == pytest.approx(max(ref[a], ref[b]))
    assert isochrone(ds, [], 12.0).nodes == {}


def test_matrices():
    covers = tuple(np.array(p, dtype=np.int64) for p in ([0, 1, 2], [2, 3], [], []))
    a = coverage_matrix(covers, 5)
    assert a.sum() == 5 and a[2, 0] and a[2, 1] and not a[4].any()
    o = jaccard_matrix(covers, 5)
    assert o[0, 1] == o[1, 0] == pytest.approx(1 / 4)
    assert o[2, 3] == 0 and np.all(o.diagonal() == 0)


def test_build_instance():
    ds, _ = random_dataset(np.random.default_rng(3))
    inst = build_instance(ds, 10.0)
    assert inst.n_stations == 8 and inst.n_cells == 30 and inst.scenarios == ("a", "b")


def test_invalid_arguments():
    ds, _ = random_dataset(np.random.default_rng(0))
    r = Router(ds.network)
    for bad in ([(99, 0.0)], [(-1, 0.0)], [(0, -1.0)]):
        with pytest.raises(ValidationError):
            r.distances(bad)
    for bad_r in (-1.0, math.nan, math.inf):
        with pytest.raises(ValidationError):
            service_areas(ds, bad_r)
        with pytest.raises(ValidationError):
            isochrone(ds, [0], bad_r)
    with pytest.raises(ValidationError):
        service_areas(ds, 1.0, "sideways")
    with pytest.raises(ValidationError):
        isochrone(ds, [99], 1.0)
