"""Sprint 5: Automated Multi-Model Comparative Benchmark Runner for LEVADYNE Research Notes.

Evaluates multiple reasoning model profiles (e.g. `fast`, `workstation_pro` [Qwen3-4B],
`sovereign_tr_1b` [Fine-Tuned Bilge-1B]) across all 3 Gold Benchmark datasets and writes
a reproducible Markdown comparison table.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from benchmarks.evaluate import DATASETS_DIR, BenchmarkMetrics, evaluate_report, load_ground_truth
from levadyne_core.pipeline import LevadynePipeline
from levadyne_core.schemas.policy import DomainProfileId, RuntimePolicyOverride


def run_benchmark_matrix(
    profiles: list[str],
    datasets: list[str],
    output_md: Path,
) -> Path:
    rows: list[tuple[str, BenchmarkMetrics]] = []
    pipeline = LevadynePipeline()

    for model_prof in profiles:
        for ds_id in datasets:
            gt = load_ground_truth(ds_id)
            doc_path = DATASETS_DIR / gt["document_file"]
            override = RuntimePolicyOverride(
                profile_id=DomainProfileId(gt["profile_id"]),
                model_profile=model_prof,
            )
            _, report = pipeline.process(doc_path, override=override)
            metrics = evaluate_report(ds_id, report)
            rows.append((model_prof, metrics))
            print(f"  [{model_prof}] {metrics.summary_line()}", flush=True)

    lines = [
        "# LEVADYNE Privacy Core v2 — Karşılaştırmalı Model Benchmark Raporu",
        f"**Tarih:** {datetime.now().strftime('%d.%m.%Y %H:%M')}",
        "",
        "| Model Profili | Veri Seti | Sektör | Entity Recall | Koruma Oranı (1-FP) | Dolaylı Risk | Çakışma Tespiti | Süre (sn) |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for prof_name, m in rows:
        lines.append(
            f"| `{prof_name}` | `{m.dataset_id}` | `{m.profile_id}` | "
            f"{m.entity_recall * 100:.1f}% ({m.matched_entity_count}/{m.expected_entity_count}) | "
            f"{m.protection_rate * 100:.1f}% | "
            f"{m.indirect_risk_recall * 100:.0f}% | "
            f"{m.ambiguity_recall * 100:.0f}% | "
            f"{m.elapsed_seconds:.2f} |"
        )

    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_md


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LEVADYNE Multi-Model Benchmark Runner")
    parser.add_argument("--profiles", nargs="+", default=["fast_only"])
    parser.add_argument("--datasets", nargs="+", default=["healthcare_epicrisis", "legal_litigation"])
    parser.add_argument("--output", default="benchmarks/LEVADYNE_BENCHMARK_REPORT.md")
    args = parser.parse_args()
    out = run_benchmark_matrix(args.profiles, args.datasets, Path(args.output))
    print(f"Benchmark report saved to: {out}")
