"""Layer 0: Canonical Unicode & Typography Normalization for LEVADYNE Core v2.

Eliminates the root causes identified in v1 stress tests:
- Modifier letter apostrophe (ʼ U+02BC) and curly quotes (’, ‘, `, ´) -> ASCII apostrophe (')
- PDF font-subsetting Private Use Area (PUA U+E000–U+F8FF) corrupted glyphs (, , , , , , )
- Typographic ligatures (ﬁ, ﬂ) and invisible soft hyphens / non-breaking spaces
- Preserves an exact OffsetMapEntry list for lossless mapping back to raw source coordinates.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from levadyne_core.schemas.document import OffsetMapEntry

# Apostrophe / quote variants that break Turkish suffix segmentation & regex word boundaries
APOSTROPHE_VARIANTS = {
    "\u02bc",  # ʼ MODIFIER LETTER APOSTROPHE (root cause of v1 fragmentation!)
    "\u2019",  # ’ RIGHT SINGLE QUOTATION MARK
    "\u2018",  # ‘ LEFT SINGLE QUOTATION MARK
    "\u0060",  # ` GRAVE ACCENT
    "\u00b4",  # ´ ACUTE ACCENT
    "\u2032",  # ′ PRIME
}

# Known PDF PUA glyph mappings observed in Google Docs / Word / Acrobat font subsets
PUA_GLYPH_MAP: dict[str, str] = {
    "\ue081": "(",
    "\ue082": ")",
    "\ue083": "[",
    "\ue084": "]",
    "\ue088": "-",
    "\ue089": "-",
    "\ue092": ":",
    "\ue09d": "+",
}

LIGATURE_MAP: dict[str, str] = {
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb00": "ff",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}

DASH_VARIANTS = {
    "\u2013",  # – EN DASH
    "\u2014",  # — EM DASH
    "\u2212",  # − MINUS SIGN
}

# Soft hyphens / zero-width chars that silently break regexes and tokenizers
INVISIBLE_CHARS = {
    "\u00ad",  # SOFT HYPHEN
    "\u200b",  # ZERO WIDTH SPACE
    "\u200c",  # ZERO WIDTH NON-JOINER
    "\u200d",  # ZERO WIDTH JOINER
    "\ufeff",  # BOM
}


@dataclass
class NormalizationResult:
    canonical_text: str
    offset_map: list[OffsetMapEntry]
    stats: dict[str, int]


def canonicalize_text(raw_text: str) -> NormalizationResult:
    """Normalize raw text into canonical form while tracking exact raw character offsets."""
    out_chars: list[str] = []
    offset_map: list[OffsetMapEntry] = []
    stats = {
        "apostrophes_normalized": 0,
        "pua_glyphs_fixed": 0,
        "ligatures_expanded": 0,
        "invisible_stripped": 0,
    }

    canon_pos = 0
    for raw_idx, ch in enumerate(raw_text):
        if ch in INVISIBLE_CHARS:
            stats["invisible_stripped"] += 1
            continue

        if ch in APOSTROPHE_VARIANTS:
            rep = "'"
            stats["apostrophes_normalized"] += 1
        elif ch in PUA_GLYPH_MAP:
            rep = PUA_GLYPH_MAP[ch]
            stats["pua_glyphs_fixed"] += 1
        elif 0xE000 <= ord(ch) <= 0xF8FF:
            # Unknown Private Use Area glyph -> replace with space to prevent token fusion
            rep = " "
            stats["pua_glyphs_fixed"] += 1
        elif ch in LIGATURE_MAP:
            rep = LIGATURE_MAP[ch]
            stats["ligatures_expanded"] += 1
        elif ch == "\u00a0":
            rep = " "
        else:
            rep = ch

        out_chars.append(rep)
        rep_len = len(rep)
        offset_map.append(
            OffsetMapEntry(
                canonical_start=canon_pos,
                canonical_end=canon_pos + rep_len,
                raw_start=raw_idx,
                raw_end=raw_idx + 1,
            )
        )
        canon_pos += rep_len

    canonical = "".join(out_chars)
    # Clean up spacing artifacts created by PUA replacements like "819 - 33 - 05" or "( 544 )"
    # Only collapse multiple consecutive spaces while keeping offset safety simple for PDF/TXT
    return NormalizationResult(
        canonical_text=canonical,
        offset_map=offset_map,
        stats=stats,
    )


def canonical_span_to_raw(
    raw_text: str,
    offset_map: Sequence[OffsetMapEntry],
    start: int,
    end: int,
) -> str:
    """Map a `[start, end)` span in canonical text back to the exact slice in `raw_text`."""
    if not raw_text or not offset_map or start >= end:
        return ""
    raw_start: int | None = None
    raw_end: int | None = None
    for entry in offset_map:
        if entry.canonical_end <= start:
            continue
        if entry.canonical_start >= end:
            break
        if raw_start is None or entry.raw_start < raw_start:
            raw_start = entry.raw_start
        if raw_end is None or entry.raw_end > raw_end:
            raw_end = entry.raw_end
    if raw_start is None or raw_end is None or raw_start >= raw_end:
        return ""
    return raw_text[raw_start:raw_end]


def tr_lower(text: str) -> str:
    """Turkish-aware lowercase conversion (İ -> i, I -> ı)."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def tr_upper(text: str) -> str:
    """Turkish-aware uppercase conversion (i -> İ, ı -> I)."""
    return text.replace("i", "İ").replace("ı", "I").upper()


# Abbreviations that must NEVER trigger a paragraph split when appearing at the end of a PDF visual line
NON_TERMINAL_ABBREVS = (
    "Prof.", "Dr.", "Doç.", "Uzm.", "Araş.", "Arş.", "Gör.", "Öğr.", "Yrd.",
    "Av.", "Psk.", "Hem.", "Müh.", "Op.", "Dt.", "Vet.", "Ecz.",
    "T.C.", "No:", "m.", "md.", "vd.", "vb.", "yy.", "bkz.", "A.Ş.", "Ltd.", "Şti.", "Üniv.",
)


def ends_with_non_terminal_abbrev(line: str) -> bool:
    """Return True if a visual line ends with a Turkish title or abbreviation that continues on the next line."""
    stripped = line.rstrip()
    if not stripped:
        return False
    low = tr_lower(stripped)
    for abbr in NON_TERMINAL_ABBREVS:
        if low.endswith(tr_lower(abbr)):
            return True
    # Also handle trailing open parenthesis or hyphenated split
    if stripped.endswith(("(", "[", "-", "–", "—", "/")):
        return True
    return False


RE_MULTI_SPACE = re.compile(r"[ \t]{2,}")


def collapse_whitespace(text: str) -> str:
    """Collapse redundant horizontal whitespace inside reconstructed PDF lines."""
    return RE_MULTI_SPACE.sub(" ", text).strip()
