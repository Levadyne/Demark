"""Layer 1A: High-Recall Deterministic PII Detector for LEVADYNE Core v2.

Handles all structured PII patterns with zero Unicode apostrophe fragility
(operates on Layer 0 canonical text where all apostrophe variants are normalized to `'`).

Categories:
- NATIONAL_ID: TCKN (Mod-10 checksum OR label/table context), VKN (10-digit tax ID in context)
- FINANCIAL_ID: IBAN (MOD-97 checksum OR formatted TR24)
- PHONE: Turkey mobile/landline & international formats including parentheses, hyphens, and Turkish case suffixes
- EMAIL_WEB: Emails and URLs
- DATE_TIME: Numeric, day-month-year, month-year, and year-month Turkish dates (including inflected suffixes)
- PROTOCOL_CASE_NO: Ethics approval, hospital protocol/barcode, court Esas/Karar numbers
- LICENSE_PLATE: Turkish vehicle plates
"""

from __future__ import annotations

import re

from levadyne_core.ingestion.unicode_norm import tr_lower
from levadyne_core.schemas.document import CanonicalDocumentIR, DocumentBlock
from levadyne_core.schemas.entities import CandidateMention, EntityCategory, TextSpan

# ============================================================================
# Mathematical Checksum Validators
# ============================================================================


def is_valid_tckn(raw: str) -> bool:
    digits = re.sub(r"\D", "", raw)
    if len(digits) != 11 or digits[0] == "0":
        return False
    d = [int(c) for c in digits]
    odd_sum = d[0] + d[2] + d[4] + d[6] + d[8]
    even_sum = d[1] + d[3] + d[5] + d[7]
    if ((odd_sum * 7) - even_sum) % 10 != d[9]:
        return False
    if sum(d[:10]) % 10 != d[10]:
        return False
    return True


def is_valid_iban(raw: str) -> bool:
    cleaned = re.sub(r"[\s\-]", "", raw).upper()
    if not cleaned.startswith("TR") or len(cleaned) != 26:
        return False
    rearranged = cleaned[4:] + cleaned[:4]
    numeric = "".join(str(ord(c) - ord("A") + 10) if c.isalpha() else c for c in rearranged)
    try:
        return int(numeric) % 97 == 1
    except ValueError:
        return False


def is_formatted_tr_iban(raw: str) -> bool:
    cleaned = re.sub(r"[\s\-]", "", raw).upper()
    return bool(re.match(r"^TR\d{24}$", cleaned))


# ============================================================================
# Compiled Regexes (Turkish Inflection & Parenthesis/Hyphen Resilient)
# ============================================================================

# Phone: supports +90 (544) 819-33-05, 0532 418 72 94, 0222 239 29 79'dan, +905321234567
RE_PHONE = re.compile(
    r"(?<!\d)(?:"
    r"(?:\+90|0090|0)[\s\-\.]*\(?[2-5]\d{2}\)?[\s\-\.]*\d{3}[\s\-\.]*\d{2}[\s\-\.]*\d{2}"
    r"|"
    r"\+\d{1,3}[\s\-\.]*\(?\d{2,4}\)?[\s\-\.]*\d{3,4}[\s\-\.]*\d{2,4}"
    r")(?!\d)",
)

RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
RE_URL = re.compile(r"(?<!\w)(?:https?://|www\.)[^\s/$.?#].[^\s]*", re.IGNORECASE)

RE_TCKN = re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)")
RE_VKN = re.compile(
    r"\b(?:VKN|Vergi\s+(?:Kimlik\s+)?No|Vergi\s+Numarası)\s*[:.\-]?\s*(\d{10})\b",
    re.IGNORECASE,
)
RE_IBAN = re.compile(r"\bTR\d{2}(?:[\s\-]*\d{4}){5}[\s\-]*\d{2}\b", re.IGNORECASE)

RE_PLATE = re.compile(r"(?<!\w)(?:0[1-9]|[1-7][0-9]|8[01])\s+[A-Z]{1,3}\s+\d{2,4}(?!\w)")

