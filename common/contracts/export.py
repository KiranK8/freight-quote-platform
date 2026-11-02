"""Write the JSON Schemas of the contract to docs/contracts/.

Usage (venv active):  python -m common.contracts.export
The files are committed; a test checks that they match the models (re-run after a change).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from common.contracts.messages import (
    AcceptBody,
    ActionResult,
    AdminUserList,
    AnalystQueue,
    AnalystQuoteDetail,
    AnalystQuoteView,
    AnalystSummary,
    ApproveBody,
    AuthContext,
    CompanyProfile,
    DeclineBody,
    ErrorResponse,
    FormOptions,
    GuestRequest,
    LinkCustomerBody,
    LocationSearch,
    Me,
    PickupDates,
    PostcodeInfo,
    PreviewMeasures,
    PreviewMeasuresBody,
    QuoteDetail,
    QuoteList,
    QuoteRequestBody,
    QuoteResponse,
    QuoteTerms,
    RejectBody,
    SetRoleBody,
)

OUT = Path(__file__).resolve().parents[2] / "docs" / "contracts"
MODELS = {
    "quote_request": QuoteRequestBody,
    "auth_context": AuthContext,
    "quote_response": QuoteResponse,
    "analyst_quote_view": AnalystQuoteView,
    "error_response": ErrorResponse,
    # quote API (phase 9)
    "quote_detail": QuoteDetail,
    "quote_list": QuoteList,
    "accept_body": AcceptBody,
    "decline_body": DeclineBody,
    "approve_body": ApproveBody,
    "reject_body": RejectBody,
    "action_result": ActionResult,
    "analyst_queue": AnalystQueue,
    "analyst_quote_detail": AnalystQuoteDetail,
    "postcode_info": PostcodeInfo,
    "form_options": FormOptions,
    # website (phase 10, schema 1.2)
    "company_profile": CompanyProfile,
    "quote_terms": QuoteTerms,
    "pickup_dates": PickupDates,
    "me": Me,
    # login administration (phase 11, schema 1.4)
    "admin_user_list": AdminUserList,
    "link_customer_body": LinkCustomerBody,
    "set_role_body": SetRoleBody,
    # one guest link per request (1.5)
    "guest_request": GuestRequest,
    # measures preview and analyst summary (1.6)
    "preview_measures_body": PreviewMeasuresBody,
    "preview_measures": PreviewMeasures,
    "analyst_summary": AnalystSummary,
    "location_search": LocationSearch,
}
# Bodies the client sends are described as the API reads them; answers as it writes them.
REQUEST_MODELS = (
    QuoteRequestBody,
    AuthContext,
    AcceptBody,
    DeclineBody,
    ApproveBody,
    RejectBody,
    LinkCustomerBody,
    SetRoleBody,
    PreviewMeasuresBody,
)


def schema_text(model) -> str:
    mode = "validation" if model in REQUEST_MODELS else "serialization"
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
