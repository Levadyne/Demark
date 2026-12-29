"""Enterprise Local REST API & AI Privacy Proxy for LEVADYNE Core v2 (`apps/api/server.py`).

Endpoints:
- GET  /v1/health     : Liveness check
- GET  /v1/policies   : List all 4 domain YAML policies
- POST /v1/anonymize  : Mask raw text and return masked_text + reversible MappingKeyPayload + AuditReport
- POST /v1/unmask     : Restore original values from LLM/cloud response using MappingKeyPayload
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from levadyne_core.pipeline import LevadynePipeline
from levadyne_core.policies.loader import list_all_policies
from levadyne_core.renderers.exporter import (
    apply_replacements_to_text,
    build_mapping_key,
    unmask_text,
)
from levadyne_core.resolution.entity_graph import build_replacement_map
from levadyne_core.schemas.entities import EntityCategory
from levadyne_core.schemas.policy import DomainProfileId, RuntimePolicyOverride
from levadyne_core.schemas.report import AuditReport, MappingKeyPayload


class AnonymizeTextRequest(BaseModel):
    text: str
    profile_id: DomainProfileId = DomainProfileId.CORPORATE
    enabled_categories: list[EntityCategory] = Field(default_factory=list)


class AnonymizeTextResponse(BaseModel):
    masked_text: str
    mapping_key: MappingKeyPayload
    audit_report: AuditReport


class UnmaskTextRequest(BaseModel):
    masked_text: str
    mapping_key: MappingKeyPayload


class UnmaskTextResponse(BaseModel):
    restored_text: str


def create_app():
    """Create FastAPI application instance (imports FastAPI lazily so core SDK stays lightweight)."""
    from fastapi import FastAPI

    app = FastAPI(
        title="DEMARK by LEVADYNE — Local Air-Gapped API & AI Privacy Proxy",
        version="1.0.0",
    )
    pipeline = LevadynePipeline()

    @app.get("/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "product": "demark", "engine": "levadyne-core"}

    @app.get("/v1/policies")
    def get_policies() -> list[dict]:
        return [p.model_dump(mode="json") for p in list_all_policies()]

    @app.post("/v1/anonymize", response_model=AnonymizeTextResponse)
    def anonymize_text(req: AnonymizeTextRequest) -> AnonymizeTextResponse:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", encoding="utf-8", delete=False) as tf:
            tf.write(req.text)
            tmp_path = Path(tf.name)
        try:
            override = RuntimePolicyOverride(
                profile_id=req.profile_id,
                enabled_categories=req.enabled_categories,
            )
            doc, report = pipeline.process(tmp_path, override=override)
            rep_map = build_replacement_map(report.entities)
            masked_lines = [
                apply_replacements_to_text(b.canonical_text, b.block_id, rep_map) for b in doc.blocks
            ]
            return AnonymizeTextResponse(
                masked_text="\n".join(masked_lines),
                mapping_key=build_mapping_key(report),
                audit_report=report,
            )
        finally:
            tmp_path.unlink(missing_ok=True)

    @app.post("/v1/unmask", response_model=UnmaskTextResponse)
    def unmask_endpoint(req: UnmaskTextRequest) -> UnmaskTextResponse:
        return UnmaskTextResponse(restored_text=unmask_text(req.masked_text, req.mapping_key))

    return app
