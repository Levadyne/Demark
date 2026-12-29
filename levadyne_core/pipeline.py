"""LEVADYNE Privacy Core v2 — Single-Channel Verifiable Cascade & Consensus Orchestrator.

Architecture:
    Layer 0 : Canonical Document Ingestion (PyMuPDF / DOCX / TXT + Unicode Canonicalization)
    Layer 1 : High-Recall Candidate Generation (Deterministic PII + Model A ONNX Encoder)
    Layer 2 : Bounded Semantic Reasoning (Model-Agnostic llama.cpp GGUF + GBNF Strict JSON)
    Layer 3 : Deterministic Control Layers (Policy Guard + NMS + Conflict-Aware Entity Graph)
    Layer 4 : Post-Masking Verification Gate (Zero-Leak Re-Scan + SHA-256 Audit Certificate)
"""

from __future__ import annotations

import atexit
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional, Protocol

from levadyne_core.control.policy_guard import enforce_policy_guard
from levadyne_core.control.verifier import verify_masked_output
from levadyne_core.detectors.deterministic import scan_document_deterministic
from levadyne_core.detectors.encoder_ner import BaseEncoderDetector, BerturkOnnxEncoder
from levadyne_core.ingestion.loader import load_document
from levadyne_core.policies.loader import (
    load_policy,
    resolve_enabled_categories,
    resolve_enabled_protection_rules,
)
from levadyne_core.reasoning.adjudicator import DocumentAdjudicator
from levadyne_core.reasoning.runtime import LocalReasoningRuntime, load_model_profile
from levadyne_core.resolution.entity_graph import build_entity_graph
from levadyne_core.resolution.span_aligner import (
    align_verified_entities_to_document,
    candidates_to_verified,
    resolve_overlapping_entities,
)
from levadyne_core.schemas.document import CanonicalDocumentIR
from levadyne_core.schemas.entities import (
    AdjudicationResponse,
    AmbiguousReference,
    CandidateMention,
    EntityCategory,
    IndirectRiskFlag,
    RejectedCandidate,
    TextSpan,
    VerifiedEntity,
)
from levadyne_core.schemas.policy import RuntimePolicyOverride
from levadyne_core.schemas.report import AuditReport, PipelineProgressEvent


class ReasoningRuntimeProtocol(Protocol):
    """Minimal protocol enabling model-agnostic runtimes and deterministic test doubles."""

    @property
    def model_name(self) -> str: ...

    def adjudicate_window(self, system_prompt: str, user_prompt: str) -> AdjudicationResponse: ...

    def close(self) -> None: ...


