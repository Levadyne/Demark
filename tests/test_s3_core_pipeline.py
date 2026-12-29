"""Sprint 3 Exit-Gate Tests: Entity Graph (2x collision), Span Aligner, Policy Guard, Post-Masking Verifier, Unmask & AES-256."""

from pathlib import Path

from benchmarks.evaluate import DATASETS_DIR
from levadyne_core.control.policy_guard import enforce_policy_guard
from levadyne_core.control.verifier import verify_masked_output
from levadyne_core.pipeline import LevadynePipeline
from levadyne_core.policies.loader import list_all_policies, load_policy, resolve_enabled_categories
from levadyne_core.renderers.exporter import (
    apply_replacements_to_text,
    build_mapping_key,
    decrypt_mapping_key,
    encrypt_mapping_key,
    export_package,
    unmask_text,
)
from levadyne_core.resolution.entity_graph import build_entity_graph, build_replacement_map
from levadyne_core.resolution.span_aligner import (
    align_verified_entities_to_document,
    resolve_overlapping_entities,
    split_turkish_suffix,
)
from levadyne_core.schemas.document import CanonicalDocumentIR, DocumentBlock
from levadyne_core.schemas.entities import AdjudicationResponse, EntityCategory, TextSpan, VerifiedEntity
from levadyne_core.schemas.policy import DomainProfileId, RuntimePolicyOverride


class _MockReasoningRuntime:
    """Deterministic test double verifying single-channel pipeline without launching llama-server."""

    def __init__(self, response: AdjudicationResponse | None = None) -> None:
        self._response = response or AdjudicationResponse()

    @property
    def model_name(self) -> str:
        return "mock-reasoning-runtime"

    def adjudicate_window(self, system_prompt: str, user_prompt: str) -> AdjudicationResponse:
        return self._response

    def close(self) -> None:
        pass


def test_all_four_domain_policies_load_and_override() -> None:
    policies = list_all_policies()
    assert len(policies) == 4
    ids = [p.profile_id for p in policies]
    assert ids == [
        DomainProfileId.ACADEMIC,
        DomainProfileId.LEGAL,
        DomainProfileId.HEALTHCARE,
        DomainProfileId.CORPORATE,
    ]
    legal_pol = load_policy(DomainProfileId.LEGAL)
    override = RuntimePolicyOverride(
        profile_id=DomainProfileId.LEGAL,
        enabled_categories=[EntityCategory.PERSON, EntityCategory.NATIONAL_ID],
    )
    cats = resolve_enabled_categories(legal_pol, override)
    assert cats == {EntityCategory.PERSON, EntityCategory.NATIONAL_ID}


def test_turkish_suffix_and_colloquial_mertle_splitting() -> None:
    assert split_turkish_suffix("Mert Kaya'yla", "Mert Kaya") == ("Mert Kaya", "'", "yla")
    assert split_turkish_suffix("ESOGÜ'ye", "ESOGÜ") == ("ESOGÜ", "'", "ye")
    assert split_turkish_suffix("mertle", "Mert") == ("mert", "'", "le")


def test_deterministic_policy_guard_blocks_apa_icd_and_statutes() -> None:
    doc = CanonicalDocumentIR(
        doc_id="guard_test",
        filename="guard.txt",
        source_format=".txt",
        blocks=[
            DocumentBlock(
                block_id="p0000",
                raw_text="Beck Depresyon Ölçeği (Beck vd., 1961) ve KVKK kapsamında Selin Karahan incelendi.",
                canonical_text="Beck Depresyon Ölçeği (Beck vd., 1961) ve KVKK kapsamında Selin Karahan incelendi.",
            ),
        ],
    )
    noisy_entities = [
        VerifiedEntity(exact_text="Beck", root_surface="Beck", category=EntityCategory.PERSON, span=TextSpan(block_id="p0000", start=23, end=27)),
        VerifiedEntity(exact_text="KVKK", root_surface="KVKK", category=EntityCategory.ORGANIZATION, span=TextSpan(block_id="p0000", start=42, end=46)),
        VerifiedEntity(exact_text="Selin Karahan", root_surface="Selin Karahan", category=EntityCategory.PERSON, span=TextSpan(block_id="p0000", start=58, end=71)),
    ]
    kept, rejected = enforce_policy_guard(doc, noisy_entities, DomainProfileId.ACADEMIC)
    assert [k.exact_text for k in kept] == ["Selin Karahan"]
    assert {r.exact_text for r in rejected} == {"Beck", "KVKK"}


