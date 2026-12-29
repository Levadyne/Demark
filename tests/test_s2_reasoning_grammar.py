"""Sprint 2 Unit Tests: Model config loader, compact strict JSON parser, and window builder."""

from levadyne_core.reasoning.adjudicator import _build_windows
from levadyne_core.reasoning.grammar import ADJUDICATION_JSON_SCHEMA, parse_adjudication_json
from levadyne_core.reasoning.runtime import load_model_profile
from levadyne_core.schemas.document import DocumentBlock
from levadyne_core.schemas.entities import EntityCategory, RiskLevel


def test_model_config_loads_all_profiles() -> None:
    for pid in ("workstation_pro", "enterprise_server"):
        cfg = load_model_profile(pid)
        assert cfg.profile_id == pid
        assert cfg.n_ctx >= 4096
        assert cfg.n_threads >= 1


def test_compact_strict_json_parser_handles_entities_collisions_and_risks() -> None:
    raw = """<think>analiz</think>
    {
      "entities": [
        {"text": "mertle", "category": "PERSON", "canonical": "Mert Kaya"},
        {"text": "ESOGÜ", "category": "ORGANIZATION", "canonical": "Eskişehir Osmangazi Üniversitesi"}
      ],
      "ambiguous": [
        {"text": "Deniz Hanım", "candidates": ["Deniz Yalçın", "Deniz Yılmaz"]},
        {"text": "KVKK", "candidates": ["KVKK"]}
      ],
      "indirect_risks": [
        {
          "excerpt": "iki çocuklu, Hacettepe mezunu, ESOGÜ'de çalışan kadın psikiyatrist",
          "risk_level": "HIGH",
          "reason": "Dolaylı kimlik ifşası"
        }
      ]
    }"""
    res = parse_adjudication_json(raw)
    assert len(res.verified_entities) == 2
    assert res.verified_entities[0].category == EntityCategory.PERSON
    assert res.verified_entities[0].canonical_name == "Mert Kaya"
    assert res.verified_entities[1].canonical_name == "Eskişehir Osmangazi Üniversitesi"
    # Single-candidate noise ('KVKK') is automatically filtered out; real 2x collision kept!
    assert len(res.ambiguous_references) == 1
    assert res.ambiguous_references[0].exact_text == "Deniz Hanım"
    assert res.indirect_pii_risks[0].risk_level == RiskLevel.HIGH
    assert "entities" in ADJUDICATION_JSON_SCHEMA["properties"]


def test_window_builder_respects_max_chars() -> None:
    blocks = [
        DocumentBlock(block_id=f"p{i:04d}", raw_text="A" * 500, canonical_text="A" * 500)
        for i in range(6)
    ]
    windows = _build_windows(blocks, max_chars=1200)
    assert len(windows) == 3
    assert all(len(w) == 2 for w in windows)
