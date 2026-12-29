"""Pipeline progress events, verification certificate, mapping key, and audit report schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field

from levadyne_core.schemas.entities import (
    AmbiguousReference,
    EntityNode,
    IndirectRiskFlag,
    RejectedCandidate,
)
from levadyne_core.schemas.policy import DomainProfileId


class PipelineProgressEvent(BaseModel):
    """Streaming progress event sent over IPC to Frontend during analysis."""

    stage: str  # "ingestion", "deterministic", "encoder", "reasoning", "control", "verification", "done"
    stage_label_tr: str
    percent: int = Field(ge=0, le=100)
    detail: str = ""


class VerificationCertificate(BaseModel):
    """Cryptographic & deterministic post-masking verification proof (LEVADYNE Control Layer)."""

    schema_version: str = "2.0"
    verified_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    input_sha256: str
    masked_output_sha256: str
    profile_id: DomainProfileId
    model_used: str
    verification_passed: bool
    residual_leaks: list[str] = Field(default_factory=list)
    policy_guard_blocked_count: int = 0
    ambiguous_routed_count: int = 0
    indirect_risk_count: int = 0


class MappingKeyEntry(BaseModel):
    entity_id: str
    category: str
    pseudonym: str
    canonical_name: str
    is_active: bool
    occurrences: list[dict[str, object]] = Field(default_factory=list)


class MappingKeyPayload(BaseModel):
    """Reversible mapping key enabling deterministic unmask() and auditability."""

    schema_version: str = "2.0"
    document_name: str
    profile_id: DomainProfileId
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    encrypted: bool = False
    entities: list[MappingKeyEntry] = Field(default_factory=list)


class AuditReport(BaseModel):
    """Complete single-channel verifiable pipeline output returned by LevadynePipeline.process()."""

    document_name: str
    profile_id: DomainProfileId
    model_used: str
    elapsed_seconds: float = 0.0
    entities: list[EntityNode] = Field(default_factory=list)
    ambiguous_references: list[AmbiguousReference] = Field(default_factory=list)
    indirect_risks: list[IndirectRiskFlag] = Field(default_factory=list)
    rejected_candidates: list[RejectedCandidate] = Field(default_factory=list)
    verification: Optional[VerificationCertificate] = None
    stats: dict[str, int] = Field(default_factory=dict)
    error: Optional[str] = None
