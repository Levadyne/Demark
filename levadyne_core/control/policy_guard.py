"""Deterministic Control Layer 1: Policy Guard.

Enforces strict domain boundaries over probabilistic model outputs so protected
domain semantics (APA citations, ICD-10 codes, legal statutes, regulatory acronyms)
can NEVER be erroneously masked regardless of which neural model is plugged in.
"""

from __future__ import annotations

import re
from typing import Optional, Sequence

from levadyne_core.ingestion.unicode_norm import tr_lower
from levadyne_core.policies.loader import load_policy, resolve_enabled_protection_rules
from levadyne_core.schemas.document import CanonicalDocumentIR
from levadyne_core.schemas.entities import EntityCategory, RejectedCandidate, VerifiedEntity
from levadyne_core.schemas.policy import DomainProfileId

# Regulatory acronyms (governed by `general_regulations` in corporate, always active unless disabled)
_REGULATORY_PROTECTED_TERMS = {
    "kvkk", "gdpr", "t.c.", "t.c", "tc", "iso 27001", "dsm-5", "dsm-5-tr",
    "icd-10", "icd-11", "spss", "maxqda", "nvivo", "atlas.ti",
}

# Structural document & title abbreviations (governed by `academic_titles_and_honorifics` in academic)
_TITLE_AND_STRUCTURAL_TERMS = {
    "araş.", "araş", "arş.", "gör.", "psk.", "uzm.", "prof.", "doç.", "dr.", "av.",
    "mülakat", "etik kurul", "etik kurulu", "deşifre", "tutanak", "görüşme",
}

# Academic protected citation / scale patterns (APA author-year & well-known scale authors)
_RE_APA_CITATION = re.compile(
    r"(?:\([A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü\-]+(?:\s*(?:,|&|ve)\s*[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü\-]+)*(?:\s+vd\.)?,?\s*(?:19|20)\d{2}[a-z]?\))"
    r"|"
    r"(?:[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü\-]+(?:\s+(?:ve|&)\s+[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü\-]+)?(?:\s+vd\.)?\s*\((?:19|20)\d{2}[a-z]?\))",
    re.UNICODE,
)

# Healthcare protected clinical terms (ICD-10 codes, common lab units & active ingredients)
_RE_ICD_CODE = re.compile(r"\b[A-TV-Z]\d{2}(?:\.\d{1,2})?\b")
_HEALTHCARE_PROTECTED_TERMS = {
    "icd-10", "icd-11", "hba1c", "b12", "mmhg", "sertralin", "trazodon",
    "essitalopram", "fluoksetin", "metformin", "ramipril",
}

# Legal protected statutes vs high-court precedent references (separately toggleable via Policy-as-Code)
_RE_LEGAL_STATUTE_ONLY = re.compile(
    r"\b(?:(?:\d{3,4}\s+sayılı\s+[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü\s]+Kanunu)"
    r"|(?:(?:TBK|TCK|HMK|CMK|İİK|TTK|TMK|KVKK|AYM)\s*(?:m\.|md\.|madde)?\s*\d*))\b",
    re.IGNORECASE | re.UNICODE,
)
_RE_COURT_PRECEDENT = re.compile(
    r"\b(?:(?:Yargıtay|Danıştay|Anayasa\s+Mahkemesi)(?:\s+\d+\.\s*[A-ZÇĞİÖŞÜ][a-zçğıöşü]+\s+Dairesi)?)\b",
    re.IGNORECASE | re.UNICODE,
)


def _find_protected_ranges(
    text: str,
    profile_id: DomainProfileId,
    active_rules: set[str],
) -> list[tuple[int, int, str]]:
    """Return deterministic protected character ranges `(start, end, reason)` for a block."""
    ranges: list[tuple[int, int, str]] = []

    if profile_id == DomainProfileId.ACADEMIC and "apa_citations_and_scales" in active_rules:
        for m in _RE_APA_CITATION.finditer(text):
            ranges.append((m.start(), m.end(), "POLICY_GUARD:APA_CITATION"))

    elif profile_id == DomainProfileId.HEALTHCARE and "icd_diagnosis_codes" in active_rules:
        for m in _RE_ICD_CODE.finditer(text):
            ranges.append((m.start(), m.end(), "POLICY_GUARD:ICD_CODE"))

    elif profile_id == DomainProfileId.LEGAL:
        if "legal_statutes" in active_rules:
            for m in _RE_LEGAL_STATUTE_ONLY.finditer(text):
                ranges.append((m.start(), m.end(), "POLICY_GUARD:LEGAL_STATUTE"))
        if "court_precedents" in active_rules:
            for m in _RE_COURT_PRECEDENT.finditer(text):
                ranges.append((m.start(), m.end(), "POLICY_GUARD:COURT_PRECEDENT"))

    return ranges


