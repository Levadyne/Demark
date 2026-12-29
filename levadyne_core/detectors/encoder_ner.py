"""Layer 1B: Model A — Fast Bidirectional Encoder Adapter (ONNX Runtime).

Provides a clean, model-agnostic `BaseEncoderDetector` interface so LEVADYNE Core v2
can run either:
- `BerturkOnnxEncoder`: Embedded quantized Turkish BERT-NER ONNX Int8 (zero network, ~105 MB)
- `GlinerOnnxEncoder`: Future drop-in GLiNER-Multi-PII ONNX adapter (dynamic zero-shot labels)
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from levadyne_core.schemas.document import CanonicalDocumentIR, DocumentBlock
from levadyne_core.schemas.entities import CandidateMention, EntityCategory, TextSpan


class BaseEncoderDetector(ABC):
    """Abstract interface for fast Layer 1B Recall-Shield encoders."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable model identifier."""

    @abstractmethod
    def detect_block(
        self,
        block: DocumentBlock,
        categories: Optional[set[EntityCategory]] = None,
    ) -> list[CandidateMention]:
        """Return candidate entity mentions for a single canonical block."""

    def detect_document(
        self,
        doc: CanonicalDocumentIR,
        categories: Optional[set[EntityCategory]] = None,
    ) -> list[CandidateMention]:
        out: list[CandidateMention] = []
        for blk in doc.blocks:
            out.extend(self.detect_block(blk, categories=categories))
        return out


def _resolve_default_berturk_dir() -> Optional[Path]:
    """Locate bundled ONNX Int8 encoder weights in frozen PyInstaller or local `models/tr_ner_onnx`."""
    import sys

    meipass = getattr(sys, "_MEIPASS", None)
    repo_root = Path(__file__).resolve().parents[2]
    candidates = []
    if meipass:
        candidates.append(Path(meipass) / "models" / "tr_ner_onnx")
    candidates.append(repo_root / "models" / "tr_ner_onnx")
    for c in candidates:
        if (c / "model_int8.onnx").is_file() and (c / "tokenizer.json").is_file():
            return c
    return None