def test_post_masking_verifier_detects_residual_leak_fail_closed() -> None:
    doc = CanonicalDocumentIR(
        doc_id="leak_test",
        filename="leak.txt",
        source_format=".txt",
        blocks=[
            DocumentBlock(
                block_id="p0000",
                raw_text="İletişim: ali@example.com, TCKN: 12345678901",
                canonical_text="İletişim: ali@example.com, TCKN: 12345678901",
            )
        ],
    )
    # Pass empty nodes -> deliberate leak -> verifier MUST fail closed!
    cert = verify_masked_output(
        doc=doc,
        nodes=[],
        enabled_categories={EntityCategory.EMAIL_WEB, EntityCategory.NATIONAL_ID},
        profile_id=DomainProfileId.CORPORATE,
        model_used="test",
    )
    assert cert.verification_passed is False
    assert len(cert.residual_leaks) >= 1
    assert len(cert.input_sha256) == 64


def test_conflict_aware_entity_graph_detects_2x_same_first_name_collision() -> None:
    doc = CanonicalDocumentIR(
        doc_id="collision_test",
        filename="collision.txt",
        source_format=".txt",
        blocks=[
            DocumentBlock(
                block_id="p0000",
                raw_text="Uzm. Dr. Deniz Yalçın ve Başhemşire Deniz Yılmaz servisteydi.",
                canonical_text="Uzm. Dr. Deniz Yalçın ve Başhemşire Deniz Yılmaz servisteydi.",
            ),
            DocumentBlock(
                block_id="p0001",
                raw_text="Daha sonra Deniz Hanım raporunu sundu. ESOGÜ yönetimi onayladı.",
                canonical_text="Daha sonra Deniz Hanım raporunu sundu. ESOGÜ yönetimi onayladı.",
            ),
            DocumentBlock(
                block_id="p0002",
                raw_text="Eskişehir Osmangazi Üniversitesi kararını iletti.",
                canonical_text="Eskişehir Osmangazi Üniversitesi kararını iletti.",
            ),
        ],
    )

    llm_ents = [
        VerifiedEntity(exact_text="Deniz Yalçın", root_surface="Deniz Yalçın", category=EntityCategory.PERSON, canonical_name="Deniz Yalçın"),
        VerifiedEntity(exact_text="Deniz Yılmaz", root_surface="Deniz Yılmaz", category=EntityCategory.PERSON, canonical_name="Deniz Yılmaz"),
        VerifiedEntity(exact_text="Deniz", root_surface="Deniz", category=EntityCategory.PERSON, canonical_name="Deniz"),
        VerifiedEntity(exact_text="ESOGÜ", root_surface="ESOGÜ", category=EntityCategory.ORGANIZATION, canonical_name="Eskişehir Osmangazi Üniversitesi"),
        VerifiedEntity(exact_text="Eskişehir Osmangazi Üniversitesi", root_surface="Eskişehir Osmangazi Üniversitesi", category=EntityCategory.ORGANIZATION, canonical_name="Eskişehir Osmangazi Üniversitesi"),
    ]
    aligned = align_verified_entities_to_document(doc, llm_ents)
    clean = resolve_overlapping_entities(aligned)
    nodes, ambiguous = build_entity_graph(doc, clean)

    person_nodes = [n for n in nodes if n.category == EntityCategory.PERSON]
    assert len(person_nodes) == 2
    assert {n.canonical_name for n in person_nodes} == {"Deniz Yalçın", "Deniz Yılmaz"}
    assert len(ambiguous) == 1
    assert set(ambiguous[0].candidate_names) == {"Deniz Yalçın", "Deniz Yılmaz"}

    org_nodes = [n for n in nodes if n.category == EntityCategory.ORGANIZATION]
    assert len(org_nodes) == 1
    assert org_nodes[0].canonical_name == "Eskişehir Osmangazi Üniversitesi"
    assert "ESOGÜ" in org_nodes[0].abbreviations


