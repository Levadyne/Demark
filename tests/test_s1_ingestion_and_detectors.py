"""Sprint 1 Exit-Gate Tests: Layer 0 Ingestion (PyMuPDF/DOCX/TXT + Unicode) & Layer 1 Detectors."""

from pathlib import Path

from benchmarks.evaluate import DATASETS_DIR, load_ground_truth
from levadyne_core.detectors.deterministic import scan_document_deterministic
from levadyne_core.detectors.encoder_ner import BerturkOnnxEncoder
from levadyne_core.ingestion.loader import load_document
from levadyne_core.ingestion.unicode_norm import canonicalize_text
from levadyne_core.schemas.entities import EntityCategory

DET_CATEGORIES = {
    EntityCategory.NATIONAL_ID,
    EntityCategory.FINANCIAL_ID,
    EntityCategory.PHONE,
    EntityCategory.EMAIL_WEB,
    EntityCategory.DATE_TIME,
    EntityCategory.PROTOCOL_CASE_NO,
    EntityCategory.LICENSE_PLATE,
}


def test_unicode_canonicalizer_fixes_u02bc_and_pua_glyphs() -> None:
    raw = "Mert Kaya\u02bcyla g\u00f6r\u00fc\u015ft\u00fck \ue081Karar No\ue092 2026/114, \ue09d90 \ue081544\ue082 819\ue08833\ue08805\ue082."
    res = canonicalize_text(raw)
    assert "\u02bc" not in res.canonical_text
    assert all(not (0xE000 <= ord(c) <= 0xF8FF) for c in res.canonical_text)
    assert "Mert Kaya'yla" in res.canonical_text
    assert "+90 (544) 819-33-05" in res.canonical_text
    assert res.stats["apostrophes_normalized"] == 1
    assert res.stats["pua_glyphs_fixed"] >= 6


def test_academic_stress_6p_zero_pua_and_100pct_deterministic_recall() -> None:
    doc = load_document(DATASETS_DIR / "academic_stress_6p.txt")
    assert doc.normalization_stats["apostrophes_normalized"] > 0
    assert doc.normalization_stats["pua_glyphs_fixed"] > 0

    # Zero remaining PUA or U+02BC characters across entire document
    for blk in doc.blocks:
        assert "\u02bc" not in blk.canonical_text
        assert all(not (0xE000 <= ord(c) <= 0xF8FF) for c in blk.canonical_text)

    det_mentions = scan_document_deterministic(doc)
    det_surfaces = [m.surface.lower() for m in det_mentions]

    gt = load_ground_truth("academic_stress_6p")
    expected_det = [e for e in gt["expected_entities"] if EntityCategory(e["category"]) in DET_CATEGORIES]
    missed = []
    for exp in expected_det:
        req = exp["must_contain_surfaces"][0].lower()
        if not any(req in s for s in det_surfaces):
            missed.append(f"{exp['canonical_name']} ({exp['category']})")

    assert not missed, f"Missed deterministic PII in academic_stress_6p: {missed}"


def test_healthcare_and_legal_benchmarks_100pct_deterministic_recall() -> None:
    for ds_id in ("healthcare_epicrisis", "legal_litigation"):
        gt = load_ground_truth(ds_id)
        doc = load_document(DATASETS_DIR / gt["document_file"])
        det_mentions = scan_document_deterministic(doc)
        det_surfaces = [m.surface.lower() for m in det_mentions]

        expected_det = [e for e in gt["expected_entities"] if EntityCategory(e["category"]) in DET_CATEGORIES]
        missed = []
        for exp in expected_det:
            req = exp["must_contain_surfaces"][0].lower()
            if not any(req in s for s in det_surfaces):
                missed.append(f"{exp['canonical_name']} ({exp['category']})")

        assert not missed, f"Missed deterministic PII in {ds_id}: {missed}"


def test_pymupdf_pdf_ingestion_preserves_titles_and_tables() -> None:
    sample_pdf = DATASETS_DIR / "sample_multicenter_focus_group.pdf"
    assert sample_pdf.is_file(), f"Missing PDF fixture: {sample_pdf}"
    doc = load_document(sample_pdf)
    assert doc.source_format == ".pdf"
    assert doc.page_count >= 1
    assert len(doc.blocks) > 10
    full_text = "\n".join(b.canonical_text for b in doc.blocks)
    assert "Prof. Dr. Cihan Alptekin" in full_text
    assert "Doç. Dr. Nehir Çakır" in full_text


def test_model_a_berturk_onnx_encoder_runs_cleanly() -> None:
    encoder = BerturkOnnxEncoder()
    doc = load_document(DATASETS_DIR / "healthcare_epicrisis.txt")
    cands = encoder.detect_document(doc)
    assert len(cands) >= 5
    surfaces = " | ".join(c.surface for c in cands)
    assert "Kemal Arslan" in surfaces
    assert "Deniz Yalçın" in surfaces
