"""P0 Regression Tests: Prompt-GBNF Alignment, Policy-as-Code Toggles, Sliding-Window NER, PDF Redaction & Verifier."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from levadyne_core.control.policy_guard import enforce_policy_guard
from levadyne_core.control.verifier import verify_masked_output
from levadyne_core.detectors.encoder_ner import BerturkOnnxEncoder
from levadyne_core.ingestion.loader import load_document
from levadyne_core.ingestion.unicode_norm import canonical_span_to_raw, canonicalize_text
from levadyne_core.policies.loader import load_policy
from levadyne_core.reasoning.adjudicator import build_system_prompt
from levadyne_core.renderers.pdf_redactor import export_redacted_pdf, verify_redacted_pdf_leaks
from levadyne_core.schemas.document import CanonicalDocumentIR, DocumentBlock
from levadyne_core.schemas.entities import EntityCategory, EntityNode, TextSpan, VerifiedEntity
from levadyne_core.schemas.policy import DomainProfileId


def test_system_prompt_matches_compact_gbnf_schema_and_respects_policy_toggles() -> None:
    policy = load_policy(DomainProfileId.ACADEMIC)

    prompt_default = build_system_prompt(policy)
    # Strictly aligned with COMPACT_ADJUDICATION_SCHEMA keys
    assert '"entities"' in prompt_default
    assert '"ambiguous"' in prompt_default
    assert '"indirect_risks"' in prompt_default
    # Zero stale v1/verbose schema field names
    assert "rejected_candidates" not in prompt_default
    assert "indirect_pii_risks" not in prompt_default
    assert "exact_text" not in prompt_default
    # Default YAML protection rules are included
    assert "Psikometrik Ölçekler ve APA Atıfları" in prompt_default

    # Disabling a specific protection rule removes it from the prompt
    prompt_no_apa = build_system_prompt(
        policy,
        enabled_protection_rules={"academic_titles_and_honorifics"},
    )
    assert "Psikometrik Ölçekler ve APA Atıfları" not in prompt_no_apa
    assert "Unvan ve Sosyolojik Hitaplar" in prompt_no_apa


def test_policy_guard_honors_enabled_protection_rules_toggles() -> None:
    text = "Maslach ve Jackson (1981) çalışması ile Prof. Dr. Ahmet Yılmaz incelendi."
    doc = CanonicalDocumentIR(
        doc_id="p0_guard",
        filename="p0_guard.txt",
        source_format=".txt",
        blocks=[DocumentBlock(block_id="p0000", raw_text=text, canonical_text=text)],
    )
    maslach = VerifiedEntity(
        exact_text="Maslach",
        root_surface="Maslach",
        category=EntityCategory.PERSON,
        canonical_name="Maslach",
        span=TextSpan(block_id="p0000", start=0, end=7),
    )

    # With APA rule enabled -> blocked
    kept_on, rej_on = enforce_policy_guard(
        doc,
        [maslach],
        DomainProfileId.ACADEMIC,
        enabled_protection_rules={"apa_citations_and_scales"},
    )
    assert len(kept_on) == 0
    assert len(rej_on) == 1
    assert rej_on[0].reason == "POLICY_GUARD:APA_CITATION"

    # With APA rule explicitly disabled -> kept
    kept_off, rej_off = enforce_policy_guard(
        doc,
        [maslach],
        DomainProfileId.ACADEMIC,
        enabled_protection_rules=set(),
    )
    assert len(kept_off) == 1
    assert len(rej_off) == 0


def test_encoder_sliding_window_detects_entities_beyond_512_tokens() -> None:
    encoder = BerturkOnnxEncoder(max_seq_len=64, stride=16)
    filler = "Bu metin normal bir klinik gözlem cümlesi olup herhangi bir özel ad içermemektedir. " * 12
    tail = "Son bölümde Dr. Kemal Arslan ve Zeynep Kara Eskişehir Osmangazi Üniversitesi hastanesinde görüştü."
    full_text = filler + tail

    blk = DocumentBlock(block_id="p0000", raw_text=full_text, canonical_text=full_text)
    cands = encoder.detect_block(blk)
    surfaces = " | ".join(c.surface for c in cands)
    assert "Kemal Arslan" in surfaces
    assert "Zeynep Kara" in surfaces


def test_pdf_redaction_scrubs_modifier_apostrophe_and_verifies_zero_leaks(tmp_path: Path) -> None:
    # Create a real PDF containing U+02BC modifier apostrophe (which Layer 0 normalizes to ')
    src_pdf = tmp_path / "u02bc_test.pdf"
    pdf = fitz.open()
    page = pdf.new_page()
    raw_line = "Katılımcı Mert Kaya\u02bcyla 0532 418 72 94 üzerinden görüşüldü."
    page.insert_htmlbox(fitz.Rect(40, 40, 555, 200), f"<p style='font-family: Arial; font-size: 12pt;'>{raw_line}</p>")
    pdf.save(str(src_pdf))
    pdf.close()

    doc = load_document(src_pdf)
    blk = doc.blocks[0]
    assert "Mert Kaya'yla" in blk.canonical_text

    # Verify offset_map maps canonical span back to raw U+02BC slice
    start = blk.canonical_text.index("Mert Kaya'yla")
    end = start + len("Mert Kaya'yla")
    raw_slice = canonical_span_to_raw(blk.raw_text, blk.offset_map, start, end)
    assert "\u02bc" in raw_slice

    nodes = [
        EntityNode(
            entity_id="person_1",
            category=EntityCategory.PERSON,
            canonical_name="Mert Kaya",
            sequential_index=1,
            mentions=[
                VerifiedEntity(
                    exact_text="Mert Kaya'yla",
                    root_surface="Mert Kaya",
                    category=EntityCategory.PERSON,
                    canonical_name="Mert Kaya",
                    span=TextSpan(block_id=blk.block_id, start=start, end=end),
                )
            ],
        )
    ]

    out_pdf = tmp_path / "u02bc_test_Redakte.pdf"
    export_redacted_pdf(src_pdf, doc, nodes, out_pdf)
    assert out_pdf.is_file()

    leaks = verify_redacted_pdf_leaks(out_pdf, ["Mert Kaya\u02bcyla", "Mert Kaya"])
    assert leaks == [], f"PDF redaction leaked sensitive text: {leaks}"


def test_verifier_checks_protocol_and_plate_and_respects_label_format() -> None:
    text = "Dosya No: 2026/318 E. ve 34 ABC 1234 plakalı araç."
    norm = canonicalize_text(text)
    doc = CanonicalDocumentIR(
        doc_id="ver_test",
        filename="ver_test.txt",
        source_format=".txt",
        blocks=[DocumentBlock(block_id="p0000", raw_text=text, canonical_text=norm.canonical_text)],
    )

    # Unmasked protocol & plate MUST be caught as residual leaks when enabled
    cert_fail = verify_masked_output(
        doc=doc,
        nodes=[],
        enabled_categories={EntityCategory.PROTOCOL_CASE_NO, EntityCategory.LICENSE_PLATE},
        profile_id=DomainProfileId.LEGAL,
        model_used="test",
    )
    assert cert_fail.verification_passed is False
    assert any("PROTOCOL_CASE_NO" in leak for leak in cert_fail.residual_leaks)
    assert any("LICENSE_PLATE" in leak for leak in cert_fail.residual_leaks)

    # Masked with different label formats produces distinct output SHA-256 hashes
    p_start = text.index("2026/318 E.")
    pl_start = text.index("34 ABC 1234")
    nodes = [
        EntityNode(
            entity_id="proto_1",
            category=EntityCategory.PROTOCOL_CASE_NO,
            canonical_name="2026/318 E.",
            sequential_index=1,
            mentions=[
                VerifiedEntity(
                    exact_text="2026/318 E.",
                    root_surface="2026/318 E.",
                    category=EntityCategory.PROTOCOL_CASE_NO,
                    span=TextSpan(block_id="p0000", start=p_start, end=p_start + len("2026/318 E.")),
                )
            ],
        ),
        EntityNode(
            entity_id="plate_1",
            category=EntityCategory.LICENSE_PLATE,
            canonical_name="34 ABC 1234",
            sequential_index=1,
            mentions=[
                VerifiedEntity(
                    exact_text="34 ABC 1234",
                    root_surface="34 ABC 1234",
                    category=EntityCategory.LICENSE_PLATE,
                    span=TextSpan(block_id="p0000", start=pl_start, end=pl_start + len("34 ABC 1234")),
                )
            ],
        ),
    ]
    cert_std = verify_masked_output(
        doc=doc,
        nodes=nodes,
        enabled_categories={EntityCategory.PROTOCOL_CASE_NO, EntityCategory.LICENSE_PLATE},
        profile_id=DomainProfileId.LEGAL,
        model_used="test",
        label_format="standard",
    )
    cert_llm = verify_masked_output(
        doc=doc,
        nodes=nodes,
        enabled_categories={EntityCategory.PROTOCOL_CASE_NO, EntityCategory.LICENSE_PLATE},
        profile_id=DomainProfileId.LEGAL,
        model_used="test",
        label_format="llm",
    )
    assert cert_std.verification_passed is True
    assert cert_llm.verification_passed is True
    assert cert_std.masked_output_sha256 != cert_llm.masked_output_sha256