def test_single_channel_pipeline_verifies_zero_leaks_and_exports_manifest(tmp_path: Path) -> None:
    mock_res = AdjudicationResponse(
        verified_entities=[
            VerifiedEntity(exact_text="Mehmet Özdemir", root_surface="Mehmet Özdemir", category=EntityCategory.PERSON, canonical_name="Mehmet Özdemir"),
            VerifiedEntity(exact_text="Zeynep Kara", root_surface="Zeynep Kara", category=EntityCategory.PERSON, canonical_name="Zeynep Kara"),
            VerifiedEntity(exact_text="Burak Çelik", root_surface="Burak Çelik", category=EntityCategory.PERSON, canonical_name="Burak Çelik"),
            VerifiedEntity(exact_text="Hakan Demir", root_surface="Hakan Demir", category=EntityCategory.PERSON, canonical_name="Hakan Demir"),
            VerifiedEntity(exact_text="Anadolu Lojistik ve Taşımacılık A.Ş.", root_surface="Anadolu Lojistik ve Taşımacılık A.Ş.", category=EntityCategory.ORGANIZATION, canonical_name="Anadolu Lojistik ve Taşımacılık A.Ş."),
            # Inject a deliberate false positive to prove PolicyGuard blocks it deterministically!
            VerifiedEntity(exact_text="KVKK", root_surface="KVKK", category=EntityCategory.ORGANIZATION, canonical_name="KVKK"),
        ]
    )
    pipeline = LevadynePipeline(reasoning_runtime=_MockReasoningRuntime(mock_res))
    override = RuntimePolicyOverride(profile_id=DomainProfileId.LEGAL)
    doc, report = pipeline.process(DATASETS_DIR / "legal_litigation.txt", override=override)

    # Post-Masking Verification Gate MUST pass with 0 deterministic leaks!
    assert report.verification is not None
    assert report.verification.verification_passed is True
    assert report.verification.residual_leaks == []
    assert report.verification.policy_guard_blocked_count >= 1

    rep_map = build_replacement_map(report.entities)
    masked_full = "\n".join(
        apply_replacements_to_text(b.canonical_text, b.block_id, rep_map) for b in doc.blocks
    )
    assert "12345678901" not in masked_full
    assert "zeynep.kara@karahukuk.com.tr" not in masked_full
    assert "KVKK" in masked_full  # Protected by Deterministic PolicyGuard!

    # Reversible unmask() round-trip + AES-256-GCM encryption
    mapping_key = build_mapping_key(report)
    restored = unmask_text(masked_full, mapping_key)
    assert "12345678901" in restored
    assert "Mehmet Özdemir" in restored

    enc = encrypt_mapping_key(mapping_key, "Levadyne-Secret-2026!")
    dec = decrypt_mapping_key(enc, "Levadyne-Secret-2026!")
    assert dec.document_name == mapping_key.document_name

    # Export package now includes Immutable Audit Manifest!
    out_dir = export_package(doc, report, tmp_path, passphrase="Levadyne-Secret-2026!")
    assert (out_dir / "legal_litigation_Maskeli.txt").is_file()
    assert (out_dir / "legal_litigation_Esleme_Anahtari.json").is_file()
    assert (out_dir / "legal_litigation_Denetim_Raporu.md").is_file()
    assert (out_dir / "legal_litigation_Audit_Manifest.json").is_file()


def test_user_preferences_always_mask_never_mask_and_label_formats(tmp_path: Path) -> None:
    sample_file = tmp_path / "pref_test.txt"
    sample_file.write_text(
        "Proje Atlas toplantısında Kerem Aydın ve Maslach ölçeği değerlendirildi.",
        encoding="utf-8",
    )
    mock_res = AdjudicationResponse(
        verified_entities=[
            VerifiedEntity(exact_text="Kerem Aydın", root_surface="Kerem Aydın", category=EntityCategory.PERSON, canonical_name="Kerem Aydın"),
            VerifiedEntity(exact_text="Maslach", root_surface="Maslach", category=EntityCategory.PERSON, canonical_name="Maslach"),
        ]
    )
    pipeline = LevadynePipeline(reasoning_runtime=_MockReasoningRuntime(mock_res))
    override = RuntimePolicyOverride(
        profile_id=DomainProfileId.ACADEMIC,
        label_format="llm",
        always_mask=["Proje Atlas"],
        never_mask=["Maslach"],
    )
    doc, report = pipeline.process(sample_file, override=override)

    canon_names = {n.canonical_name for n in report.entities}
    assert "Proje Atlas" in canon_names
    assert "Kerem Aydın" in canon_names
    assert "Maslach" not in canon_names

    rep_llm = build_replacement_map(report.entities, label_format="llm")
    masked_llm = apply_replacements_to_text(doc.blocks[0].canonical_text, doc.blocks[0].block_id, rep_llm)
    assert "<KISI_1>" in masked_llm
    assert "<KURUM_1>" in masked_llm
    assert "Maslach" in masked_llm

    rep_block = build_replacement_map(report.entities, label_format="block")
    masked_block = apply_replacements_to_text(doc.blocks[0].canonical_text, doc.blocks[0].block_id, rep_block)
    assert "████████" in masked_block
