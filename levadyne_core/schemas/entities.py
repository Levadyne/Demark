"""Entity, coreference graph, ambiguity, and indirect risk schemas for LEVADYNE Core v2."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class EntityCategory(str, Enum):
    PERSON = "PERSON"
    ORGANIZATION = "ORGANIZATION"
    LOCATION = "LOCATION"
    NATIONAL_ID = "NATIONAL_ID"       # TCKN, VKN
    FINANCIAL_ID = "FINANCIAL_ID"     # IBAN, Account No, Monetary (optional)
    PHONE = "PHONE"
    EMAIL_WEB = "EMAIL_WEB"
    DATE_TIME = "DATE_TIME"
    PROTOCOL_CASE_NO = "PROTOCOL_CASE_NO"  # Ethics no, Court Esas/Karar no, Patient barcode
    ADDRESS = "ADDRESS"
    LICENSE_PLATE = "LICENSE_PLATE"
    MONETARY_AMOUNT = "MONETARY_AMOUNT"


CATEGORY_DISPLAY_TR: dict[EntityCategory, str] = {
    EntityCategory.PERSON: "Kişi Adları",
    EntityCategory.ORGANIZATION: "Kurum ve Kuruluşlar",
    EntityCategory.LOCATION: "Konum / İl / İlçe",
    EntityCategory.NATIONAL_ID: "T.C. Kimlik / VKN",
    EntityCategory.FINANCIAL_ID: "IBAN ve Hesap No",
    EntityCategory.PHONE: "Telefon Numaraları",
    EntityCategory.EMAIL_WEB: "E-posta ve Web",
    EntityCategory.DATE_TIME: "Tarih ve Zaman",
    EntityCategory.PROTOCOL_CASE_NO: "Protokol / Esas / Dosya No",
    EntityCategory.ADDRESS: "Açık Adres",
    EntityCategory.LICENSE_PLATE: "Araç Plakası",
    EntityCategory.MONETARY_AMOUNT: "Parasal Tutarlar",
}

CATEGORY_TAG_PREFIX_TR: dict[EntityCategory, str] = {
    EntityCategory.PERSON: "Kişi",
    EntityCategory.ORGANIZATION: "Kurum",
    EntityCategory.LOCATION: "Konum",
    EntityCategory.NATIONAL_ID: "Kimlik No",
    EntityCategory.FINANCIAL_ID: "Finansal No",
    EntityCategory.PHONE: "Telefon",
    EntityCategory.EMAIL_WEB: "E-posta",
    EntityCategory.DATE_TIME: "Tarih",
    EntityCategory.PROTOCOL_CASE_NO: "Kayıt No",
    EntityCategory.ADDRESS: "Adres",
    EntityCategory.LICENSE_PLATE: "Plaka",
    EntityCategory.MONETARY_AMOUNT: "Tutar",
}


class TextSpan(BaseModel):
    block_id: str
    start: int
    end: int

    @property
    def length(self) -> int:
        return max(0, self.end - self.start)


class CandidateMention(BaseModel):
    """High-recall candidate emitted by Layer 1 (Deterministic + Model A Encoder)."""

    span: TextSpan
    surface: str
    category: EntityCategory
    source: str  # "deterministic:tckn", "encoder:gliner", "encoder:berturk"
    confidence: float = Field(ge=0.0, le=1.0)


class VerifiedEntity(BaseModel):
    """Structured entity verified or newly discovered by Layer 2 (Model B Reasoning)."""

    exact_text: str
    root_surface: str
    category: EntityCategory
    canonical_id: Optional[str] = None
    canonical_name: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0, default=0.95)
    rationale: str = ""
    span: Optional[TextSpan] = None
    suffix: str = ""
    apostrophe: str = ""


class RejectedCandidate(BaseModel):
    """False-positive candidate explicitly rejected by Layer 2 with audit reason."""

    exact_text: str
    reason: str  # "POLICY_PROTECTED_CITATION", "COMMON_NOUN_CONTEXT", "LEGAL_STATUTE", etc.


class AmbiguousReference(BaseModel):
    """Unresolved collision (e.g., 2+ people sharing the same first name) routed to Review Queue."""

    ref_id: str
    block_id: str
    exact_text: str
    span: Optional[TextSpan] = None
    candidate_entity_ids: list[str] = Field(default_factory=list)
    candidate_names: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    rationale: str = ""
    resolved_entity_id: Optional[str] = None


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class IndirectRiskFlag(BaseModel):
    """Quasi-identifier / indirect disclosure risk detected by Layer 2."""

    risk_id: str
    block_id: str
    excerpt: str
    risk_level: RiskLevel = RiskLevel.HIGH
    rationale: str


class AdjudicationResponse(BaseModel):
    """Strict JSON schema enforced via GBNF grammar on Layer 2 (Model B)."""

    verified_entities: list[VerifiedEntity] = Field(default_factory=list)
    rejected_candidates: list[RejectedCandidate] = Field(default_factory=list)
    ambiguous_references: list[AmbiguousReference] = Field(default_factory=list)
    indirect_pii_risks: list[IndirectRiskFlag] = Field(default_factory=list)


class EntityNode(BaseModel):
    """Canonical entity cluster inside Layer 3 Conflict-Aware Entity Graph."""

    entity_id: str
    category: EntityCategory
    canonical_name: str
    sequential_index: int = 0
    aliases: list[str] = Field(default_factory=list)
    roles_and_titles: list[str] = Field(default_factory=list)
    abbreviations: list[str] = Field(default_factory=list)
    mentions: list[VerifiedEntity] = Field(default_factory=list)
    is_active: bool = True

    @property
    def label(self) -> str:
        prefix = CATEGORY_TAG_PREFIX_TR.get(self.category, self.category.value)
        return f"[{prefix} {self.sequential_index}]"

    def format_label(self, label_format: str = "standard") -> str:
        """Render entity pseudonym in user's preferred format (`standard`, `llm`, or `block`)."""
        if label_format == "block":
            return "████████"
        if label_format == "llm":
            tr_ascii = str.maketrans("ÇĞİÖŞÜçğıöşü ", "CGIOSUcgiosu_")
            prefix = CATEGORY_TAG_PREFIX_TR.get(self.category, self.category.value).translate(tr_ascii).upper()
            return f"<{prefix}_{self.sequential_index}>"
        return self.label
