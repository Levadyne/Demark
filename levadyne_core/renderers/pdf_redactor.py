"""Layer 4C: Native Coordinate-Level Visual PDF Redactor & Live Page Renderer (PyMuPDF)."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Sequence

import pymupdf as fitz

from levadyne_core.ingestion.unicode_norm import canonical_span_to_raw
from levadyne_core.schemas.document import CanonicalDocumentIR
from levadyne_core.schemas.entities import EntityNode

_REDACT_FILL = (0.035, 0.035, 0.043)  # Pure DEMARK obsidian (#09090B)
_SEARCH_FLAGS = getattr(fitz, "TEXT_DEHYPHENATE", 0) | getattr(fitz, "TEXTFLAGS_SEARCH", 0)


def _collect_terms_by_page(
    doc: CanonicalDocumentIR,
    nodes: Sequence[EntityNode],
) -> tuple[dict[int, list[str]], list[str]]:
    """Collect active masked mention surfaces (both raw PDF slices and canonical forms) by page."""
    block_by_id = {b.block_id: b for b in doc.blocks}
    by_page: dict[int, set[str]] = {}
    global_terms: set[str] = set()

    for node in nodes:
        if not node.is_active:
            continue
        for m in node.mentions:
            candidates: list[str] = []
            pnum: int | None = None
            if m.span is not None:
                blk = block_by_id.get(m.span.block_id)
                if blk is not None:
                    pnum = blk.page_number or 1
                    raw_slice = canonical_span_to_raw(
                        blk.raw_text,
                        blk.offset_map,
                        m.span.start,
                        m.span.end,
                    ).strip()
                    if raw_slice:
                        candidates.append(raw_slice)
            candidates.extend([m.exact_text.strip(), m.root_surface.strip()])

            for term in candidates:
                if len(term) < 2:
                    continue
                if pnum is not None:
                    by_page.setdefault(pnum, set()).add(term)
                else:
                    global_terms.add(term)

    sorted_by_page = {
        p: sorted(terms, key=len, reverse=True)
        for p, terms in by_page.items()
    }
    return sorted_by_page, sorted(global_terms, key=len, reverse=True)


def _redact_single_page(page: fitz.Page, terms: Sequence[str]) -> int:
    """Apply irreversible PyMuPDF redactions (physically scrubs underlying PDF text stream)."""
    count = 0
    for term in terms:
        rects = page.search_for(term, flags=_SEARCH_FLAGS)
        if not rects and "'" in term:
            # Fallback for PDFs with typographic/modifier apostrophes when offset_map was absent
            for alt_apo in ("\u02bc", "\u2019", "\u2018"):
                rects = page.search_for(term.replace("'", alt_apo), flags=_SEARCH_FLAGS)
                if rects:
                    break
        for r in rects:
            page.add_redact_annot(r, fill=_REDACT_FILL)
            count += 1
    if count > 0:
        page.apply_redactions()
    return count


def verify_redacted_pdf_leaks(
    redacted_pdf_path: Path,
    sensitive_terms: Sequence[str],
) -> list[str]:
    """Re-open a redacted PDF and verify none of `sensitive_terms` remain in its text stream."""
    leaks: list[str] = []
    pdf = fitz.open(str(redacted_pdf_path))
    try:
        for page_idx, page in enumerate(pdf, start=1):
            for term in sensitive_terms:
                if len(term.strip()) < 2:
                    continue
                if page.search_for(term, flags=_SEARCH_FLAGS):
                    leaks.append(f"p{page_idx}:{term}")
    finally:
        pdf.close()
    return leaks


def render_redacted_pdf_page_b64(
    source_pdf_path: Path,
    doc: CanonicalDocumentIR,
    nodes: Sequence[EntityNode],
    page_number: int = 1,
    dpi: int = 144,
) -> str:
    """Render a single 1-indexed PDF page with live black redaction bars as a base64 PNG data URL."""
    by_page, global_terms = _collect_terms_by_page(doc, nodes)
    pdf = fitz.open(str(source_pdf_path))
    try:
        idx = max(0, min(len(pdf) - 1, page_number - 1))
        page = pdf[idx]
        terms = list(by_page.get(idx + 1, [])) + list(global_terms)
        _redact_single_page(page, terms)
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
        return f"data:image/png;base64,{b64}"
    finally:
        pdf.close()


def export_redacted_pdf(
    source_pdf_path: Path,
    doc: CanonicalDocumentIR,
    nodes: Sequence[EntityNode],
    out_path: Path,
) -> Path:
    """Export a permanently redacted PDF file (all underlying sensitive text physically removed)."""
    by_page, global_terms = _collect_terms_by_page(doc, nodes)
    pdf = fitz.open(str(source_pdf_path))
    try:
        for idx, page in enumerate(pdf):
            terms = list(by_page.get(idx + 1, [])) + list(global_terms)
            _redact_single_page(page, terms)
        pdf.save(str(out_path), garbage=4, deflate=True)
    finally:
        pdf.close()
    return out_path
