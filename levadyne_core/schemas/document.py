"""Canonical document intermediate representation (IR) schemas for LEVADYNE Core v2."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class BlockKind(str, Enum):
    PARAGRAPH = "paragraph"
    HEADING = "heading"
    TABLE_CELL = "table_cell"
    HEADER = "header"
    FOOTER = "footer"
    LIST_ITEM = "list_item"


class RunOffset(BaseModel):
    """Exact character span of a formatting run inside a block (used for lossless DOCX patching)."""

    run_index: int
    start: int
    end: int
    text: str


class TableCellCoord(BaseModel):
    """Zero-based relational coordinates for multi-column tables."""

    table_index: int
    row_index: int
    col_index: int
    header_text: Optional[str] = None
    left_label_text: Optional[str] = None


class OffsetMapEntry(BaseModel):
    """Maps a character range in canonical normalized text back to raw source text."""

    canonical_start: int
    canonical_end: int
    raw_start: int
    raw_end: int


class DocumentBlock(BaseModel):
    """Single logical text unit inside a CanonicalDocumentIR."""

    block_id: str
    kind: BlockKind = BlockKind.PARAGRAPH
    page_number: Optional[int] = None
    raw_text: str
    canonical_text: str
    offset_map: list[OffsetMapEntry] = Field(default_factory=list)
    runs: list[RunOffset] = Field(default_factory=list)
    table_coord: Optional[TableCellCoord] = None

    @property
    def text(self) -> str:
        """Return canonical normalized text used by all downstream NLP layers."""
        return self.canonical_text


class CanonicalDocumentIR(BaseModel):
    """Lossless, layout-aware canonical intermediate representation of any input document."""

    doc_id: str
    filename: str
    source_format: str  # ".pdf", ".docx", ".txt"
    page_count: int = 1
    blocks: list[DocumentBlock] = Field(default_factory=list)
    normalization_stats: dict[str, int] = Field(default_factory=dict)

    def get_block(self, block_id: str) -> Optional[DocumentBlock]:
        for blk in self.blocks:
            if blk.block_id == block_id:
                return blk
        return None
