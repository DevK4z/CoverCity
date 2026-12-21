"""Lối gọi trong trình duyệt phải cho kết quả giống REST API."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from covercity_api.local import LocalApi
from covercity_api.main import create_app

from .test_api import CUSTOM

DATA = Path(__file__).parents[2] / "data"
Q = {"radius_s": 120, "budget": 40}


@pytest.fixture(scope="module")
def pair():
    with TestClient(create_app(DATA)) as c:
        yield c, LocalApi(str(DATA))


def scrub(v):
    if isinstance(v, dict):
        return {k: scrub(x) for k, x in v.items() if k not in ("runtime_ms", "id", "input", "type", "ctx", "url")}
    return [scrub(x) for x in v] if isinstance(v, list) else v


@pytest.mark.parametrize("path,body", [
    ("/areas", None), ("/areas/caugiay", None), ("/areas/xx", None), ("/areas", CUSTOM), ("/areas", {"name": "x"}),
    ("/areas/caugiay/service-areas", {"radius_s": 60}), ("/areas/caugiay/isochrone", {"stations": [1], "radius_s": 60}),
    ("/areas/caugiay/optimize", Q), ("/areas/caugiay/optimize", {"budget": -1}), ("/areas/xx/optimize", Q),
    ("/areas/caugiay/optimize", {"nominal_scenario": 9}), ("/areas/caugiay/compare", Q),
    ("/areas/caugiay/curve", {**Q, "budgets": [0, 20]}), ("/areas/caugiay/export.csv", Q)])
def test_same_as_http(pair, path, body):
    http, local = pair
    r = http.get("/api" + path) if body is None else http.post("/api" + path, json=body)
    status, kind, raw = local.call(path, None if body is None else json.dumps(body))
    assert status == r.status_code and kind == r.headers["content-type"]
    if "json" in kind:
        assert scrub(json.loads(raw)) == scrub(r.json())
    else:
        assert raw == r.content


def test_pdf_unknown_route_and_fixed_id(pair):
    local = pair[1]
    assert local.call("/areas/caugiay/report.pdf", json.dumps(Q))[2].startswith(b"%PDF")
    assert local.call("/areas/caugiay/nope", json.dumps(Q))[0] == local.call("/x")[0] == 404
    local.call("/areas", json.dumps(CUSTOM), "custom-abc")
    assert local.call("/areas/custom-abc")[0] == 200
