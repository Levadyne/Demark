"""Layer 0: Lossless DOCX and TXT Readers with Canonical Unicode Normalization."""

from __future__ import annotations

from pathlib import Path

import docx
from docx.document import Document as DocxDocument
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from levadyne_core.ingestion.unicode_norm import canonicalize_text
from levadyne_core.schemas.document import (
    BlockKind,
    CanonicalDocumentIR,
    DocumentBlock,
    RunOffset,
    TableCellCoord,
)


def _iter_docx_body_items(doc: DocxDocument):
    """Yield paragraphs and tables in exact document order."""
    body = doc.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, doc)
        elif isinstance(child, CT_Tbl):
            yield Table(child, doc)


def read_docx(path: Path) -> CanonicalDocumentIR:
    """Read a .docx file preserving exact document order, runs, and table header coordinates."""
    if not path.is_file():
        raise FileNotFoundError(f"DOCX dosyası bulunamadı: {path}")

    doc = docx.Document(str(path))
    blocks: list[DocumentBlock] = []
    agg_stats: dict[str, int] = {
        "apostrophes_normalized": 0,
        "pua_glyphs_fixed": 0,
        "ligatures_expanded": 0,
        "invisible_stripped": 0,
    }

    p_idx = 0
    t_idx = 0

    for item in _iter_docx_body_items(doc):
        if isinstance(item, Paragraph):
            raw_text = item.text
            if not raw_text.strip():
                p_idx += 1
                continue

            runs: list[RunOffset] = []
            cursor = 0
            for r_i, run in enumerate(item.runs):
                r_txt = run.text
                runs.append(RunOffset(run_index=r_i, start=cursor, end=cursor + len(r_txt), text=r_txt))
                cursor += len(r_txt)

            norm = canonicalize_text(raw_text)
            for k, v in norm.stats.items():
                agg_stats[k] = agg_stats.get(k, 0) + v

            blocks.append(
                DocumentBlock(
                    block_id=f"p{p_idx:04d}",
                    kind=BlockKind.PARAGRAPH,
                    raw_text=raw_text,
                    canonical_text=norm.canonical_text,
                    offset_map=norm.offset_map,
                    runs=runs,
                )
            )
            p_idx += 1

        elif isinstance(item, Table):
            headers: list[str] = []
            if item.rows:
                headers = [canonicalize_text(c.text.strip()).canonical_text for c in item.rows[0].cells]

            for r_i, row in enumerate(item.rows):
                left_label = (
                    canonicalize_text(row.cells[0].text.strip()).canonical_text
                    if row.cells
                    else None
                )
                for c_i, cell in enumerate(row.cells):
                    raw_text = cell.text.strip()
                    if not raw_text:
                        continue
                    norm = canonicalize_text(raw_text)
                    for k, v in norm.stats.items():
                        agg_stats[k] = agg_stats.get(k, 0) + v

                    hdr = headers[c_i] if r_i > 0 and c_i < len(headers) else None
                    lbl = left_label if c_i > 0 else None
                    blocks.append(
                        DocumentBlock(
                            block_id=f"t{t_idx}_r{r_i}_c{c_i}",
                            kind=BlockKind.TABLE_CELL,
                            raw_text=raw_text,
                            canonical_text=norm.canonical_text,
                            offset_map=norm.offset_map,
                            runs=[RunOffset(run_index=0, start=0, end=len(norm.canonical_text), text=norm.canonical_text)],
                            table_coord=TableCellCoord(
                                table_index=t_idx,
                                row_index=r_i,
                                col_index=c_i,
                                header_text=hdr,
                                left_label_text=lbl,
                            ),
                        )
                    )
            t_idx += 1

    return CanonicalDocumentIR(
        doc_id=path.stem,
        filename=path.name,
        source_format=".docx",
        page_count=1,
        blocks=blocks,
        normalization_stats=agg_stats,
    )


def read_txt(path: Path) -> CanonicalDocumentIR:
    """Read a UTF-8 or CP1254 plain text file into CanonicalDocumentIR."""
    if not path.is_file():
        raise FileNotFoundError(f"TXT dosyası bulunamadı: {path}")

    raw_bytes = path.read_bytes()
    try:
        content = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        content = raw_bytes.decode("cp1254", errors="replace")

    blocks: list[DocumentBlock] = []
    agg_stats: dict[str, int] = {
        "apostrophes_normalized": 0,
        "pua_glyphs_fixed": 0,
        "ligatures_expanded": 0,
        "invisible_stripped": 0,
    }

    for idx, line in enumerate(content.splitlines()):
        if not line.strip():
            continue
        norm = canonicalize_text(line)
        for k, v in norm.stats.items():
            agg_stats[k] = agg_stats.get(k, 0) + v
        blocks.append(
            DocumentBlock(
                block_id=f"p{idx:04d}",
                kind=BlockKind.PARAGRAPH,
                raw_text=line,
                canonical_text=norm.canonical_text,
                offset_map=norm.offset_map,
                runs=[RunOffset(run_index=0, start=0, end=len(norm.canonical_text), text=norm.canonical_text)],
            )
        )

    return CanonicalDocumentIR(
        doc_id=path.stem,
        filename=path.name,
        source_format=".txt",
        page_count=1,
        blocks=blocks,
        normalization_stats=agg_stats,
    )