class LevadynePipeline:
    """Single-channel, verifiable Cascade & Consensus de-identification pipeline."""

    def __init__(
        self,
        encoder: Optional[BaseEncoderDetector] = None,
        reasoning_runtime: Optional[ReasoningRuntimeProtocol] = None,
        keep_runtime_warm: bool = False,
    ) -> None:
        self._encoder = encoder
        self._reasoning_runtime = reasoning_runtime
        self._keep_runtime_warm = keep_runtime_warm
        self._warm_runtime: Optional[LocalReasoningRuntime] = None
        self._warm_profile_id: Optional[str] = None
        self._runtime_lock = threading.Lock()
        if keep_runtime_warm:
            atexit.register(self.shutdown)

    def shutdown(self) -> None:
        """Cleanly terminate any warm local reasoning runtime process."""
        with self._runtime_lock:
            if self._warm_runtime is not None:
                self._warm_runtime.close()
                self._warm_runtime = None
                self._warm_profile_id = None

    def _acquire_reasoning_runtime(
        self,
        profile_name: Optional[str],
        on_loading: Optional[Callable[[], None]] = None,
    ) -> tuple[ReasoningRuntimeProtocol, bool]:
        """Return `(runtime, should_close_after_job)` with warm-process reuse when enabled."""
        if self._reasoning_runtime is not None:
            return self._reasoning_runtime, False

        cfg = load_model_profile(profile_name)
        if self._keep_runtime_warm:
            with self._runtime_lock:
                if (
                    self._warm_runtime is not None
                    and self._warm_profile_id == cfg.profile_id
                    and self._warm_runtime.is_alive()
                ):
                    return self._warm_runtime, False
                if self._warm_runtime is not None:
                    self._warm_runtime.close()
                if on_loading:
                    on_loading()
                self._warm_runtime = LocalReasoningRuntime(cfg)
                self._warm_profile_id = cfg.profile_id
                return self._warm_runtime, False

        if on_loading:
            on_loading()
        return LocalReasoningRuntime(cfg), True

    def _get_encoder(self) -> BaseEncoderDetector:
        if self._encoder is None:
            self._encoder = BerturkOnnxEncoder()
        return self._encoder

    def process(
        self,
        file_path: str | Path,
        override: Optional[RuntimePolicyOverride] = None,
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[PipelineProgressEvent], None]] = None,
    ) -> tuple[CanonicalDocumentIR, AuditReport]:
        """Execute the single-channel verifiable pipeline and return `(CanonicalDocumentIR, AuditReport)`."""
        t0 = time.perf_counter()
        eff_override = override or RuntimePolicyOverride()
        policy = load_policy(eff_override.profile_id)
        enabled_cats = resolve_enabled_categories(policy, eff_override)
        enabled_rules = resolve_enabled_protection_rules(policy, eff_override)

        def emit(stage: str, label: str, pct: int, detail: str = "") -> None:
            if on_progress:
                on_progress(
                    PipelineProgressEvent(
                        stage=stage,
                        stage_label_tr=label,
                        percent=pct,
                        detail=detail,
                    )
                )

        # Layer 0: Canonical Document Ingestion
        emit("ingestion", "Belge hazırlanıyor", 5, Path(file_path).name)
        doc = load_document(file_path)

        # Layer 1A: Deterministic PII (100% Recall Shield)
        emit("deterministic", "Kimlik ve iletişim bilgileri taranıyor", 15, "Kimlik, telefon, tarih ve kayıt numaraları")
        det_cands = [c for c in scan_document_deterministic(doc) if c.category in enabled_cats]

        # Layer 1B: Model A Fast Encoder
        emit("encoder", "Kişi, kurum ve yer adları belirleniyor", 25, "Belge genelinde ön tarama yapılıyor")
        encoder = self._get_encoder()
        enc_cands = [
            c for c in encoder.detect_document(doc, categories=enabled_cats)
            if c.category in enabled_cats
        ]

        verified_all: list[VerifiedEntity] = candidates_to_verified(det_cands)

        # Layer 1C: User-configured "Her zaman maskele" deterministic terms (100% recall)
        if eff_override.always_mask:
            custom_cands: list[CandidateMention] = []
            for term in eff_override.always_mask:
                clean_term = term.strip()
                if len(clean_term) < 2:
                    continue
                pat = re.compile(rf"(?<!\w){re.escape(clean_term)}(?:'[A-Za-zÇĞİÖŞÜçğıöşü]+)?(?!\w)", re.IGNORECASE | re.UNICODE)
                for blk in doc.blocks:
                    for m in pat.finditer(blk.canonical_text):
                        custom_cands.append(
                            CandidateMention(
                                span=TextSpan(block_id=blk.block_id, start=m.start(), end=m.end()),
                                surface=m.group(0),
                                category=EntityCategory.ORGANIZATION,
                                source="user:always_mask",
                                confidence=1.0,
                            )
                        )
            verified_all.extend(candidates_to_verified(custom_cands))
        rejected_all: list[RejectedCandidate] = []
        ambiguous_all: list[AmbiguousReference] = []
        indirect_risks: list[IndirectRiskFlag] = []

        # Layer 2: Bounded Semantic Reasoning (Warm-Reusable Single-Channel Runtime)
        # In portable builds where the optional 2.5 GB GGUF weight is not bundled,
        # gracefully fall back to Deterministic + BERTurk ONNX + Policy Guard + Verifier.
        runtime = None
        close_after = False
        try:
            runtime, close_after = self._acquire_reasoning_runtime(
                eff_override.model_profile,
                on_loading=lambda: emit(
                    "model_load",
                    "Bağlam motoru hazırlanıyor",
                    28,
                    "Yerel dil modeli belleğe yükleniyor",
                ),
            )
        except FileNotFoundError:
            runtime = None

        if runtime is not None:
            model_used = f"deterministic+{encoder.name}+{runtime.model_name}"
            try:
                adjudicator = DocumentAdjudicator(runtime)  # type: ignore[arg-type]
                adj_res = adjudicator.adjudicate_document(
                    doc=doc,
                    layer1_candidates=det_cands + enc_cands,
                    profile_id=eff_override.profile_id,
                    enabled_categories=enabled_cats,
                    enabled_protection_rules=enabled_rules,
                    cancel_event=cancel_event,
                    on_progress=on_progress,
                )

                aligned_llm = align_verified_entities_to_document(doc, adj_res.verified_entities)
                verified_all.extend(aligned_llm)
                rejected_all.extend(adj_res.rejected_candidates)
                ambiguous_all.extend(adj_res.ambiguous_references)
                if eff_override.enable_indirect_risk_audit and policy.enable_indirect_risk_audit:
                    indirect_risks.extend(adj_res.indirect_pii_risks)
            finally:
                if close_after and runtime is not None:
                    runtime.close()
        else:
            model_used = f"deterministic+{encoder.name}"
            emit("adjudication", "Varlıklar değerlendiriliyor", 65, "Yerel ONNX ve kural motoru")
            verified_all.extend(candidates_to_verified(enc_cands))

        # Layer 3A: Deterministic Policy Guard (Blocks protected domain terms + user never_mask regardless of model)
        emit("control", "İstisnalar ve eşleşmeler düzenleniyor", 86, "Korunan ifadeler kontrol ediliyor")
        guarded_entities, guard_rejected = enforce_policy_guard(
            doc,
            verified_all,
            eff_override.profile_id,
            extra_protected_terms=eff_override.never_mask,
            enabled_protection_rules=enabled_rules,
        )
        rejected_all.extend(guard_rejected)

        # Layer 3B: Longest-Match NMS + Conflict-Aware Entity Graph
        non_overlapping = resolve_overlapping_entities(guarded_entities)
        nodes, final_ambiguous = build_entity_graph(
            doc=doc,
            entities=non_overlapping,
            existing_ambiguous=ambiguous_all,
        )

        # Layer 4: Post-Masking Verification Gate & SHA-256 Certificate
        emit("verification", "Son güvenlik kontrolü yapılıyor", 95, "Eksik maskeleme olup olmadığı doğrulanıyor")
        certificate = verify_masked_output(
            doc=doc,
            nodes=nodes,
            enabled_categories=enabled_cats,
            profile_id=eff_override.profile_id,
            model_used=model_used,
            label_format=eff_override.label_format,
            policy_guard_blocked_count=len(guard_rejected),
            ambiguous_routed_count=len(final_ambiguous),
            indirect_risk_count=len(indirect_risks),
        )

        elapsed = time.perf_counter() - t0
        emit("done", "Tamamlandı", 100, f"{len(nodes)} kayıt maskelendi")

        report = AuditReport(
            document_name=doc.filename,
            profile_id=eff_override.profile_id,
            model_used=model_used,
            elapsed_seconds=round(elapsed, 2),
            entities=nodes,
            ambiguous_references=final_ambiguous,
            indirect_risks=indirect_risks,
            rejected_candidates=rejected_all,
            verification=certificate,
            stats={
                "total_blocks": len(doc.blocks),
                "total_clusters": len(nodes),
                "total_mentions": sum(len(n.mentions) for n in nodes),
                "ambiguous_count": len(final_ambiguous),
                "indirect_risk_count": len(indirect_risks),
                "policy_guard_blocked": len(guard_rejected),
                "residual_leaks": len(certificate.residual_leaks),
            },
        )
        return doc, report
