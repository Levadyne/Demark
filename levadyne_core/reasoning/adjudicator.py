"""Layer 2: Windowed Semantic Adjudicator with Cross-Window Entity Memory.

Processes a CanonicalDocumentIR in bounded paragraph windows while passing:
1. Active Domain Policy & Protected-Context Instructions (dynamically built from YAML policies)
2. Layer 1 Candidate Mentions (Deterministic + Model A Encoder) for verification/rejection
3. Running Entity Registry Snapshot from prior windows (enabling coreference & 2x same-name collision detection)
"""

from __future__ import annotations

import threading
from typing import Callable, Optional

from levadyne_core.policies.loader import load_policy, resolve_enabled_protection_rules
from levadyne_core.reasoning.runtime import LocalReasoningRuntime
from levadyne_core.schemas.document import CanonicalDocumentIR, DocumentBlock
from levadyne_core.schemas.entities import (
    AdjudicationResponse,
    AmbiguousReference,
    CandidateMention,
    EntityCategory,
    IndirectRiskFlag,
    RejectedCandidate,
    VerifiedEntity,
)
from levadyne_core.schemas.policy import DomainPolicy, DomainProfileId
from levadyne_core.schemas.report import PipelineProgressEvent

DOMAIN_DETECTION_GUIDANCE: dict[DomainProfileId, str] = {
    DomainProfileId.ACADEMIC: (
        "- YAKALANACAKLAR: Tüm katılımcı/üçüncü kişi adları (küçük harfle yazılmış konuşma dili dahil: örn. 'mertle' -> Mert Kaya), "
        "kurumlar ve kısaltmaları (ESOGÜ -> Eskişehir Osmangazi Üniversitesi, TUSAŞ, Hacettepe, Yunus Emre Devlet Hastanesi), "
        "konumlar ve açık adresler.\n"
        "- DOLAYLI İFŞA DENETİMİ: Doğrudan isim içermese bile demografik+kurumsal kombinasyonla kişiyi ifşa edebilecek cümleleri `indirect_risks` içine yaz."
    ),
    DomainProfileId.HEALTHCARE: (
        "- YAKALANACAKLAR: Hasta, hasta yakını ve sağlık personeli adları, hastaneler, işyerleri (ASELSAN vb.), adresler ve konumlar.\n"
        "- ÇAKIŞMA KURALI: Belgede aynı ön adı taşıyan 2 farklı kişi varsa (örn. Deniz Yalçın ve Deniz Yılmaz) ve tekil bir anılışta ('Deniz Hanım') "
        "hangi kişi olduğu cümleden %85+ kesinlikle anlaşılamıyorsa `ambiguous` içine ekle."
    ),
    DomainProfileId.LEGAL: (
        "- YAKALANACAKLAR: Davacı, davalı, tanık, avukat adları, şirket unvanları, kurumlar, konumlar ve açık adresler."
    ),
    DomainProfileId.CORPORATE: (
        "- YAKALANACAKLAR: Tüm kişi adları, şirket/kurum adları, konum ve açık adresler."
    ),
}

