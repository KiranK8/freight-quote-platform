"""The API's OpenAPI description uses exactly the contract of docs/contracts (no drift).

Every contract model (except AuthContext, which the API builds from the login and never
receives) must appear in /openapi.json with the same JSON Schema as its file in
docs/contracts. References ($ref) are resolved on both sides before comparing, because
OpenAPI keeps shared parts under components/schemas and the files under $defs. FastAPI
leaves out '"default": null' of optional fields (same meaning); that is the only
difference ignored.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from common.contracts.export import MODELS
from quote_api.config import load_settings
from quote_api.main import create_app

pytestmark = pytest.mark.api
CONTRACTS = Path(__file__).resolve().parents[2] / "docs" / "contracts"


def resolve(node, defs: dict):
    if isinstance(node, dict):
        if "$ref" in node:
            name = node["$ref"].rsplit("/", 1)[1]
            return resolve(defs[name], defs)
        return {
            k: resolve(v, defs)
            for k, v in node.items()
            if k != "$defs" and not (k == "default" and v is None)
        }
    if isinstance(node, list):
        return [resolve(v, defs) for v in node]
    return node


@pytest.fixture(scope="module")
def openapi() -> dict:
    return create_app(load_settings()).openapi()


@pytest.mark.parametrize("name", [n for n in MODELS if n != "auth_context"])
def test_openapi_schema_equals_contract_file(openapi, name):
    model = MODELS[name]
    components = openapi["components"]["schemas"]
    assert model.__name__ in components, f"{model.__name__} is not used by any endpoint"
    in_api = resolve(components[model.__name__], components)
    in_file = json.loads((CONTRACTS / f"{name}.schema.json").read_text(encoding="utf-8"))
    assert in_api == resolve(in_file, in_file.get("$defs", {}))


def test_every_api_path_is_documented(openapi):
    expected = {
        "/health",
        "/ready",
        "/api/v1/postcodes/{plz}",
        "/api/v1/reference/form-options",
        "/api/v1/quotes",
        "/api/v1/quotes/{quote_no}",
        "/api/v1/quotes/{quote_no}/accept",
        "/api/v1/quotes/{quote_no}/decline",
        "/api/v1/guest/quotes/{token}",
        "/api/v1/guest/quotes/{token}/accept",
        "/api/v1/guest/quotes/{token}/decline",
        "/api/v1/analyst/queue",
        "/api/v1/analyst/quotes/{quote_no}",
        "/api/v1/analyst/quotes/{quote_no}/approve",
        "/api/v1/analyst/quotes/{quote_no}/reject",
        "/api/v1/analyst/quotes/{quote_no}/reprice",
        "/api/v1/analyst/requests/{request_id}",
        "/api/v1/admin/status",
        "/api/v1/admin/cache/refresh",
        "/api/v1/reference/company",
        "/api/v1/reference/terms",
        "/api/v1/reference/pickup-dates",
        "/api/v1/me",
        "/api/v1/quotes/{quote_no}/request",
        "/api/v1/admin/users",
        "/api/v1/admin/users/{user_id}/link",
        "/api/v1/admin/users/{user_id}/role",
        "/api/v1/admin/users/{user_id}/block",
        "/api/v1/quotes/{quote_no}/{kind}",
        "/api/v1/guest/quotes/{token}/{kind}",
        "/api/v1/guest/requests/{token}",
        "/api/v1/guest/requests/{token}/quotes/{quote_no}/accept",
        "/api/v1/guest/requests/{token}/quotes/{quote_no}/decline",
        "/api/v1/guest/requests/{token}/quotes/{quote_no}/{kind}",
        "/api/v1/preview/measures",
        "/api/v1/analyst/summary",
        "/api/v1/locations/search",
        "/api/v1/locations/postcodes",
    }
    assert set(openapi["paths"]) == expected


def test_docs_only_in_dev():
    assert create_app(load_settings(api={"docs_environments": []})).openapi_url is None