class BerturkOnnxEncoder(BaseEncoderDetector):
    """Fast CPU-optimized Turkish BERT-NER ONNX Int8 encoder (Recall Shield)."""

    _LABEL_MAP: dict[str, EntityCategory] = {
        "PER": EntityCategory.PERSON,
        "ORG": EntityCategory.ORGANIZATION,
        "LOC": EntityCategory.LOCATION,
    }

    def __init__(
        self,
        model_dir: Optional[Path] = None,
        max_seq_len: int = 512,
        stride: int = 64,
    ) -> None:
        resolved = model_dir or _resolve_default_berturk_dir()
        if resolved is None or not (resolved / "model_int8.onnx").is_file():
            raise FileNotFoundError(
                "BERTurk ONNX Int8 ağırlıkları bulunamadı. "
                "Lütfen `models/tr_ner_onnx/model_int8.onnx` dizinini kontrol edin."
            )
        self._model_dir = resolved
        self._max_seq_len = max_seq_len
        self._stride = min(stride, max(0, max_seq_len // 4))

        cfg = json.loads((resolved / "config.json").read_text(encoding="utf-8"))
        self._id2label: dict[int, str] = {int(k): v for k, v in cfg["id2label"].items()}

        self._tokenizer = Tokenizer.from_file(str(resolved / "tokenizer.json"))
        self._tokenizer.enable_truncation(max_length=max_seq_len, stride=self._stride)

        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session = ort.InferenceSession(
            str(resolved / "model_int8.onnx"),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self._input_names = {inp.name for inp in self._session.get_inputs()}

    @property
    def name(self) -> str:
        return "berturk-ner-onnx-int8"

    def _decode_encoding_chunk(
        self,
        encoding: object,
        text: str,
        block_id: str,
        categories: Optional[set[EntityCategory]],
    ) -> list[CandidateMention]:
        input_ids = np.array([encoding.ids], dtype=np.int64)  # type: ignore[attr-defined]
        attention_mask = np.array([encoding.attention_mask], dtype=np.int64)  # type: ignore[attr-defined]
        feed: dict[str, np.ndarray] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        if "token_type_ids" in self._input_names:
            feed["token_type_ids"] = np.array([encoding.type_ids], dtype=np.int64)  # type: ignore[attr-defined]

        logits = self._session.run(None, feed)[0][0]  # (seq_len, num_labels)
        shifted = logits - np.max(logits, axis=-1, keepdims=True)
        probs = np.exp(shifted) / np.sum(np.exp(shifted), axis=-1, keepdims=True)
        pred_ids = np.argmax(probs, axis=-1)

        offsets = encoding.offsets  # type: ignore[attr-defined]
        mentions: list[CandidateMention] = []

        cur_cat: Optional[EntityCategory] = None
        cur_start = -1
        cur_end = -1
        cur_scores: list[float] = []

        def flush() -> None:
            nonlocal cur_cat, cur_start, cur_end, cur_scores
            if cur_cat is None or cur_start < 0 or cur_end <= cur_start:
                cur_cat = None
                cur_start = -1
                cur_end = -1
                cur_scores = []
                return

            # Expand to full word boundary if subword ended mid-word (e.g. apostrophe suffix)
            end_pos = cur_end
            while end_pos < len(text) and (text[end_pos].isalnum() or text[end_pos] == "'"):
                end_pos += 1

            surf = text[cur_start:end_pos].strip(" .,;:()[]{}")
            if surf:
                rel_start = text.find(surf, cur_start, end_pos + 1)
                if rel_start >= 0:
                    s_pos = rel_start
                    e_pos = rel_start + len(surf)
                    if categories is None or cur_cat in categories:
                        mentions.append(
                            CandidateMention(
                                span=TextSpan(block_id=block_id, start=s_pos, end=e_pos),
                                surface=surf,
                                category=cur_cat,
                                source=f"encoder:{self.name}",
                                confidence=float(np.mean(cur_scores)) if cur_scores else 0.85,
                            )
                        )
            cur_cat = None
            cur_start = -1
            cur_end = -1
            cur_scores = []

        for idx, (tok_start, tok_end) in enumerate(offsets):
            if tok_start == 0 and tok_end == 0:
                continue
            label = self._id2label.get(int(pred_ids[idx]), "O")
            score = float(probs[idx, int(pred_ids[idx])])

            if label == "O":
                flush()
                continue

            prefix, _, tag = label.partition("-")
            cat = self._LABEL_MAP.get(tag)
            if cat is None:
                flush()
                continue

            if prefix == "B" or cur_cat != cat or tok_start > cur_end + 1:
                if cur_cat == cat and tok_start == cur_end:
                    cur_end = tok_end
                    cur_scores.append(score)
                else:
                    flush()
                    cur_cat = cat
                    cur_start = tok_start
                    cur_end = tok_end
                    cur_scores = [score]
            else:
                cur_end = tok_end
                cur_scores.append(score)

        flush()
        return mentions

    def detect_block(
        self,
        block: DocumentBlock,
        categories: Optional[set[EntityCategory]] = None,
    ) -> list[CandidateMention]:
        text = block.canonical_text
        if not text.strip():
            return []

        encoding = self._tokenizer.encode(text)
        chunks = [encoding, *list(encoding.overflowing)]

        best_by_span: dict[tuple[int, int, EntityCategory], CandidateMention] = {}
        for chunk in chunks:
            for cand in self._decode_encoding_chunk(chunk, text, block.block_id, categories):
                key = (cand.span.start, cand.span.end, cand.category)
                prev = best_by_span.get(key)
                if prev is None or cand.confidence > prev.confidence:
                    best_by_span[key] = cand

        return sorted(best_by_span.values(), key=lambda c: (c.span.start, -c.span.length))
