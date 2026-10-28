"""Request/response contract between website and quote API (schema_version "1.1").

messages    the models (QuoteRequestBody, AuthContext, QuoteResponse, AnalystQuoteView,
            ErrorResponse)
errors      error and message codes with German and English text
validation  structure and business checks (injectable clock)
mapping     body -> engine request, engine result -> answers
service     submit(): one submission from body to answer (used by the API in phase 9)
export      JSON Schemas -> docs/contracts/
"""

from common.contracts.messages import (
    SCHEMA_VERSION,
    AnalystQuoteView,
    AuthContext,
    ErrorResponse,
    QuoteRequestBody,
    QuoteResponse,
)

__all__ = [
    "SCHEMA_VERSION",
    "AnalystQuoteView",
    "AuthContext",
    "ErrorResponse",
    "QuoteRequestBody",
    "QuoteResponse",
]
