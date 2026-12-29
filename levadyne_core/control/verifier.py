"""Deterministic Control Layer 2: Post-Masking Verification Gate & Cryptographic Audit Manifest.

Re-scans the final rendered masked document with deterministic PII detectors to prove
that ZERO active structured PII (TCKN, VKN, IBAN, Phone, Email, Protocol No) leaked through,
and issues a SHA-256 `VerificationCertificate` for verifiable enterprise compliance.
"""

from __future__ import annotations

import hashlib
from typing import Sequence

from levadyne_core.detectors.deterministic import scan_block_deterministic
from levadyne_core.renderers.exporter import apply_replacements_to_text
from levadyne_core.resolution.entity_graph import build_replacement_map
from levadyne_core.schemas.document import CanonicalDocumentIR, DocumentBlock
from levadyne_core.schemas.entities import EntityCategory, EntityNode
from levadyne_core.schemas.policy import DomainProfileId
from levadyne_core.schemas.report import VerificationCertificate

# High-severity structured PII categories verified at the Post-Masking Gate
_VERIFIED_STRICT_CATEGORIES = {
    EntityCategory.NATIONAL_ID,
    EntityCategory.FINANCIAL_ID,
    EntityCategory.PHONE,
    EntityCategory.EMAIL_WEB,
    EntityCategory.PROTOCOL_CASE_NO,
    EntityCategory.LICENSE_PLATE,
}


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def verify_masked_output(
    doc: CanonicalDocumentIR,
    nodes: Sequence[EntityNode],
    enabled_categories: set[EntityCategory],
    profile_id: DomainProfileId,
    model_used: str,
    label_format: str = "standard",
    policy_guard_blocked_count: int = 0,
    ambiguous_routed_count: int = 0,
    indirect_risk_count: int = 0,
) -> VerificationCertificate:
    """Run deterministic Post-Masking Verification Gate and issue a SHA-256 VerificationCertificate."""
    rep_map = build_replacement_map(nodes, label_format=label_format)
    raw_lines: list[str] = []
    masked_lines: list[str] = []
    residual_leaks: list[str] = []

    strict_active = _VERIFIED_STRICT_CATEGORIES.intersection(enabled_categories)

    for blk in doc.blocks:
        raw_lines.append(blk.canonical_text)
        masked_txt = apply_replacements_to_text(blk.canonical_text, blk.block_id, rep_map)
        masked_lines.append(masked_txt)

        if strict_active:
            probe_blk = DocumentBlock(
                block_id=blk.block_id,
                kind=blk.kind,
                raw_text=masked_txt,
                canonical_text=masked_txt,
                table_coord=blk.table_coord,
            )
            for leak in scan_block_deterministic(probe_blk):
                if leak.category in strict_active:
                    residual_leaks.append(f"[{blk.block_id}] {leak.category.value}: {leak.surface}")

    return VerificationCertificate(
        input_sha256=_sha256_text("\n".join(raw_lines)),
        masked_output_sha256=_sha256_text("\n".join(masked_lines)),
        profile_id=profile_id,
        model_used=model_used,
        verification_passed=(len(residual_leaks) == 0),
        residual_leaks=residual_leaks,
        policy_guard_blocked_count=policy_guard_blocked_count,
        ambiguous_routed_count=ambiguous_routed_count,
        indirect_risk_count=indirect_risk_count,
    )