def enforce_policy_guard(
    doc: CanonicalDocumentIR,
    entities: Sequence[VerifiedEntity],
    profile_id: DomainProfileId,
    extra_protected_terms: Sequence[str] = (),
    enabled_protection_rules: Optional[set[str]] = None,
) -> tuple[list[VerifiedEntity], list[RejectedCandidate]]:
    """Filter out any entity that violates active deterministic domain protection boundaries."""
    if enabled_protection_rules is None:
        active_rules = resolve_enabled_protection_rules(load_policy(profile_id))
    else:
        active_rules = set(enabled_protection_rules)

    protected_by_block: dict[str, list[tuple[int, int, str]]] = {
        b.block_id: _find_protected_ranges(b.canonical_text, profile_id, active_rules)
        for b in doc.blocks
    }
    user_never_set = {tr_lower(t.strip(" .,;:()[]")) for t in extra_protected_terms if t and t.strip()}

    protect_regulations = (
        profile_id != DomainProfileId.CORPORATE or "general_regulations" in active_rules
    )
    protect_titles = (
        profile_id != DomainProfileId.ACADEMIC or "academic_titles_and_honorifics" in active_rules
    )
    protect_clinical = (
        profile_id == DomainProfileId.HEALTHCARE and "clinical_medications_and_labs" in active_rules
    )

    kept: list[VerifiedEntity] = []
    rejected: list[RejectedCandidate] = []

    for ent in entities:
        norm_root = tr_lower(ent.root_surface.strip(" .,;:()[]"))
        norm_exact = tr_lower(ent.exact_text.strip(" .,;:()[]"))

        # 0. User-configured personal "Asla maskeleme" whitelist
        if user_never_set and (norm_root in user_never_set or norm_exact in user_never_set):
            rejected.append(RejectedCandidate(exact_text=ent.exact_text, reason="POLICY_GUARD:USER_NEVER_MASK"))
            continue

        # 1. Regulatory acronyms
        if protect_regulations and (
            norm_root in _REGULATORY_PROTECTED_TERMS or norm_exact in _REGULATORY_PROTECTED_TERMS
        ):
            rejected.append(RejectedCandidate(exact_text=ent.exact_text, reason="POLICY_GUARD:PROTECTED_TERM"))
            continue

        # 2. Title & structural abbreviations
        if protect_titles and (
            norm_root in _TITLE_AND_STRUCTURAL_TERMS or norm_exact in _TITLE_AND_STRUCTURAL_TERMS
        ):
            rejected.append(RejectedCandidate(exact_text=ent.exact_text, reason="POLICY_GUARD:PROTECTED_TITLE"))
            continue

        # 3. Healthcare protected clinical tokens
        if protect_clinical and (
            norm_root in _HEALTHCARE_PROTECTED_TERMS or norm_exact in _HEALTHCARE_PROTECTED_TERMS
        ):
            rejected.append(RejectedCandidate(exact_text=ent.exact_text, reason="POLICY_GUARD:CLINICAL_TERM"))
            continue

        # 4. Span overlap with deterministic protected ranges (APA citation, ICD code, legal statute/precedent)
        if ent.span is not None and ent.category in (
            EntityCategory.PERSON,
            EntityCategory.ORGANIZATION,
            EntityCategory.PROTOCOL_CASE_NO,
        ):
            p_ranges = protected_by_block.get(ent.span.block_id, [])
            violation_reason: str | None = None
            for ps, pe, reason in p_ranges:
                if not (ent.span.end <= ps or ent.span.start >= pe):
                    violation_reason = reason
                    break
            if violation_reason is not None:
                rejected.append(RejectedCandidate(exact_text=ent.exact_text, reason=violation_reason))
                continue

        kept.append(ent)

    return kept, rejected
