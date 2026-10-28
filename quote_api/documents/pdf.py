"""The quote as PDF: Jinja template + CSS, rendered by WeasyPrint.

WeasyPrint turns HTML and CSS into PDF and needs the Pango/HarfBuzz text libraries of
Linux. They are installed in the API container (Dockerfile); on Windows they would need
a separate GTK installation, so PDFs are made only by the container (decision 120). The
import is therefore inside render(): the rest of the API (and its tests) runs anywhere.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from quote_api.documents.data import DocumentData, date_text, money_text

TEMPLATES = Path(__file__).resolve().parent / "templates"
_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _number(value: Decimal, lang: str) -> str:
    text = f"{value.normalize():f}"
    if "." in text:
        whole, frac = text.split(".")
        frac = frac.ljust(2, "0")
    else:
        whole, frac = text, ""
    whole = f"{int(whole):,}" if whole.lstrip("-").isdigit() else whole
    if lang == "de":
        whole = whole.replace(",", ".")
        return f"{whole},{frac}" if frac else whole
    return f"{whole}.{frac}" if frac else whole


def html(data: DocumentData) -> str:
    lang = data.language
    return _env.get_template("quote.html.j2").render(
        d=data,
        fmt_date=lambda v: date_text(v, lang),
        fmt_money=lambda v: money_text(v, lang),
        fmt_number=lambda v: _number(Decimal(v), lang),
    )


def render(data: DocumentData) -> bytes:
    from weasyprint import CSS, HTML  # Linux text libraries: API container only

    stylesheet = CSS(filename=str(TEMPLATES / "quote.css"))
    return HTML(string=html(data), base_url=str(TEMPLATES)).write_pdf(stylesheets=[stylesheet])
