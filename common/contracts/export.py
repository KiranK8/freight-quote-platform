"""Write the JSON Schemas of the contract to docs/contracts/.

Usage (venv active):  python -m common.contracts.export
The files are committed; a test checks that they match the models (re-run after a change).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from common.contracts.messages import (
    AnalystQuoteView,
    AuthContext,
    ErrorResponse,
    QuoteRequestBody,
    QuoteResponse,
)

OUT = Path(__file__).resolve().parents[2] / "docs" / "contracts"
MODELS = {
    "quote_request": QuoteRequestBody,
    "auth_context": AuthContext,
    "quote_response": QuoteResponse,
    "analyst_quote_view": AnalystQuoteView,
    "error_response": ErrorResponse,
}


def schema_text(model) -> str:
    mode = "validation" if model in (QuoteRequestBody, AuthContext) else "serialization"
    schema = model.model_json_schema(mode=mode)
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, model in MODELS.items():
        (OUT / f"{name}.schema.json").write_bytes(schema_text(model).encode("utf-8"))
        print(f"written docs/contracts/{name}.schema.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
