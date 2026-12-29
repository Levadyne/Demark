"""Sprint 0 verification tests: Pydantic v2 schemas, Gold Benchmark datasets, and v1 baseline scoring."""

from pathlib import Path

from benchmarks.evaluate import DATASETS_DIR, evaluate_report, evaluate_v1_mapping_json, load_ground_truth
from levadyne_core.schemas import (
    AdjudicationResponse,
    AuditReport,
    CanonicalDocumentIR,
    DocumentBlock,
    DomainProfileId,
    EntityCategory,
    EntityNode,
    IndirectRiskFlag,
    RiskLevel,
    VerifiedEntity,
)


def test_pydantic_core_schemas_roundtrip() -> None:
    doc = CanonicalDocumentIR(
        doc_id="test_01",
        filename="test.pdf",
        source_format=".pdf",
        blocks=[
            DocumentBlock(
                block_id="p0000",
                raw_text="Mert Kayaʼyla görüştük.",
                canonical_text="Mert Kaya'yla görüştük.",
            )
        ],
    )
    assert doc.get_block("p0000") is not None
    assert doc.get_block("p0000").text == "Mert Kaya'yla görüştük."

    adj = AdjudicationResponse(
        verified_entities=[
            VerifiedEntity(
                exact_text="Mert Kaya'yla",
                root_surface="Mert Kaya",
                category=EntityCategory.PERSON,
                canonical_name="Mert Kaya",
                confidence=0.98,
            )
        ],
        indirect_pii_risks=[
            IndirectRiskFlag(
                risk_id="risk_1",
                block_id="p0000",
                excerpt="iki çocuklu, Hacettepe mezunu, ESOGÜ'de çalışan",
                risk_level=RiskLevel.HIGH,
                rationale="Quasi-identifier combination",
            )
        ],
    )
    dumped = adj.model_dump_json()
    reloaded = AdjudicationResponse.model_validate_json(dumped)
    assert len(reloaded.verified_entities) == 1
    assert reloaded.indirect_pii_risks[0].risk_level == RiskLevel.HIGH


def test_all_three_gold_benchmark_datasets_exist_and_validate() -> None:
    for ds_id in ("academic_stress_6p", "healthcare_epicrisis", "legal_litigation"):
        gt = load_ground_truth(ds_id)
        doc_path = DATASETS_DIR / gt["document_file"]
        assert doc_path.is_file(), f"Missing benchmark document: {doc_path}"
        assert len(gt["expected_entities"]) >= 10
        assert len(gt["must_not_mask"]) >= 5


def test_evaluator_scores_v2_report_accurately() -> None:
    report = AuditReport(
        document_name="legal_litigation.txt",
        profile_id=DomainProfileId.LEGAL,
        model_used="test-runtime",
        entities=[
            EntityNode(
                entity_id="ent_1",
                category=EntityCategory.PERSON,
                canonical_name="Mehmet Özdemir",
                sequential_index=1,
                mentions=[
                    VerifiedEntity(
                        exact_text="Mehmet Özdemir",
                        root_surface="Mehmet Özdemir",
                        category=EntityCategory.PERSON,
                    )
                ],
            )
        ],
    )
    metrics = evaluate_report("legal_litigation", report)
    assert metrics.matched_entity_count == 1
    assert metrics.protection_rate == 1.0
