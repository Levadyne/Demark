"""Declarative domain policy (Policy-as-Code) and runtime override schemas (Single-Channel Core)."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from levadyne_core.schemas.entities import EntityCategory


class DomainProfileId(str, Enum):
    ACADEMIC = "academic"
    LEGAL = "legal"
    HEALTHCARE = "healthcare"
    CORPORATE = "corporate"


class EntityTypePolicy(BaseModel):
    """Per-category toggle exposed dynamically in Frontend Screen 2."""

    category: EntityCategory
    label_tr: str
    description_tr: str
    default_enabled: bool = True


class ProtectionRule(BaseModel):
    """Domain-specific context preservation rule (e.g., APA citations, legal statutes, ICD codes)."""

    rule_id: str
    label_tr: str
    description_tr: str
    default_enabled: bool = True
    prompt_instruction: str = ""


class DomainPolicy(BaseModel):
    """Full declarative policy loaded from YAML for a given vertical profile."""

    profile_id: DomainProfileId
    title_tr: str
    subtitle_tr: str
    entity_types: list[EntityTypePolicy] = Field(default_factory=list)
    protection_rules: list[ProtectionRule] = Field(default_factory=list)
    enable_indirect_risk_audit: bool = True
    ambiguity_confidence_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    system_prompt_addon: str = ""


class RuntimePolicyOverride(BaseModel):
    """User-selected configuration passed from Frontend Screen 2 / CLI / API to Pipeline."""

    profile_id: DomainProfileId = DomainProfileId.ACADEMIC
    enabled_categories: list[EntityCategory] = Field(default_factory=list)
    enabled_protection_rules: Optional[list[str]] = None
    enable_indirect_risk_audit: bool = True
    model_profile: Optional[str] = None
    label_format: str = "standard"  # "standard" ([Kişi 1]) | "llm" (<KISI_1>) | "block" (████████)
    always_mask: list[str] = Field(default_factory=list)
    never_mask: list[str] = Field(default_factory=list)
