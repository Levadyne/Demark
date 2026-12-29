"""Layer 3B: Deterministic Span Aligner & Longest-Match NMS for LEVADYNE Core v2.

Maps Layer 2 (Model B) text strings and Layer 1 candidates onto exact character offsets
inside `CanonicalDocumentIR`, preserving Turkish suffixes (`[Kişi 1]'in`, `[Kişi 3]'le`)
and eliminating overlapping spans via deterministic Non-Maximum Suppression.
"""

from __future__ import annotations

import re
from typing import Sequence

from levadyne_core.ingestion.unicode_norm import tr_lower
from levadyne_core.schemas.document import CanonicalDocumentIR, DocumentBlock
from levadyne_core.schemas.entities import (
    CandidateMention,
    EntityCategory,
    TextSpan,
    VerifiedEntity,
)

# Priority order when two spans have identical character length
CATEGORY_PRIORITY: dict[EntityCategory, int] = {
    EntityCategory.EMAIL_WEB: 100,
    EntityCategory.PHONE: 95,
    EntityCategory.NATIONAL_ID: 92,
    EntityCategory.FINANCIAL_ID: 90,
    EntityCategory.PROTOCOL_CASE_NO: 88,
    EntityCategory.DATE_TIME: 85,
    EntityCategory.LICENSE_PLATE: 82,
    EntityCategory.ADDRESS: 80,
    EntityCategory.ORGANIZATION: 78,
    EntityCategory.PERSON: 75,
    EntityCategory.LOCATION: 70,
    EntityCategory.MONETARY_AMOUNT: 65,
}

# Turkish colloquial attached suffixes on lowercase names (e.g. "mertle" -> stem "mert", suffix "le")
_COLLOQUIAL_SUFFIXES = ("yla", "yle", "la", "le", "in", "ın", "un", "ün", "nin", "nın", "nun", "nün", "da", "de", "ta", "te", "dan", "den", "tan", "ten", "a", "e", "ya", "ye")


def split_turkish_suffix(surface: str, root_hint: str = "") -> tuple[str, str, str]:
    """Split a surface form into `(stem, apostrophe, suffix)`.

    Examples:
    - "Mert Kaya'yla" -> ("Mert Kaya", "'", "yla")
    - "ESOGÜ'ye"      -> ("ESOGÜ", "'", "ye")
    - "mertle" (root_hint="Mert") -> ("mert", "'", "le")
    - "Deniz Yılmaz"  -> ("Deniz Yılmaz", "", "")
    """
    if "'" in surface:
        idx = surface.rfind("'")
        stem = surface[:idx]
        suf = surface[idx + 1 :]
        if stem and suf and suf.isalpha():
            return stem, "'", suf

    # Handle colloquial attached suffix without apostrophe (e.g. "mertle" with root "Mert")
    if root_hint:
        s_low = tr_lower(surface)
        r_low = tr_lower(root_hint.split()[0])
        if len(s_low) > len(r_low) and s_low.startswith(r_low):
            tail = surface[len(r_low) :]
            if tr_lower(tail) in _COLLOQUIAL_SUFFIXES:
                return surface[: len(r_low)], "'", tail

    return surface, "", ""


def align_verified_entities_to_document(
    doc: CanonicalDocumentIR,
    verified_entities: Sequence[VerifiedEntity],
) -> list[VerifiedEntity]:
    """Align Model B `VerifiedEntity` objects lacking explicit `span` to all exact occurrences in `doc`."""
    aligned: list[VerifiedEntity] = []
    seen_keys: set[tuple[str, int, int, EntityCategory]] = set()

    for ve in verified_entities:
        if ve.span is not None:
            key = (ve.span.block_id, ve.span.start, ve.span.end, ve.category)
            if key not in seen_keys:
                seen_keys.add(key)
                stem, apo, suf = split_turkish_suffix(ve.exact_text, ve.root_surface)
                aligned.append(ve.model_copy(update={"root_surface": stem, "apostrophe": apo, "suffix": suf}))
            continue

        needle = ve.exact_text.strip()
        if not needle or len(needle) < 2:
            continue

        # Build regex matching exact surface + optional Turkish apostrophe suffix if not already present
        escaped = re.escape(needle)
        if "'" in needle:
            pattern = re.compile(rf"(?<!\w){escaped}(?!\w)", re.UNICODE)
        else:
            pattern = re.compile(rf"(?<!\w){escaped}(?:'[A-Za-zÇĞİÖŞÜçğıöşü]+)?(?!\w)", re.UNICODE)

        for blk in doc.blocks:
            for m in pattern.finditer(blk.canonical_text):
                s, e = m.start(), m.end()
                matched_surf = m.group(0)
                key = (blk.block_id, s, e, ve.category)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                stem, apo, suf = split_turkish_suffix(matched_surf, ve.root_surface or ve.canonical_name or "")
                aligned.append(
                    VerifiedEntity(
                        exact_text=matched_surf,
                        root_surface=stem,
                        category=ve.category,
                        canonical_id=ve.canonical_id,
                        canonical_name=ve.canonical_name or stem,
                        confidence=ve.confidence,
                        rationale=ve.rationale,
                        span=TextSpan(block_id=blk.block_id, start=s, end=e),
                        suffix=suf,
                        apostrophe=apo,
                    )
                )

    return aligned


def candidates_to_verified(candidates: Sequence[CandidateMention]) -> list[VerifiedEntity]:
    """Convert Layer 1 `CandidateMention` items into `VerifiedEntity` objects."""
    out: list[VerifiedEntity] = []
    for c in candidates:
        stem, apo, suf = split_turkish_suffix(c.surface)
        out.append(
            VerifiedEntity(
                exact_text=c.surface,
                root_surface=stem,
                category=c.category,
                canonical_name=stem,
                confidence=c.confidence,
                rationale=c.source,
                span=c.span,
                suffix=suf,
                apostrophe=apo,
            )
        )
    return out


def resolve_overlapping_entities(entities: Sequence[VerifiedEntity]) -> list[VerifiedEntity]:
    """Longest-Match Non-Maximum Suppression (NMS) per block.

    Guarantees:
    - Zero overlapping character intervals `[start, end)` within any block.
    - Longer spans strictly suppress shorter sub-spans (e.g., full hospital name > city name).
    - Equal-length ties resolved by CATEGORY_PRIORITY then confidence.
    """
    by_block: dict[str, list[VerifiedEntity]] = {}
    for ent in entities:
        if ent.span is None or ent.span.length <= 0:
            continue
        by_block.setdefault(ent.span.block_id, []).append(ent)

    accepted_all: list[VerifiedEntity] = []
    for bid, block_ents in by_block.items():
        ranked = sorted(
            block_ents,
            key=lambda e: (
                -(e.span.end - e.span.start),  # type: ignore[union-attr]
                -CATEGORY_PRIORITY.get(e.category, 0),
                -e.confidence,
                e.span.start,  # type: ignore[union-attr]
            ),
        )
        accepted_blk: list[VerifiedEntity] = []
        for cand in ranked:
            assert cand.span is not None
            cs, ce = cand.span.start, cand.span.end
            overlaps = any(
                not (ce <= acc.span.start or cs >= acc.span.end)  # type: ignore[union-attr]
                for acc in accepted_blk
            )
            if not overlaps:
                accepted_blk.append(cand)
        accepted_blk.sort(key=lambda e: e.span.start)  # type: ignore[union-attr]
        accepted_all.extend(accepted_blk)

    return accepted_all
