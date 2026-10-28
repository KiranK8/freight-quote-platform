"""Reference endpoints for the request form (no login needed)."""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, Path, Request

from common.contracts.messages import FormOptions, PostcodeInfo
from quote_api import ratelimit
from quote_api.cache import BuildAwareSnapshotCache
from quote_api.deps import get_cache, get_clock_today, get_db
from quote_api.routers.quotes import ERRORS
from quote_api.services import reference

router = APIRouter(prefix="/api/v1", tags=["reference"])


@router.get(
    "/postcodes/{plz}",
    response_model=PostcodeInfo,
    responses=ERRORS,
    summary="Town and state of a German postcode",
)
@ratelimit.postcode
def get_postcode(
    request: Request,
    plz: str = Path(max_length=10, description="German postcode, 5 digits"),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
) -> PostcodeInfo:
    return reference.postcode(conn, plz)


@router.get(
    "/reference/form-options",
    response_model=FormOptions,
    summary="Choices and date limits for the request form",
)
def get_form_options(
    request: Request,
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    cache: BuildAwareSnapshotCache = Depends(get_cache),
) -> FormOptions:
    return reference.form_options(conn, today, cache)