BASE_SYSTEM_PROMPT = """Sen LEVADYNE Core v2 Türkçe Veri Mahremiyeti Hakem Motorusun.
Görevin verilen metin penceresindeki ANLAMSAL varlıkları (PERSON, ORGANIZATION, LOCATION, ADDRESS) kesin JSON şemasıyla çıkarmaktır.
Not: TCKN, VKN, IBAN, telefon, e-posta, tarih ve protokol numaraları Katman 1A tarafından zaten yakalanmıştır; bunları JSON çıktısında tekrar etme.

JSON ÇIKTI ŞEMASI (GBNF ile zorunludur):
{
  "entities": [{"text": "...", "category": "PERSON|ORGANIZATION|LOCATION|ADDRESS", "canonical": "..."}],
  "ambiguous": [{"text": "...", "candidates": ["Tam Ad 1", "Tam Ad 2"]}],
  "indirect_risks": [{"excerpt": "...", "risk_level": "MEDIUM|HIGH", "reason": "..."}]
}

KESİN KURALLAR:
1. Metni ASLA yeniden yazma; yalnızca metinde birebir geçen `text` parçalarını `entities` içine ekle.
2. Ön unvanları (Prof. Dr., Uzm. Dr., Av., Başhemşire) ve akrabalık/bağlam kelimelerini `text` içine DAHİL ETME; sadece özel adı yaz.
3. `canonical`: Belge hafızasındaki tam ad veya kurum tam adı (örn. text="Mert Kaya'yla" -> canonical="Mert Kaya", text="ESOGÜ" -> canonical="Eskişehir Osmangazi Üniversitesi", text="mertle" -> canonical="Mert Kaya").
4. Katman 1B adaylarından aktif koruma kurallarına aykırı olanları (APA atıfları, kanun maddeleri, ICD kodları, cins isim eşsesliler) `entities` içine ALMA.
5. Belgede aynı ön adı taşıyan 2+ kişi varsa ve cümle bağlamı tekil atama için yetersizse `ambiguous` listesine (`text` + `candidates`) ekle; `entities` içine koyma.
"""


def build_system_prompt(
    policy: DomainPolicy,
    enabled_categories: Optional[set[EntityCategory]] = None,
    enabled_protection_rules: Optional[set[str]] = None,
) -> str:
    """Construct the GBNF-aligned system prompt dynamically from YAML DomainPolicy."""
    active_rules = (
        enabled_protection_rules
        if enabled_protection_rules is not None
        else resolve_enabled_protection_rules(policy)
    )

    lines: list[str] = [
        BASE_SYSTEM_PROMPT.rstrip(),
        "",
        f"ALAN POLİTİKASI ({policy.title_tr.upper()}):",
    ]

    active_protections = [r for r in policy.protection_rules if r.rule_id in active_rules]
    if active_protections:
        lines.append("- KORUNACAKLAR (ASLA MASKELEME):")
        for rule in active_protections:
            instr = rule.prompt_instruction.strip() or f"{rule.label_tr}: {rule.description_tr}"
            lines.append(f"  * {instr}")

    guidance = DOMAIN_DETECTION_GUIDANCE.get(
        policy.profile_id,
        DOMAIN_DETECTION_GUIDANCE[DomainProfileId.CORPORATE],
    )
    lines.append(guidance)

    if policy.system_prompt_addon.strip():
        lines.append(policy.system_prompt_addon.strip())

    if enabled_categories:
        cats_str = ", ".join(sorted(c.value for c in enabled_categories))
        lines.append(f"\nAKTİF KATEGORİLER (Yalnızca bunları maskele): {cats_str}")

    return "\n".join(lines)


def _build_windows(blocks: list[DocumentBlock], max_chars: int = 2400) -> list[list[DocumentBlock]]:
    """Group consecutive DocumentBlocks into bounded character windows."""
    windows: list[list[DocumentBlock]] = []
    cur_win: list[DocumentBlock] = []
    cur_len = 0

    for blk in blocks:
        b_len = len(blk.canonical_text) + 16
        if cur_win and cur_len + b_len > max_chars:
            windows.append(cur_win)
            cur_win = [blk]
            cur_len = b_len
        else:
            cur_win.append(blk)
            cur_len += b_len

    if cur_win:
        windows.append(cur_win)
    return windows


