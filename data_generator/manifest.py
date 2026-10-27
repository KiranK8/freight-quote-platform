"""Expected manifest: SHA-256, size and row count of every generated file.

The manifest is committed (data_generator/expected_manifest.json); the generated files
are not. If a fresh run gives the same hashes, the output is byte-for-byte reproducible.
Row counts: data lines (text files without the header line), filled rows (xlsx, all
sheets), paragraphs plus table rows (docx), pages (pdf).
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from data_generator.common import PACKAGE_DIR, sha256_hex

MANIFEST_FILE = PACKAGE_DIR / "expected_manifest.json"


def row_count(path: str, data: bytes) -> int:
    if path.endswith((".csv", ".txt")):
        return max(data.count(b"\n") - 1, 0)
    if path.endswith(".xlsx"):
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True)
        return sum(
            1
            for ws in wb.worksheets
            for row in ws.iter_rows(values_only=True)
            if any(v is not None for v in row)
        )
    if path.endswith(".docx"):
        from docx import Document

        doc = Document(io.BytesIO(data))
        paragraphs = sum(1 for p in doc.paragraphs if p.text.strip())
        return paragraphs + sum(len(t.rows) for t in doc.tables)
    if path.endswith(".pdf"):
        from pypdf import PdfReader

        return len(PdfReader(io.BytesIO(data)).pages)
    raise ValueError(f"unknown file type: {path}")


def build_manifest(files: dict[str, bytes], cfg: dict[str, Any], postcode_hash: str) -> dict:
    return {
        "seed": cfg["seed"],
        "reference_date": cfg["reference_date"].isoformat(),
        "postcode_file_sha256": postcode_hash,
        "file_count": len(files),
        "files": {
            path: {"sha256": sha256_hex(data), "bytes": len(data), "rows": row_count(path, data)}
            for path, data in sorted(files.items())
        },
    }


def manifest_bytes(manifest: dict) -> bytes:
    return (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def load_manifest(path: Path = MANIFEST_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
