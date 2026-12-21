from __future__ import annotations

import numpy as np

from covercity_core import Candidate, CoverageInstance, Dataset, DemandGrid, RoadNetwork


def random_instance(rng, nj=8, ni=25, ns=3, uniform=False, p=0.25):
    covers = [np.nonzero(rng.random(ni) < p)[0].tolist() for _ in range(nj)]
    costs = np.ones(nj) if uniform else rng.integers(1, 10, nj).astype(float)
    return CoverageInstance.build(covers, rng.integers(0, 20, (ns, ni)).astype(float), costs)


def random_dataset(rng, n=40, m=130, cells=30, stations=8):
    """Đồ thị có hướng ngẫu nhiên, có cung song song và phần không liên thông."""
    edges = [(int(a), int(b), float(w)) for a, b, w in
             zip(rng.integers(0, n, m), rng.integers(0, n, m), rng.uniform(0, 10, m))]
    net = RoadNetwork.from_edges(n, edges, rng.random(n), rng.random(n))
    grid = DemandGrid(rng.random(cells), rng.random(cells), rng.integers(0, n, cells), rng.uniform(0, 3, cells),
                      np.ones(cells), ("a", "b"), rng.uniform(0, 5, (2, cells)))
    cand = tuple(Candidate(j, f"t{j}", "parking", 0.0, 0.0, int(rng.integers(0, n)), float(rng.uniform(0, 3)),
                           float(rng.integers(1, 9))) for j in range(stations))
    return Dataset(net, grid, cand, {"scenarios": {"a": "A", "b": "B"}}), edges
