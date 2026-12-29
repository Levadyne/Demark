"""Layer 0: Layout-Aware PDF Reader powered by PyMuPDF (fitz).

Features:
- Extracts structured multi-column tables via `page.find_tables()` with header/left-label inheritance.
- Reconstructs logical paragraphs from visual text blocks outside table regions.
- Rejoins broken title/abbreviation line wraps (`Uzm. Dr. Selin \\n Karahan`, `Araş. \\n Gör.`).
- Applies canonical Unicode & PUA glyph normalization to every block.
"""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf as fitz

from levadyne_core.ingestion.unicode_norm import (
    canonicalize_text,
    collapse_whitespace,
    ends_with_non_terminal_abbrev,
)
from levadyne_core.schemas.document import (
    BlockKind,
    CanonicalDocumentIR,
    DocumentBlock,
    RunOffset,
    TableCellCoord,
)

RE_METADATA_LABEL = re.compile(r"^[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü0-9\s\.\-()/]{1,42}:")
RE_SPEAKER_TURN = re.compile(
    r"^(?:\[\d{2}:\d{2}(?::\d{2})?\]\s*)?"
    r"(?:Görüşmeci|Katılımcı|Moderatör|Araştırmacı|Yardımcı\s+Araştırmacı|Saha\s+Raportörü|Davacı|Davalı|Vekili)"
    r"(?:\s+\d+)?(?:\s*\([^)]+\))?\s*:",
    re.IGNORECASE,
)


def _rect_overlaps_any(bbox: tuple[float, float, float, float], rects: list[fitz.Rect]) -> bool:
    r = fitz.Rect(bbox)
    for tr in rects:
        inter = r & tr
        if not inter.is_empty and inter.get_area() > 0.35 * max(r.get_area(), 1.0):
            return True
    return False


def _merge_visual_lines(raw_lines: list[str]) -> list[str]:
    """Reconstruct logical paragraphs from visual PDF lines without splitting titles or metadata."""
    paragraphs: list[str] = []
    for raw_line in raw_lines:
        line = collapse_whitespace(raw_line)
        if not line:
            continue

        if not paragraphs:
            paragraphs.append(line)
            continue

        prev = paragraphs[-1]
        is_new_para = False

        if ends_with_non_terminal_abbrev(prev):
            # Never split after 'Prof. Dr.', 'Araş.', 'Uzm.', 'Psk.', etc.
            is_new_para = False
        elif RE_SPEAKER_TURN.match(line):
            is_new_para = True
        elif RE_METADATA_LABEL.match(line):
            is_new_para = True
        elif line.isupper() and len(line) > 3:
            is_new_para = not prev.isupper()
        elif RE_METADATA_LABEL.match(prev) and len(prev) < 95 and line[0].isupper():
            is_new_para = True
        elif prev.endswith((".", "?", "!", ":")) and line[0].isupper():
            is_new_para = True

        if is_new_para:
            paragraphs.append(line)
        else:
            # Join hyphenated word split or regular space
            if prev.endswith("-") and not prev.endswith(" -"):
                paragraphs[-1] = f"{prev}{line}"
            else:
                paragraphs[-1] = f"{prev} {line}"

    return paragraphs


