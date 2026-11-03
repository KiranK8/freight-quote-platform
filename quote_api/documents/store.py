"""Quote documents on disk: made on the first download, then served from the file.

Key: quote number + version + kind (PDF/XLSX) + language. The file lies below the quotes
folder (config documents.folder; a volume in the container, git-ignored), e.g.
2026/Q-2026-000088-v1-de.pdf; its path and SHA-256 are in quote.quote_document. Before a
download the file is read and its hash compared: a missing or changed file is generated
again (and logged). A new quote version (repricing) has a new key, so its documents are
new; the documents of the old version stay as they were sent.
Every download writes the quote event PDF_DOWNLOADED or XLSX_DOWNLOADED.
"""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import psycopg

from quote_api.documents import data as doc_data
from quote_api.documents import pdf, xlsx
from quote_api.errors import ApiError
from quote_api.services import lifecycle

log = logging.getLogger("quote_api.documents")

KINDS = {
    "pdf": ("PDF", "application/pdf", "PDF_DOWNLOADED"),
    "xlsx": (
        "XLSX",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "XLSX_DOWNLOADED",
    ),
}


@dataclass
class Document:
    content: bytes
    filename: str
    media_type: str
    generated: bool


def _render(conn: psycopg.Connection, row: dict, kind: str, lang: str, today: date) -> bytes:
    content = doc_data.build(conn, row, lang, today)
    return pdf.render(content) if kind == "pdf" else xlsx.build(content)


def _write(folder: Path, relative: str, content: bytes) -> None:
    target = folder / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_bytes(content)
    os.replace(temporary, target)  # readers never see a half-written file


def get(
    conn: psycopg.Connection,
    row: dict,
    kind: str,
    lang: str,
    folder: Path,
    user_id: str | None,
    today: date,
    record_event: bool = True,
) -> Document:
    if row["shown_at"] is None:
        raise ApiError(409, "DOCUMENT_NOT_AVAILABLE", detail=row["status"])
    code, media_type, event = KINDS[kind]
    quote_no, version = row["quote_id"], row["version"]
    relative = f"{quote_no[2:6]}/{quote_no}-v{version}-{lang}.{kind}"
    filename = f"{quote_no}-v{version}-{lang}.{kind}"
    stored = conn.execute(
        "SELECT path, sha256 FROM quote.quote_document "
        "WHERE quote_id = %s AND version = %s AND kind = %s AND language = %s FOR UPDATE",
        (quote_no, version, code, lang),
    ).fetchone()
    content: bytes | None = None
    if stored is not None:
        try:
            on_disk = (folder / stored[0]).read_bytes()
        except OSError:
            on_disk = None
        if on_disk is not None and hashlib.sha256(on_disk).hexdigest() == stored[1]:
            content = on_disk
        else:
            log.warning("document missing or changed, generated again", extra={"quote": quote_no})
    generated = content is None
    if content is None:
        content = _render(conn, row, kind, lang, today)
        _write(folder, relative, content)
        conn.execute(
            "INSERT INTO quote.quote_document "
            "(quote_id, version, kind, language, path, sha256, size_bytes) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (quote_id, version, kind, language) DO UPDATE SET "
            "path = EXCLUDED.path, sha256 = EXCLUDED.sha256, size_bytes = EXCLUDED.size_bytes, "
            "created_at = now()",
            (
                quote_no,
                version,
                code,
                lang,
                relative,
                hashlib.sha256(content).hexdigest(),
                len(content),
            ),
        )
    if record_event:  # not for the copy attached to the sales e-mail (phase 12)
        lifecycle.event(
            conn, quote_no, version, event, user_id, {"language": lang, "generated": generated}
        )
    return Document(content, filename, media_type, generated)
