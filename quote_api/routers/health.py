"""Health checks for Docker, load balancers and people.

/health  alive: the process answers (no database call) - Docker's HEALTHCHECK
/ready   ready: the database answers and the reference data is there (a price list and a
         reference build id); otherwise 503 SERVICE_UNAVAILABLE
"""

from __future__ import annotations

import logging

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from pydantic import BaseModel

from common.contracts.validation import error
from quote_api.errors import error_json

router = APIRouter(tags=["health"])
log = logging.getLogger("quote_api")


class Health(BaseModel):
    status: str


class Ready(BaseModel):
    status: str
    database: str
    reference_build: str | None
    price_lists: int


@router.get("/health", response_model=Health, summary="The API process is alive")
def health() -> Health:
    return Health(status="ok")


@router.get("/ready", response_model=Ready, summary="Database and reference data reachable")
def ready(request: Request):
    try:
        with request.app.state.db_source() as conn:
            build = conn.execute("SELECT build_id FROM ref.build_info").fetchone()
            lists = conn.execute(
                "SELECT count(*) FROM ref.tariff WHERE valid_from <= current_date "
                "AND (valid_to IS NULL OR current_date < valid_to)"
            ).fetchone()[0]
    except (psycopg.Error, PoolTimeout) as exc:
        log.warning("not ready: %s", type(exc).__name__)
        return error_json(503, [error("SERVICE_UNAVAILABLE", None)], request)
    if build is None or lists == 0:
        log.warning("not ready: reference data missing")
        return error_json(503, [error("SERVICE_UNAVAILABLE", None)], request)
    return JSONResponse(
        Ready(
            status="ready", database="ok", reference_build=build[0], price_lists=lists
        ).model_dump()
    )
