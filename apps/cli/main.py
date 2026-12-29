"""Batch Command-Line Interface for DEMARK by LEVADYNE (`apps/cli/main.py`).

Usage:
    python -m apps.cli.main --input ./belgeler --output ./cikti --profile legal
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from levadyne_core.pipeline import LevadynePipeline
from levadyne_core.renderers.exporter import export_package
from levadyne_core.schemas.policy import DomainProfileId, RuntimePolicyOverride

SUPPORTED_EXTS = {".docx", ".pdf", ".txt"}


def main(argv: list[str] | None = None, pipeline: LevadynePipeline | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="demark",
        description="DEMARK by LEVADYNE — Tek Kanallı Doğrulanabilir Belge Anonimleştirme Aracı",
    )
    parser.add_argument("--input", "-i", required=True, help="Girdi dosyası veya klasörü (.docx, .pdf, .txt)")
    parser.add_argument("--output", "-o", required=True, help="Anonim paketlerin yazılacağı hedef klasör")
    parser.add_argument(
        "--profile",
        "-p",
        default="academic",
        choices=[p.value for p in DomainProfileId],
        help="Sektör politikası profili",
    )
    parser.add_argument("--passphrase", default=None, help="Opsiyonel AES-256 eşleme anahtarı şifreleme parolası")
    args = parser.parse_args(argv)

    in_path = Path(args.input)
    out_dir = Path(args.output)

    if in_path.is_file():
        files = [in_path]
    elif in_path.is_dir():
        files = sorted(p for p in in_path.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS)
    else:
        print(f"Hata: Girdi yolu bulunamadı: {in_path}", file=sys.stderr)
        return 1

    if not files:
        print("İşlenecek desteklenen belge (.docx, .pdf, .txt) bulunamadı.")
        return 0

    active_pipeline = pipeline or LevadynePipeline()
    override = RuntimePolicyOverride(
        profile_id=DomainProfileId(args.profile),
    )

    for idx, fpath in enumerate(files, start=1):
        print(f"[{idx}/{len(files)}] İşleniyor: {fpath.name} (profil={args.profile})...")
        doc, report = active_pipeline.process(fpath, override=override)
        target = export_package(
            doc=doc,
            report=report,
            output_parent_dir=out_dir,
            source_file_path=fpath,
            passphrase=args.passphrase,
        )
        print(
            f"  -> Tamamlandı ({report.elapsed_seconds:.2f}s): "
            f"{report.stats.get('total_clusters', 0)} küme, "
            f"{report.stats.get('ambiguous_count', 0)} çakışma, "
            f"{report.stats.get('indirect_risk_count', 0)} dolaylı risk -> {target}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
