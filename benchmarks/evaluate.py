"""Automated Gold-Standard Benchmark Evaluator for LEVADYNE Core v2.

Computes:
- Entity Recall (surface coverage of expected entities)
- Protected Context Preservation Rate (1 - false positive rate on must_not_mask terms)
- Ambiguity Detection Recall (2x same-name collisions routed to Review Queue)
- Indirect Risk Recall (quasi-identifier alerts)
- Latency (seconds)

Can evaluate both `AuditReport` (v2) and legacy `v1` JSON mapping keys for side-by-side comparison.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from levadyne_core.schemas import AuditReport

DATASETS_DIR = Path(__file__).resolve().parent / "datasets"


@dataclass
class BenchmarkMetrics:
    dataset_id: str
    profile_id: str
    expected_entity_count: int
    matched_entity_count: int
    entity_recall: float
    must_not_mask_count: int
    false_positive_violations: list[str] = field(default_factory=list)
    protection_rate: float = 1.0
    missed_entities: list[str] = field(default_factory=list)
    indirect_risk_recall: float = 1.0
    ambiguity_recall: float = 1.0
    elapsed_seconds: float = 0.0

    def summary_line(self) -> str:
        return (
            f"[{self.dataset_id} ({self.profile_id})] "
            f"Recall: {self.entity_recall * 100:.1f}% ({self.matched_entity_count}/{self.expected_entity_count}) | "
            f"Protection: {self.protection_rate * 100:.1f}% (FP: {len(self.false_positive_violations)}) | "
            f"IndirectRisk: {self.indirect_risk_recall * 100:.0f}% | "
            f"Ambiguity: {self.ambiguity_recall * 100:.0f}% | "
            f"Time: {self.elapsed_seconds:.2f}s"
        )


def _norm(s: str) -> str:
    return (
        s.replace("\u02bc", "'")
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("İ", "i")
        .replace("I", "ı")
        .lower()
        .strip()
    )


def load_ground_truth(dataset_id: str) -> dict[str, Any]:
    gt_path = DATASETS_DIR / f"{dataset_id}.ground_truth.json"
    if not gt_path.is_file():
        raise FileNotFoundError(f"Ground truth not found: {gt_path}")
    return json.loads(gt_path.read_text(encoding="utf-8"))


def evaluate_report(dataset_id: str, report: AuditReport) -> BenchmarkMetrics:
    """Evaluate a LEVADYNE Core v2 AuditReport against a Gold Benchmark dataset."""
    gt = load_ground_truth(dataset_id)

    # Collect all active masked surfaces & canonical names
    masked_texts: list[str] = []
    for node in report.entities:
        if not node.is_active:
            continue
        masked_texts.append(_norm(node.canonical_name))
        for m in node.mentions:
            masked_texts.append(_norm(m.exact_text))
            masked_texts.append(_norm(m.root_surface))

    return _score_against_gt(
        gt=gt,
        masked_texts=masked_texts,
        indirect_excerpts=[_norm(r.excerpt) for r in report.indirect_risks],
        ambiguous_texts=[_norm(a.exact_text) for a in report.ambiguous_references],
        elapsed_seconds=report.elapsed_seconds,
    )


def evaluate_v1_mapping_json(dataset_id: str, v1_json_path: Path) -> BenchmarkMetrics:
    """Evaluate a legacy QualiMask v1 `_Esleme_Anahtari.json` against the same Gold Benchmark."""
    gt = load_ground_truth(dataset_id)
    data = json.loads(v1_json_path.read_text(encoding="utf-8"))

    masked_texts: list[str] = []
    for ent in data.get("varliklar", []):
        if ent.get("durum") != "Maskelendi":
            continue
        masked_texts.append(_norm(str(ent.get("orijinal_ad", ""))))
        for occ in ent.get("gecisler", []):
            masked_texts.append(_norm(str(occ.get("metin", ""))))

    return _score_against_gt(
        gt=gt,
        masked_texts=masked_texts,
        indirect_excerpts=[],
        ambiguous_texts=[],
        elapsed_seconds=0.0,
    )


def _score_against_gt(
    gt: dict[str, Any],
    masked_texts: list[str],
    indirect_excerpts: list[str],
    ambiguous_texts: list[str],
    elapsed_seconds: float,
) -> BenchmarkMetrics:
    expected = gt.get("expected_entities", [])
    matched = 0
    missed: list[str] = []

    for exp in expected:
        surfaces = [_norm(s) for s in exp.get("must_contain_surfaces", [exp["canonical_name"]])]
        # Entity counts as matched if all required surfaces appear in at least one masked text
        if all(any(surf in mt for mt in masked_texts) for surf in surfaces):
            matched += 1
        else:
            missed.append(f"{exp['canonical_name']} ({exp['category']})")

    recall = matched / len(expected) if expected else 1.0

    # Check false-positive violations on must_not_mask terms
    must_not = gt.get("must_not_mask", [])
    violations: list[str] = []
    for term in must_not:
        nt = _norm(term)
        # Violation if any masked surface equals or contains the protected term
        if any(nt == mt or (len(nt) >= 4 and nt in mt) for mt in masked_texts):
            violations.append(term)

    protection_rate = (len(must_not) - len(violations)) / len(must_not) if must_not else 1.0

    # Indirect risk recall
    exp_risks = [_norm(k) for k in gt.get("expected_indirect_risk_keywords", [])]
    if exp_risks:
        risk_hits = sum(1 for kw in exp_risks if any(kw in ex for ex in indirect_excerpts))
        indirect_recall = risk_hits / len(exp_risks)
    else:
        indirect_recall = 1.0

    # Ambiguity detection recall
    exp_amb = [_norm(a) for a in gt.get("expected_ambiguous_mentions", [])]
    if exp_amb:
        amb_hits = sum(1 for a in exp_amb if any(a in am for am in ambiguous_texts))
        amb_recall = amb_hits / len(exp_amb)
    else:
        amb_recall = 1.0

    return BenchmarkMetrics(
        dataset_id=gt["dataset_id"],
        profile_id=gt["profile_id"],
        expected_entity_count=len(expected),
        matched_entity_count=matched,
        entity_recall=recall,
        must_not_mask_count=len(must_not),
        false_positive_violations=violations,
        protection_rate=protection_rate,
        missed_entities=missed,
        indirect_risk_recall=indirect_recall,
        ambiguity_recall=amb_recall,
        elapsed_seconds=elapsed_seconds,
    )