# Protocol / Ethics / Hospital Barcode / Court Esas & Karar Numbers
RE_PROTOCOL_LABELED = re.compile(
    r"\b(?:(?:Etik\s+Kurul|Klinik\s+Araştırma|Hasta|Dosya)?\s*"
    r"(?:Protokol|Dosya|Kayıt|Hasta|Barkod|Belge|Evrak|Onay|Karar|Başvuru|Esas)\s+"
    r"(?:No|Numarası|Nu|Sayısı|Kodu)\.?\s*[:.\-]?\s*"
    r"([A-Za-z0-9][A-Za-z0-9/\-]*\d[A-Za-z0-9/\-]*(?:\s+[EK]\.)?))",
    re.IGNORECASE,
)
RE_PROTOCOL_STANDALONE = re.compile(
    r"(?<!\d)(?:(?:[A-Z]{2,5}-)?(?:19|20)\d{2}/\d{2,6}(?:-[A-Za-z0-9]+)?(?:\s+[EK]\.)?)(?!\d)"
)

TR_MONTHS = (
    r"(?:Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık)"
)

# Dates: intentionally allow trailing Turkish apostrophe suffixes ('da, 'te, 'de, 'den) without breaking match!
RE_DATE_NUMERIC = re.compile(
    r"(?<!\d)(?:0?[1-9]|[12]\d|3[01])[./\-](?:0?[1-9]|1[0-2])[./\-](?:19|20)\d{2}(?!\d)"
)
RE_DATE_DMY_TEXT = re.compile(
    rf"(?<!\d)(?:0?[1-9]|[12]\d|3[01])\s+{TR_MONTHS}\s+(?:19|20)\d{{2}}(?!\d)",
    re.IGNORECASE,
)
RE_DATE_MY_TEXT = re.compile(
    rf"(?<!\w){TR_MONTHS}\s+(?:19|20)\d{{2}}(?!\d)",
    re.IGNORECASE,
)
RE_DATE_YM_TEXT = re.compile(
    rf"(?<!\d)(?:19|20)\d{{2}}\s+{TR_MONTHS}(?!\w)",
    re.IGNORECASE,
)

TCKN_CONTEXT_CUES = ("t.c.", "t.c", "tc ", "tckn", "kimlik", "onam formu")


def _emit(
    block_id: str,
    start: int,
    end: int,
    surface: str,
    category: EntityCategory,
    source: str,
    confidence: float,
) -> CandidateMention:
    return CandidateMention(
        span=TextSpan(block_id=block_id, start=start, end=end),
        surface=surface,
        category=category,
        source=source,
        confidence=confidence,
    )


