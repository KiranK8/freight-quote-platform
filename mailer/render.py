"""Render an e-mail from its Jinja2 template (mailer/templates/<template>.j2).

Every template defines three blocks - subject, text and html - each with a German and an
English version (`lang`). The HTML body is placed into _layout.html.j2 (company header and
footer). HTML is auto-escaped; the text version is not.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from quote_api.documents.data import date_text, money_text

TEMPLATES = Path(__file__).parent / "templates"

_html = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["j2"], default_for_string=True),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
_text = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=False,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
for env in (_html, _text):
    env.filters["money"] = lambda v, lang: money_text(Decimal(str(v)), lang)
    env.filters["day"] = lambda v, lang: date_text(v, lang)


@dataclass(frozen=True)
class Rendered:
    subject: str
    text: str
    html: str


def _block(env: Environment, name: str, block: str, context: dict[str, Any]) -> str:
    template = env.get_template(f"{name}.j2")
    return "".join(template.blocks[block](template.new_context(context))).strip()


def render(template: str, context: dict[str, Any]) -> Rendered:
    """`context` needs at least lang, company and base_url."""
    name = template.lower()
    subject = " ".join(_block(_text, name, "subject", context).split())
    body = _block(_html, name, "html", context)
    html = _html.get_template("_layout.html.j2").render(**context, body=body, subject=subject)
    return Rendered(subject=subject, text=_block(_text, name, "text", context) + "\n", html=html)
