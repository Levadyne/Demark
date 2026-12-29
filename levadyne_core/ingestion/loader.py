"""Unified Layer 0 document loader supporting .pdf, .docx, and .txt."""

from __future__ import annotations

from pathlib import Path

from levadyne_core.ingestion.docx_txt_reader import read_docx, read_txt
from levadyne_core.ingestion.pdf_reader import read_pdf
from levadyne_core.schemas.document import CanonicalDocumentIR


def load_document(path: str | Path) -> CanonicalDocumentIR:
    """Load any supported document into a normalized CanonicalDocumentIR."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        return read_pdf(p)
    if ext == ".docx":
        return read_docx(p)
    if ext == ".txt":
        return read_txt(p)
    raise ValueError(f"Desteklenmeyen dosya formatı: {ext}. Yalnızca .pdf, .docx ve .txt desteklenir.")
