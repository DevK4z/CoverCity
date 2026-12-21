"""Gọi dịch vụ không qua HTTP, dùng khi chạy trong trình duyệt bằng Pyodide.

Đường dẫn, dữ liệu vào và thông báo lỗi giống hệt REST API (test đối chứng hai lối gọi).
"""
from __future__ import annotations

import json
from pathlib import Path

from covercity_core import ValidationError
from pydantic import BaseModel
from pydantic import ValidationError as SchemaError

from . import schemas as sc
from .service import NotFound, Service

Reply = tuple[int, str, bytes]


def _json(value: BaseModel | list[sc.AreaSummary] | list[sc.CurvePointOut], status: int = 200) -> Reply:
    data = [v.model_dump(mode="json") for v in value] if isinstance(value, list) else value.model_dump(mode="json")
    return status, "application/json", json.dumps(data, ensure_ascii=False).encode()


def _error(status: int, detail: object) -> Reply:
    return status, "application/json", json.dumps({"detail": detail}, ensure_ascii=False).encode()


class LocalApi:
    def __init__(self, data_dir: str) -> None:
        self.service = Service(Path(data_dir))

    def call(self, path: str, body: str | None = None, new_id: str | None = None) -> Reply:
        """``body`` là JSON (POST) hoặc None (GET); ``new_id`` cố định mã khu vực khi nạp lại."""
        try:
            return self._route(path.strip("/").split("/"), body, new_id)
        except SchemaError as e:
            return _error(422, [{"loc": ["body", *x["loc"]], "msg": x["msg"]} for x in e.errors()])
        except ValidationError as e:
            return _error(422, str(e))
        except NotFound as e:
            return _error(404, str(e))

    def _route(self, parts: list[str], body: str | None, new_id: str | None) -> Reply:
        s = self.service
        if parts == ["areas"]:
            if body is None:
                return _json([s.summary(a) for a in s.public_areas()])
            return _json(s.summary(s.add(sc.CustomArea.model_validate_json(body), new_id)), 201)
        if len(parts) == 2 and parts[0] == "areas" and body is None:
            return _json(s.detail(parts[1]))
        if len(parts) != 3 or parts[0] != "areas" or body is None:
            raise NotFound("Không có đường dẫn này")
        area, action = parts[1:]
        s.area(area)
        if action == "service-areas":
            return _json(s.service_areas(area, sc.RadiusIn.model_validate_json(body).radius_s))
        if action == "isochrone":
            iso = sc.IsochroneIn.model_validate_json(body)
            return _json(s.isochrone(area, iso.stations, iso.radius_s))
        if action == "curve":
            return _json(s.curve_out(area, sc.CurveIn.model_validate_json(body)))
        q = sc.OptimizeIn.model_validate_json(body)
        if action == "optimize":
            return _json(s.optimize(area, q))
        if action == "compare":
            return _json(s.compare(area, q))
        if action == "export.csv":
            return 200, "text/csv; charset=utf-8", s.csv(area, q).encode()
        if action == "report.pdf":
            return 200, "application/pdf", s.pdf(area, q)
        raise NotFound("Không có đường dẫn này")