def read_pdf(path: Path) -> CanonicalDocumentIR:
    """Read a PDF document into a CanonicalDocumentIR using PyMuPDF layout & table analysis."""
    if not path.is_file():
        raise FileNotFoundError(f"PDF dosyası bulunamadı: {path}")

    blocks: list[DocumentBlock] = []
    agg_stats: dict[str, int] = {
        "apostrophes_normalized": 0,
        "pua_glyphs_fixed": 0,
        "ligatures_expanded": 0,
        "invisible_stripped": 0,
    }
    para_counter = 0
    table_counter = 0

    with fitz.open(str(path)) as doc:
        page_count = len(doc)
        for page_idx, page in enumerate(doc, start=1):
            table_rects: list[fitz.Rect] = []
            page_items: list[tuple[float, str, object]] = []  # (y0, kind, payload)

            # 1. Extract structured tables if present
            try:
                tabs = page.find_tables()
                for tab in tabs.tables:
                    rows = tab.extract()
                    if not rows or len(rows) < 2:
                        continue
                    # Only treat as a real table if at least 2 columns have non-empty cells
                    if max(len(r) for r in rows) < 2:
                        continue
                    t_rect = fitz.Rect(tab.bbox)
                    table_rects.append(t_rect)
                    page_items.append((t_rect.y0, "table", rows))
            except Exception:
                pass

            # 2. Extract non-table text blocks in reading order
            raw_blocks = page.get_text("blocks")
            for b in raw_blocks:
                # b = (x0, y0, x1, y1, text, block_no, block_type)
                if b[6] != 0:  # skip image blocks
                    continue
                bbox = (float(b[0]), float(b[1]), float(b[2]), float(b[3]))
                if _rect_overlaps_any(bbox, table_rects):
                    continue
                b_text = str(b[4]).strip()
                if b_text:
                    page_items.append((bbox[1], "text", b_text))

            # Sort all items top-to-bottom by vertical coordinate y0
            page_items.sort(key=lambda item: item[0])

            buffered_lines: list[str] = []

            def flush_text_buffer(
                _lines: list[str] = buffered_lines,
                _page_idx: int = page_idx,
            ) -> None:
                nonlocal para_counter
                if not _lines:
                    return
                merged_paras = _merge_visual_lines(_lines)
                _lines.clear()
                for p_raw in merged_paras:
                    norm = canonicalize_text(p_raw)
                    for k, v in norm.stats.items():
                        agg_stats[k] = agg_stats.get(k, 0) + v
                    c_text = norm.canonical_text
                    if not c_text.strip():
                        continue
                    blocks.append(
                        DocumentBlock(
                            block_id=f"p{para_counter:04d}",
                            kind=BlockKind.PARAGRAPH,
                            page_number=_page_idx,
                            raw_text=p_raw,
                            canonical_text=c_text,
                            offset_map=norm.offset_map,
                            runs=[RunOffset(run_index=0, start=0, end=len(c_text), text=c_text)],
                        )
                    )
                    para_counter += 1

            for _, item_kind, payload in page_items:
                if item_kind == "text":
                    for ln in str(payload).splitlines():
                        if ln.strip():
                            buffered_lines.append(ln)
                elif item_kind == "table":
                    flush_text_buffer()
                    rows = payload  # type: ignore[assignment]
                    headers = [
                        collapse_whitespace(canonicalize_text(str(cell or "")).canonical_text)
                        for cell in rows[0]
                    ]
                    for r_idx, row in enumerate(rows):
                        left_label = (
                            collapse_whitespace(canonicalize_text(str(row[0] or "")).canonical_text)
                            if row
                            else None
                        )
                        for c_idx, cell_val in enumerate(row):
                            cell_raw = collapse_whitespace(str(cell_val or "").replace("\n", " "))
                            if not cell_raw:
                                continue
                            norm = canonicalize_text(cell_raw)
                            for k, v in norm.stats.items():
                                agg_stats[k] = agg_stats.get(k, 0) + v
                            c_text = norm.canonical_text
                            hdr = headers[c_idx] if r_idx > 0 and c_idx < len(headers) else None
                            lbl = left_label if c_idx > 0 else None
                            blocks.append(
                                DocumentBlock(
                                    block_id=f"t{table_counter}_r{r_idx}_c{c_idx}",
                                    kind=BlockKind.TABLE_CELL,
                                    page_number=page_idx,
                                    raw_text=cell_raw,
                                    canonical_text=c_text,
                                    offset_map=norm.offset_map,
                                    runs=[RunOffset(run_index=0, start=0, end=len(c_text), text=c_text)],
                                    table_coord=TableCellCoord(
                                        table_index=table_counter,
                                        row_index=r_idx,
                                        col_index=c_idx,
                                        header_text=hdr,
                                        left_label_text=lbl,
                                    ),
                                )
                            )
                    table_counter += 1

            flush_text_buffer()

    return CanonicalDocumentIR(
        doc_id=path.stem,
        filename=path.name,
        source_format=".pdf",
        page_count=page_count,
        blocks=blocks,
        normalization_stats=agg_stats,
    )
