import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from covercity_api.main import create_app

BASE = "/api/areas/caugiay"


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(Path(__file__).parents[2] / "data")) as c:
        yield c


def test_area(client):
    assert client.get("/api/health").json()["status"] == "ok"
    s = client.get("/api/areas").json()[0]
    assert s["id"] == "caugiay" and s["n_cells"] >= 2000 and s["n_candidates"] >= 200
    d = client.get(BASE).json()
    assert len(d["candidates"]) == s["n_candidates"] and len(d["weights"]) == 3
    assert len(d["cell_lon"]) == s["n_cells"] and d["boundary"]["type"] == "Feature"
    assert 3e-4 < d["cell_size"][0] < 5e-4


def test_service_areas_and_isochrone(client):
    a = client.post(f"{BASE}/service-areas", json={"radius_s": 120}).json()
    b = client.post(f"{BASE}/service-areas", json={"radius_s": 240}).json()
    assert all(x <= y for x, y in zip(a["covered_cells"], b["covered_cells"]))
    iso = client.post(f"{BASE}/isochrone", json={"radius_s": 120, "stations": [0]}).json()
    assert len(iso["cells"]) == a["covered_cells"][0]
    assert iso["segments"] and all(s[4] <= 120.1 for s in iso["segments"])


@pytest.mark.parametrize("extra", [
    {}, {"mode": "robust"}, {"method": "milp"}, {"double_bonus": 0.5}, {"overlap_penalty": 5000},
    {"method": "greedy-cardinality", "max_stations": 4}, {"method": "milp", "min_double_fraction": 0.05}])
def test_optimize(client, extra):
    r = client.post(f"{BASE}/optimize", json={"radius_s": 120, "budget": 40, "time_limit_s": 20, **extra})
    assert r.status_code == 200
    d = r.json()
    m = d["result"]
    assert m["status"] in ("optimal", "feasible") and m["lb"] <= m["ub"] and m["total_cost"] <= 40
    assert len(d["cover_count"]) >= 2000 and len(d["outage"]) == len(m["selected_stations"])
    assert all(0 <= y <= x <= 1 for x, y in zip(d["coverage"], d["double_coverage"]))


def test_compare_curve_and_exports(client):
    q = {"radius_s": 120, "budget": 40, "method": "milp", "time_limit_s": 60}
    c = client.post(f"{BASE}/compare", json=q).json()
    assert c["worst_case_gain"] >= -1e-3 and c["price_of_robustness"] >= -1e-3
    pts = client.post(f"{BASE}/curve", json={**q, "method": "greedy", "budgets": [40, 0, 80]}).json()
    assert [p["budget"] for p in pts] == [0, 40, 80]
    assert pts[0]["coverage"] == [0, 0, 0] and pts[2]["coverage"][0] > pts[1]["coverage"][0]
    rows = list(csv.reader(io.StringIO(client.post(f"{BASE}/export.csv", json=q).content.decode("utf-8-sig"))))
    assert len(rows) - 1 == len(c["nominal"]["result"]["selected_stations"])
    pdf = client.post(f"{BASE}/report.pdf", json=q)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and len(pdf.content) > 20_000


def test_infeasible_is_reported_not_crashed(client):
    q = {"radius_s": 60, "budget": 5, "method": "milp", "min_double_fraction": 1}
    d = client.post(f"{BASE}/optimize", json=q).json()
    assert d["result"]["status"] == "infeasible" and d["result"]["lb"] is None
    assert client.post(f"{BASE}/report.pdf", json=q).status_code == 200


@pytest.mark.parametrize("path,body,code", [
    ("/api/areas/khong-co/optimize", {}, 404), (f"{BASE}/optimize", {"budget": -1}, 422),
    (f"{BASE}/optimize", {"budget": "abc"}, 422), (f"{BASE}/optimize", {"method": "magic"}, 422),
    (f"{BASE}/optimize", {"nominal_scenario": 9}, 422), (f"{BASE}/optimize", {"unknown": 1}, 422),
    (f"{BASE}/optimize", {"method": "enumerate"}, 422), (f"{BASE}/isochrone", {"stations": [99999]}, 422),
    (f"{BASE}/optimize", {"min_double_fraction": 0.1}, 422), (f"{BASE}/compare", {"nominal_scenario": 9}, 422),
    ("/api/areas", {"name": "x"}, 422)])
def test_bad_requests(client, path, body, code):
    r = client.post(path, json=body)
    assert r.status_code == code and r.json()["detail"]


CUSTOM = {
    "name": "Thử", "scenarios": ["a", "b"], "nodes": [[105.0, 21.0], [105.001, 21.0], [105.002, 21.0]],
    "edges": [[0, 1, 30], [1, 0, 30], [1, 2, 30], [2, 1, 30]],
    "cells": [{"lon": 105 + k / 1000, "lat": 21, "node": k, "weights": [10, k]} for k in range(3)],
    "candidates": [{"name": "=1+1", "lon": 105, "lat": 21, "node": k, "cost": 1} for k in range(3)],
}


def test_custom_area(client):
    a = client.post("/api/areas", json=CUSTOM)
    assert a.status_code == 201
    base = f"/api/areas/{a.json()['id']}"
    r = client.post(f"{base}/optimize", json={"radius_s": 30, "budget": 1, "method": "enumerate"}).json()
    assert r["result"]["selected_stations"] == [1] and r["coverage"] == [1, 1]
    assert "'=1+1" in client.post(f"{base}/export.csv", json={"radius_s": 30, "budget": 1}).text
    assert client.post(f"{base}/report.pdf", json={"radius_s": 30, "budget": 1}).status_code == 200


@pytest.mark.parametrize("change", [
    {"scenarios": ["a", "a"]}, {"scenarios": ["a"]}, {"edges": [[0, 9, 1]]}, {"edges": [[0, 1, -5]]},
    {"cells": [{"lon": 105, "lat": 21, "node": 77, "weights": [1, 1]}]},
    {"cells": [{"lon": 105, "lat": 21, "node": 0, "weights": [-1, 1]}]}])
def test_bad_custom_area(client, change):
    assert client.post("/api/areas", json={**CUSTOM, **change}).status_code == 422


def test_custom_areas_are_private_and_evicted(client):
    ids = [client.post("/api/areas", json=CUSTOM).json()["id"] for _ in range(11)]
    assert len(set(ids)) == 11
    assert [a["id"] for a in client.get("/api/areas").json()] == ["caugiay"]
    assert client.get(f"/api/areas/{ids[0]}").status_code == 404
    assert client.get(f"/api/areas/{ids[-1]}").status_code == 200


def test_busy_server_answers_503(monkeypatch):
    from covercity_api import service as sv
    monkeypatch.setattr(sv, "MAX_PARALLEL", 0)
    monkeypatch.setattr(sv, "QUEUE_S", 0.01)
    with TestClient(create_app(Path(__file__).parents[2] / "data")) as c:
        r = c.post(f"{BASE}/optimize", json={"radius_s": 60, "budget": 10})
        assert r.status_code == 503 and "bận" in r.json()["detail"] and r.headers["retry-after"]
