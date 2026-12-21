"""Ứng dụng FastAPI."""
from __future__ import annotations

import os
from pathlib import Path

from covercity_core import ValidationError, __version__
from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import schemas as sc
from .service import Busy, NotFound, Service

ROOT = Path(__file__).resolve().parents[3]


def create_app(data_dir: Path | None = None, web_dir: Path | None = None) -> FastAPI:
    service = Service(data_dir or Path(os.environ.get("COVERCITY_DATA", ROOT / "data")))
    app = FastAPI(title="CoverCity API", version=__version__)
    app.add_middleware(GZipMiddleware, minimum_size=2048)
    api = APIRouter(prefix="/api")

    @app.exception_handler(ValidationError)
    def invalid(_: Request, e: ValidationError) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=422)

    @app.exception_handler(NotFound)
    def missing(_: Request, e: NotFound) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=404)

    @app.exception_handler(Busy)
    def busy(_: Request, e: Busy) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=503, headers={"Retry-After": "30"})

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @api.get("/areas")
    def areas() -> list[sc.AreaSummary]:
        return [service.summary(a) for a in service.public_areas()]

    @api.post("/areas", status_code=201)
    def add_area(area: sc.CustomArea) -> sc.AreaSummary:
        return service.summary(service.add(area))

    @api.get("/areas/{area_id}")
    def area(area_id: str) -> sc.AreaDetail:
        return service.detail(area_id)

    @api.post("/areas/{area_id}/service-areas")
    def service_areas(area_id: str, q: sc.RadiusIn) -> sc.ServiceAreasOut:
        return service.service_areas(area_id, q.radius_s)

    @api.post("/areas/{area_id}/isochrone")
    def isochrone(area_id: str, q: sc.IsochroneIn) -> sc.IsochroneOut:
        return service.isochrone(area_id, q.stations, q.radius_s)

    @api.post("/areas/{area_id}/optimize")
    def optimize(area_id: str, q: sc.OptimizeIn) -> sc.OptimizeOut:
        return service.optimize(area_id, q)

    @api.post("/areas/{area_id}/compare")
    def compare(area_id: str, q: sc.OptimizeIn) -> sc.CompareOut:
        return service.compare(area_id, q)

    @api.post("/areas/{area_id}/curve")
    def curve(area_id: str, q: sc.CurveIn) -> list[sc.CurvePointOut]:
        return service.curve_out(area_id, q)

    @api.post("/areas/{area_id}/export.csv")
    def export_csv(area_id: str, q: sc.OptimizeIn) -> Response:
        return Response(service.csv(area_id, q), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="covercity.csv"'})

    @api.post("/areas/{area_id}/report.pdf")
    def report(area_id: str, q: sc.OptimizeIn) -> Response:
        return Response(service.pdf(area_id, q), media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="bao-cao-covercity.pdf"'})

    app.include_router(api)
    web = web_dir or Path(os.environ.get("COVERCITY_WEB", ROOT / "frontend" / "dist"))
    if web.is_dir():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


app = create_app()
