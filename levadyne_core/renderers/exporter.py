"""Layer 4B: Lossless Document Renderer, Reversible Unmask Engine, AES-256 Key Encryption & Audit Exporter."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence

import docx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from levadyne_core.renderers.pdf_redactor import export_redacted_pdf
from levadyne_core.resolution.entity_graph import build_replacement_map
from levadyne_core.schemas.document import CanonicalDocumentIR
from levadyne_core.schemas.entities import CATEGORY_DISPLAY_TR, EntityNode
from levadyne_core.schemas.report import (
    AuditReport,
    MappingKeyEntry,
    MappingKeyPayload,
)


def apply_replacements_to_text(
    text: str,
    block_id: str,
    replacement_map: dict[str, str],
) -> str:
    """Apply non-overlapping character-range replacements to a single block's canonical text."""
    specs: list[tuple[int, int, str]] = []
    prefix = f"{block_id}:"
    for key, rep in replacement_map.items():
        if key.startswith(prefix):
            _, s_str, e_str = key.split(":")
            specs.append((int(s_str), int(e_str), rep))

    if not specs:
        return text

    specs.sort(key=lambda x: x[0])
    out: list[str] = []
    cursor = 0
    for s, e, rep in specs:
        if s < cursor:
            continue
        out.append(text[cursor:s])
        out.append(rep)
        cursor = e
    out.append(text[cursor:])
    return "".join(out)


def render_masked_txt(
    doc: CanonicalDocumentIR,
    nodes: Sequence[EntityNode],
    out_path: Path,
    label_format: str = "standard",
) -> Path:
    """Render masked plain-text document."""
    rep_map = build_replacement_map(nodes, label_format=label_format)
    lines = [
        apply_replacements_to_text(blk.canonical_text, blk.block_id, rep_map)
        for blk in doc.blocks
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def render_masked_docx(
    doc: CanonicalDocumentIR,
    nodes: Sequence[EntityNode],
    out_path: Path,
    source_docx_path: Optional[Path] = None,
    label_format: str = "standard",
) -> Path:
    """Render masked .docx document, preserving formatting when source_docx_path is provided."""
    rep_map = build_replacement_map(nodes, label_format=label_format)

    if source_docx_path is not None and source_docx_path.is_file() and source_docx_path.suffix.lower() == ".docx":
        # In-place DOCX patching preserving paragraph styles and tables
        d = docx.Document(str(source_docx_path))
        block_by_id = {b.block_id: b for b in doc.blocks}

        p_idx = 0
        for p in d.paragraphs:
            bid = f"p{p_idx:04d}"
            if bid in block_by_id:
                new_txt = apply_replacements_to_text(block_by_id[bid].canonical_text, bid, rep_map)
                if new_txt != p.text and p.runs:
                    p.runs[0].text = new_txt
                    for r in p.runs[1:]:
                        r.text = ""
                elif new_txt != p.text:
                    p.text = new_txt
            p_idx += 1

        for t_idx, table in enumerate(d.tables):
            for r_idx, row in enumerate(table.rows):
                for c_idx, cell in enumerate(row.cells):
                    bid = f"t{t_idx}_r{r_idx}_c{c_idx}"
                    if bid in block_by_id:
                        new_txt = apply_replacements_to_text(block_by_id[bid].canonical_text, bid, rep_map)
                        if new_txt != cell.text.strip():
                            cell.text = new_txt

        d.save(str(out_path))
        return out_path

    # Clean reconstructed DOCX from CanonicalDocumentIR (for PDF/TXT sources)
    d = docx.Document()
    for blk in doc.blocks:
        masked_line = apply_replacements_to_text(blk.canonical_text, blk.block_id, rep_map)
        d.add_paragraph(masked_line)
    d.save(str(out_path))
    return out_path


# ============================================================================
# Reversible Unmask Engine (Enterprise AI Privacy Proxy Foundation)
# ============================================================================


def build_mapping_key(report: AuditReport) -> MappingKeyPayload:
    """Build structured, reversible MappingKeyPayload from an AuditReport."""
    entries: list[MappingKeyEntry] = []
    for node in report.entities:
        entries.append(
            MappingKeyEntry(
                entity_id=node.entity_id,
                category=node.category.value,
                pseudonym=node.label,
                canonical_name=node.canonical_name,
                is_active=node.is_active,
                occurrences=[
                    {
                        "block_id": m.span.block_id if m.span else "",
                        "exact_text": m.exact_text,
                        "span": [m.span.start, m.span.end] if m.span else None,
                    }
                    for m in node.mentions
                ],
            )
        )
    return MappingKeyPayload(
        document_name=report.document_name,
        profile_id=report.profile_id,
        entities=entries,
    )


def unmask_text(masked_text: str, mapping_key: MappingKeyPayload) -> str:
    """Deterministically restore original canonical names from masked text using MappingKeyPayload.

    Preserves Turkish suffixes cleanly: `[Kişi 1]'in` -> `Deniz Yalçın'in`.
    """
    result = masked_text
    # Sort pseudonyms longest-first to avoid partial prefix replacement ([Kişi 10] before [Kişi 1])
    active_entries = [e for e in mapping_key.entities if e.is_active]
    active_entries.sort(key=lambda e: len(e.pseudonym), reverse=True)
    for entry in active_entries:
        result = result.replace(entry.pseudonym, entry.canonical_name)
    return result


# ============================================================================
# Optional AES-256-GCM Encryption for Mapping Key Storage
# ============================================================================


def encrypt_mapping_key(payload: MappingKeyPayload, passphrase: str) -> dict[str, str]:
    """Encrypt MappingKeyPayload JSON using AES-256-GCM with PBKDF2-derived key."""
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 200_000, dklen=32)
    aes = AESGCM(key)
    plaintext = payload.model_dump_json().encode("utf-8")
    ciphertext = aes.encrypt(nonce, plaintext, None)
    return {
        "schema_version": "2.0",
        "encrypted": "AES-256-GCM",
        "salt_b64": base64.b64encode(salt).decode("ascii"),
        "nonce_b64": base64.b64encode(nonce).decode("ascii"),
        "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
    }