class DocumentAdjudicator:
    """Runs windowed Model B adjudication with cross-window entity memory."""

    def __init__(self, runtime: LocalReasoningRuntime) -> None:
        self.runtime = runtime

    def adjudicate_document(
        self,
        doc: CanonicalDocumentIR,
        layer1_candidates: list[CandidateMention],
        profile_id: DomainProfileId = DomainProfileId.ACADEMIC,
        enabled_categories: Optional[set[EntityCategory]] = None,
        enabled_protection_rules: Optional[set[str]] = None,
        max_window_chars: int = 2400,
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[PipelineProgressEvent], None]] = None,
    ) -> AdjudicationResponse:
        windows = _build_windows(doc.blocks, max_chars=max_window_chars)

        cands_by_block: dict[str, list[CandidateMention]] = {}
        for c in layer1_candidates:
            cands_by_block.setdefault(c.span.block_id, []).append(c)

        all_verified: list[VerifiedEntity] = []
        all_rejected: list[RejectedCandidate] = []
        all_ambiguous: list[AmbiguousReference] = []
        all_risks: list[IndirectRiskFlag] = []

        # Compact memory of confirmed entities carried across windows: canonical_name -> category
        entity_memory: dict[str, str] = {}

        policy = load_policy(profile_id)
        sys_prompt = build_system_prompt(
            policy=policy,
            enabled_categories=enabled_categories,
            enabled_protection_rules=enabled_protection_rules,
        )

        total_wins = max(len(windows), 1)
        for w_idx, win_blocks in enumerate(windows, start=1):
            if cancel_event is not None and cancel_event.is_set():
                break

            win_span = 55.0 / total_wins
            base_pct = 30.0 + (w_idx - 1) * win_span

            if on_progress:
                on_progress(
                    PipelineProgressEvent(
                        stage="reasoning",
                        stage_label_tr="Metin bağlamı değerlendiriliyor",
                        percent=int(base_pct),
                        detail=f"Bölüm {w_idx} / {total_wins}",
                    )
                )

            # Build user prompt for this window (pass only semantic Encoder candidates; deterministic PII already locked)
            text_lines = [f"[{b.block_id}] {b.canonical_text}" for b in win_blocks]
            win_cands: list[str] = []
            for b in win_blocks:
                for c in cands_by_block.get(b.block_id, []):
                    if c.source.startswith("encoder:"):
                        win_cands.append(f"- {c.surface} ({c.category.value})")

            mem_lines = [f"- {name} ({cat})" for name, cat in list(entity_memory.items())[:40]]

            user_prompt = (
                "ÖNCEKİ PENCERELERDEN BİLİNEN VARLIKLAR:\n"
                + ("\n".join(mem_lines) if mem_lines else "(Henüz yok)")
                + "\n\nKATMAN 1 ADAYLARI (Doğrula veya reddet):\n"
                + ("\n".join(win_cands) if win_cands else "(Aday yok)")
                + "\n\nANALİZ EDİLECEK METİN PENCERESİ:\n"
                + "\n".join(text_lines)
            )

            def _on_ratio(
                ratio: float,
                _base: float = base_pct,
                _span: float = win_span,
                _w: int = w_idx,
            ) -> None:
                if not on_progress:
                    return
                live_pct = min(84, int(_base + _span * ratio))
                on_progress(
                    PipelineProgressEvent(
                        stage="reasoning",
                        stage_label_tr="Metin bağlamı değerlendiriliyor",
                        percent=live_pct,
                        detail=f"Bölüm {_w} / {total_wins}",
                    )
                )

            try:
                win_res = self.runtime.adjudicate_window(
                    sys_prompt,
                    user_prompt,
                    on_progress_ratio=_on_ratio if on_progress else None,
                    cancel_event=cancel_event,
                )
            except TypeError:
                win_res = self.runtime.adjudicate_window(sys_prompt, user_prompt)

            # Tag block_id on verified entities if possible and update running memory
            for ve in win_res.verified_entities:
                if enabled_categories and ve.category not in enabled_categories:
                    continue
                all_verified.append(ve)
                cname = (ve.canonical_name or ve.root_surface).strip()
                if cname and ve.category in (EntityCategory.PERSON, EntityCategory.ORGANIZATION):
                    entity_memory[cname] = ve.category.value

            all_rejected.extend(win_res.rejected_candidates)
            all_ambiguous.extend(win_res.ambiguous_references)
            all_risks.extend(win_res.indirect_pii_risks)

        return AdjudicationResponse(
            verified_entities=all_verified,
            rejected_candidates=all_rejected,
            ambiguous_references=all_ambiguous,
            indirect_pii_risks=all_risks,
        )
