"""Reference endpoints for the request form (no login needed)."""

from __future__ import annotations

from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, Path, Query, Request

from common.contracts.messages import (
    CompanyProfile,
    FormOptions,
    PickupDates,
    PostcodeInfo,
    QuoteTerms,
)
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


@router.get(
    "/reference/company",
    response_model=CompanyProfile,
    responses=ERRORS,
    summary="Public company profile (name, address, register) for header and legal pages",
)
def get_company(
    request: Request,
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
) -> CompanyProfile:
    return reference.company(conn, today)


@router.get(
    "/reference/terms",
    response_model=QuoteTerms,
    summary="Quote terms in German or English",
)
def get_terms(
    request: Request,
    lang: Literal["de", "en"] = Query(default="de", description="Language of the terms"),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
) -> QuoteTerms:
    return reference.terms(conn, lang)


@router.get(
    "/reference/pickup-dates",
    response_model=PickupDates,
    responses=ERRORS,
    summary="Days a pickup may be requested on (holidays of the pickup's state)",
)
@ratelimit.postcode
def get_pickup_dates(
    request: Request,
    plz: str | None = Query(default=None, max_length=10, description="Pickup postcode"),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
    today=Depends(get_clock_today),
    cache: BuildAwareSnapshotCache = Depends(get_cache),
) -> PickupDates:
    return reference.pickup_dates(conn, today, cache, plz)