def decrypt_mapping_key(encrypted_blob: dict[str, str], passphrase: str) -> MappingKeyPayload:
    """Decrypt an AES-256-GCM encrypted mapping key blob back to MappingKeyPayload."""
    salt = base64.b64decode(encrypted_blob["salt_b64"])
    nonce = base64.b64decode(encrypted_blob["nonce_b64"])
    ciphertext = base64.b64decode(encrypted_blob["ciphertext_b64"])
    key = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 200_000, dklen=32)
    aes = AESGCM(key)
    plaintext = aes.decrypt(nonce, ciphertext, None)
    return MappingKeyPayload.model_validate_json(plaintext.decode("utf-8"))


# ============================================================================
# 3-File Audit Package Exporter
# ============================================================================


def export_package(
    doc: CanonicalDocumentIR,
    report: AuditReport,
    output_parent_dir: Path,
    source_file_path: Optional[Path] = None,
    passphrase: Optional[str] = None,
    label_format: str = "standard",
) -> Path:
    """Export masked document, mapping key (plain or AES-256 encrypted), and audit/risk report."""
    output_parent_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(doc.filename).stem
    target_dir = output_parent_dir / f"{stem}_Anonim"
    target_dir.mkdir(parents=True, exist_ok=True)

    # 1. Masked document (+ true coordinate-level redacted PDF when source is .pdf)
    if doc.source_format in (".docx", ".pdf"):
        render_masked_docx(
            doc=doc,
            nodes=report.entities,
            out_path=target_dir / f"{stem}_Maskeli.docx",
            source_docx_path=source_file_path if doc.source_format == ".docx" else None,
            label_format=label_format,
        )
        if doc.source_format == ".pdf" and source_file_path is not None and source_file_path.is_file():
            export_redacted_pdf(
                source_pdf_path=source_file_path,
                doc=doc,
                nodes=report.entities,
                out_path=target_dir / f"{stem}_Redakte.pdf",
            )
    else:
        render_masked_txt(
            doc=doc,
            nodes=report.entities,
            out_path=target_dir / f"{stem}_Maskeli.txt",
            label_format=label_format,
        )

    # 2. Mapping Key JSON (plain or AES-256-GCM encrypted)
    key_payload = build_mapping_key(report)
    key_path = target_dir / f"{stem}_Esleme_Anahtari.json"
    if passphrase:
        enc_blob = encrypt_mapping_key(key_payload, passphrase)
        key_path.write_text(json.dumps(enc_blob, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        key_path.write_text(key_payload.model_dump_json(indent=2), encoding="utf-8")

    # 3. Audit & Indirect Risk Markdown Report
    active_nodes = [n for n in report.entities if n.is_active]
    total_mentions = sum(len(n.mentions) for n in active_nodes)

    md_lines = [
        f"# LEVADYNE Veri Mahremiyeti ve Denetim Raporu: {doc.filename}",
        f"**Tarih:** {datetime.now().strftime('%d.%m.%Y %H:%M')}",
        f"**Sektör Profili:** `{report.profile_id.value}` | **Motor:** `{report.model_used}`",
        f"**Süre:** `{report.elapsed_seconds:.2f} sn` | **Maskelenen Küme:** `{len(active_nodes)}` (`{total_mentions}` anılış)",
    ]
    if report.verification is not None:
        v = report.verification
        status_str = "GEÇTİ (0 Deterministik Sızıntı)" if v.verification_passed else f"UYARI ({len(v.residual_leaks)} Kalıntı)"
        md_lines.extend([
            f"**Doğrulama Kapısı (Post-Masking Gate):** `{status_str}`",
            f"**Girdi SHA-256:** `{v.input_sha256[:16]}...` | **Çıktı SHA-256:** `{v.masked_output_sha256[:16]}...`",
        ])
        (target_dir / f"{stem}_Audit_Manifest.json").write_text(
            v.model_dump_json(indent=2),
            encoding="utf-8",
        )
    md_lines.extend([
        "",
        "## 1. Eşleme Anahtarı Özeti",
        "| Kategori | Kanonik Değer | Takma Ad | Geçiş | Durum |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ])
    for n in report.entities:
        cat_lbl = CATEGORY_DISPLAY_TR.get(n.category, n.category.value)
        status = "Maskelendi" if n.is_active else "Muaf"
        md_lines.append(f"| {cat_lbl} | {n.canonical_name} | `{n.label}` | {len(n.mentions)} | {status} |")

    if report.ambiguous_references:
        md_lines.extend([
            "",
            "## 2. İnceleme Kuyruğu (Belirsiz / Çakışan Referanslar)",
            "| İfade | Olası Adaylar | Güven | Açıklama |",
            "| :--- | :--- | :--- | :--- |",
        ])
        for a in report.ambiguous_references:
            md_lines.append(
                f"| `{a.exact_text}` | {', '.join(a.candidate_names)} | {a.confidence:.2f} | {a.rationale} |"
            )

    if report.indirect_risks:
        md_lines.extend([
            "",
            "## 3. Dolaylı Kimlik İfşası (Quasi-Identifier) Risk Uyarıları",
            "| Risk Seviyesi | Alıntı | Değerlendirme |",
            "| :--- | :--- | :--- |",
        ])
        for r in report.indirect_risks:
            md_lines.append(f"| **{r.risk_level.value}** | {r.excerpt} | {r.rationale} |")

    md_lines.extend([
        "",
        "---",
        "*Bu rapor LEVADYNE Privacy Core v2 tarafından tamamen yerel (on-device) olarak üretilmiştir.*",
    ])

    (target_dir / f"{stem}_Denetim_Raporu.md").write_text("\n".join(md_lines), encoding="utf-8")
    return target_dir