def scan_block_deterministic(block: DocumentBlock) -> list[CandidateMention]:
    """Scan a single canonical DocumentBlock for all deterministic PII patterns."""
    text = block.canonical_text
    if not text.strip():
        return []

    out: list[CandidateMention] = []
    bid = block.block_id

    # Gather table header / left label context if inside a table cell
    table_ctx = ""
    if block.table_coord is not None:
        parts = [p for p in (block.table_coord.header_text, block.table_coord.left_label_text) if p]
        table_ctx = tr_lower(" ".join(parts))

    # 1. Emails & URLs
    for m in RE_EMAIL.finditer(text):
        out.append(_emit(bid, m.start(), m.end(), m.group(0), EntityCategory.EMAIL_WEB, "deterministic:email", 0.99))

    for m in RE_URL.finditer(text):
        out.append(_emit(bid, m.start(), m.end(), m.group(0), EntityCategory.EMAIL_WEB, "deterministic:url", 0.98))

    # 2. IBAN
    for m in RE_IBAN.finditer(text):
        surf = m.group(0)
        if is_valid_iban(surf) or is_formatted_tr_iban(surf):
            conf = 0.99 if is_valid_iban(surf) else 0.95
            out.append(_emit(bid, m.start(), m.end(), surf, EntityCategory.FINANCIAL_ID, "deterministic:iban", conf))

    # 3. Phones
    for m in RE_PHONE.finditer(text):
        surf = m.group(0).strip()
        digits = re.sub(r"\D", "", surf)
        if 10 <= len(digits) <= 13:
            out.append(_emit(bid, m.start(), m.end(), surf, EntityCategory.PHONE, "deterministic:phone", 0.98))

    # 4. VKN (10-digit tax ID with explicit label)
    for m in RE_VKN.finditer(text):
        out.append(_emit(bid, m.start(1), m.end(1), m.group(1), EntityCategory.NATIONAL_ID, "deterministic:vkn", 0.97))

    # 5. TCKN (Mod-10 valid OR explicit context cue in nearby text or table header)
    for m in RE_TCKN.finditer(text):
        surf = m.group(0)
        # Skip if overlapped with an already detected phone or IBAN
        if any(not (m.end() <= existing.span.start or m.start() >= existing.span.end) for existing in out):
            continue
        ctx_window = tr_lower(text[max(0, m.start() - 55) : min(len(text), m.end() + 25)])
        has_cue = any(cue in ctx_window or cue in table_ctx for cue in TCKN_CONTEXT_CUES)
        if is_valid_tckn(surf):
            out.append(_emit(bid, m.start(), m.end(), surf, EntityCategory.NATIONAL_ID, "deterministic:tckn_checksum", 0.99))
        elif has_cue:
            out.append(_emit(bid, m.start(), m.end(), surf, EntityCategory.NATIONAL_ID, "deterministic:tckn_context", 0.94))

    # 6. Dates (Numeric, DMY, MY, YM)
    date_spans: list[tuple[int, int]] = []

    def _add_date(s: int, e: int, surf: str, src: str) -> None:
        if any(not (e <= ds or s >= de) for ds, de in date_spans):
            return
        date_spans.append((s, e))
        out.append(_emit(bid, s, e, surf, EntityCategory.DATE_TIME, src, 0.97))

    for m in RE_DATE_DMY_TEXT.finditer(text):
        _add_date(m.start(), m.end(), m.group(0), "deterministic:date_dmy")
    for m in RE_DATE_NUMERIC.finditer(text):
        _add_date(m.start(), m.end(), m.group(0), "deterministic:date_numeric")
    for m in RE_DATE_MY_TEXT.finditer(text):
        _add_date(m.start(), m.end(), m.group(0), "deterministic:date_my")
    for m in RE_DATE_YM_TEXT.finditer(text):
        _add_date(m.start(), m.end(), m.group(0), "deterministic:date_ym")

    # 7. Protocol / Case / Ethics / Barcode Numbers
    proto_spans: list[tuple[int, int]] = []
    for m in RE_PROTOCOL_LABELED.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(not (e <= ds or s >= de) for ds, de in date_spans):
            continue
        proto_spans.append((s, e))
        out.append(_emit(bid, s, e, m.group(1), EntityCategory.PROTOCOL_CASE_NO, "deterministic:protocol_labeled", 0.97))

    for m in RE_PROTOCOL_STANDALONE.finditer(text):
        s, e = m.start(), m.end()
        if any(not (e <= ps or s >= pe) for ps, pe in proto_spans):
            continue
        if any(not (e <= ds or s >= de) for ds, de in date_spans):
            continue
        out.append(_emit(bid, s, e, m.group(0), EntityCategory.PROTOCOL_CASE_NO, "deterministic:protocol_code", 0.95))

    # 8. Turkish Vehicle License Plates
    for m in RE_PLATE.finditer(text):
        out.append(_emit(bid, m.start(), m.end(), m.group(0), EntityCategory.LICENSE_PLATE, "deterministic:plate", 0.92))

    return out


def scan_document_deterministic(doc: CanonicalDocumentIR) -> list[CandidateMention]:
    """Scan all blocks in a CanonicalDocumentIR for deterministic PII."""
    candidates: list[CandidateMention] = []
    for blk in doc.blocks:
        candidates.extend(scan_block_deterministic(blk))
    return candidates
