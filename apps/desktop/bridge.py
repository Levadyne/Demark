"""Async Python <-> JS IPC Bridge for LEVADYNE Desktop App (`apps/desktop/bridge.py`)."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import webview

from apps.desktop.user_store import LocalUserStore
from levadyne_core.pipeline import LevadynePipeline
from levadyne_core.policies.loader import list_all_policies, load_policy
from levadyne_core.renderers.exporter import export_package
from levadyne_core.renderers.pdf_redactor import render_redacted_pdf_page_b64
from levadyne_core.resolution.entity_graph import build_replacement_map
from levadyne_core.schemas.document import CanonicalDocumentIR
from levadyne_core.schemas.entities import CATEGORY_DISPLAY_TR, EntityCategory, VerifiedEntity
from levadyne_core.schemas.policy import DomainProfileId, RuntimePolicyOverride
from levadyne_core.schemas.report import AuditReport, PipelineProgressEvent


class LevadyneDesktopBridge:
    """Exposed as `window.pywebview.api` inside the monochrome desktop window."""

    def __init__(
        self,
        pipeline: Optional[LevadynePipeline] = None,
        user_store: Optional[LocalUserStore] = None,
    ) -> None:
        self._window: Optional[webview.Window] = None
        self._pipeline = pipeline or LevadynePipeline(keep_runtime_warm=True)
        self._user_store = user_store or LocalUserStore()
        self._cancel_event: Optional[threading.Event] = None
        self._worker_thread: Optional[threading.Thread] = None

        self.current_user: Optional[dict[str, Any]] = None
        self.current_file_path: Optional[Path] = None
        self.current_doc: Optional[CanonicalDocumentIR] = None
        self.current_report: Optional[AuditReport] = None

    def set_window(self, window: webview.Window) -> None:
        self._window = window

    # ========================================================================
    # Local Auth & Persistent User Profile IPC
    # ========================================================================

    def get_auth_bootstrap(self) -> dict[str, Any]:
        """Return initial auth metadata (whether any account exists + last username)."""
        return {
            "ok": True,
            "has_users": self._user_store.has_any_users(),
            "last_username": self._user_store.get_last_username(),
            "current_user": self.current_user,
        }

    def register_user(self, username: str, display_name: str, password: str) -> dict[str, Any]:
        res = self._user_store.register(username, display_name, password)
        if res.get("ok"):
            self.current_user = res["user"]
        return res

    def login_user(self, username: str, password: str) -> dict[str, Any]:
        res = self._user_store.authenticate(username, password)
        if res.get("ok"):
            self.current_user = res["user"]
        return res

    def logout_user(self) -> dict[str, Any]:
        self.cancel_job()
        self.current_user = None
        self.current_doc = None
        self.current_report = None
        return {"ok": True}

    def set_user_profile(self, profile_id: str) -> dict[str, Any]:
        if not self.current_user:
            return {"ok": False, "error": "Aktif oturum bulunamadı."}
        res = self._user_store.set_user_profile(self.current_user["username"], profile_id)
        if res.get("ok"):
            self.current_user = res["user"]
        return res

    def list_users(self) -> dict[str, Any]:
        return {"ok": True, "users": self._user_store.list_users()}

    def update_profile_name(self, display_name: str) -> dict[str, Any]:
        if not self.current_user:
            return {"ok": False, "error": "Aktif oturum bulunamadı."}
        res = self._user_store.update_display_name(self.current_user["username"], display_name)
        if res.get("ok"):
            self.current_user = res["user"]
        return res

    def change_password(self, current_password: str, new_password: str) -> dict[str, Any]:
        if not self.current_user:
            return {"ok": False, "error": "Aktif oturum bulunamadı."}
        return self._user_store.change_password(self.current_user["username"], current_password, new_password)

    def create_local_user(self, username: str, display_name: str, password: str) -> dict[str, Any]:
        res = self._user_store.register(username, display_name, password)
        if res.get("ok"):
            return {"ok": True, "user": res["user"], "users": self._user_store.list_users()}
        return res

    def delete_local_user(self, username: str) -> dict[str, Any]:
        if not self.current_user:
            return {"ok": False, "error": "Aktif oturum bulunamadı."}
        return self._user_store.delete_user(username, self.current_user["username"])

    def update_preferences(
        self,
        label_format: Optional[str] = None,
        always_mask: Optional[list[str]] = None,
        never_mask: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        if not self.current_user:
            return {"ok": False, "error": "Aktif oturum bulunamadı."}
        res = self._user_store.update_preferences(
            self.current_user["username"],
            label_format=label_format,
            always_mask=always_mask,
            never_mask=never_mask,
        )
        if res.get("ok"):
            self.current_user = res["user"]
        return res

    def list_history(self) -> dict[str, Any]:
        return {"ok": True, "history": self._user_store.list_history()}

    def clear_history(self) -> dict[str, Any]:
        return self._user_store.clear_history()

    def get_policies(self) -> dict[str, Any]:
        """Return all 4 vertical policies for Screen 1 & Screen 2 dynamic configuration."""
        policies = list_all_policies()
        return {
            "ok": True,
            "policies": [p.model_dump(mode="json") for p in policies],
        }

    def start_document_job(
        self,
        profile_id: str,
        enabled_categories: list[str],
        enabled_protection_rules: list[str],
    ) -> dict[str, Any]:
        """Open native file dialog and launch asynchronous background analysis."""
        if not self._window:
            return {"started": False, "error": "Pencere hazır değil."}

        open_mode = getattr(getattr(webview, "FileDialog", None), "OPEN", getattr(webview, "OPEN_DIALOG", 10))
        selected = self._window.create_file_dialog(
            open_mode,
            allow_multiple=False,
            file_types=(
                "Desteklenen Belgeler (*.docx;*.pdf;*.txt)",
                "Word Belgesi (*.docx)",
                "PDF Belgesi (*.pdf)",
                "Metin Dosyası (*.txt)",
            ),
        )
        if not selected:
            return {"started": False}

        file_path = selected[0] if isinstance(selected, (list, tuple)) else str(selected)
        return self.start_job_for_path(
            file_path=file_path,
            profile_id=profile_id,
            enabled_categories=enabled_categories,
            enabled_protection_rules=enabled_protection_rules,
        )

    def start_job_for_path(
        self,
        file_path: str,
        profile_id: str,
        enabled_categories: list[str],
        enabled_protection_rules: list[str],
    ) -> dict[str, Any]:
        """Start asynchronous single-channel analysis on a given path."""
        self.cancel_job()
        self._cancel_event = threading.Event()
        self.current_file_path = Path(file_path)

        prefs = (self.current_user or {}).get("preferences") or {}
        override = RuntimePolicyOverride(
            profile_id=DomainProfileId(profile_id),
            enabled_categories=[EntityCategory(c) for c in enabled_categories],
            enabled_protection_rules=enabled_protection_rules,
            label_format=str(prefs.get("label_format") or "standard"),
            always_mask=list(prefs.get("always_mask") or []),
            never_mask=list(prefs.get("never_mask") or []),
        )

        def _on_progress(evt: PipelineProgressEvent) -> None:
            if self._window:
                js_payload = json.dumps(evt.model_dump(mode="json"), ensure_ascii=False)
                try:
                    self._window.evaluate_js(f"window.__onPipelineProgress({js_payload})")
                except Exception:
                    pass

        def _run() -> None:
            try:
                doc, report = self._pipeline.process(
                    file_path=file_path,
                    override=override,
                    cancel_event=self._cancel_event,
                    on_progress=_on_progress,
                )
                if self._cancel_event and self._cancel_event.is_set():
                    self._notify_complete({"ok": False, "error": "cancelled"})
                    return
                self.current_doc = doc
                self.current_report = report

                # Record privacy-safe local audit history (metadata only, zero document text)
                pol = load_policy(report.profile_id)
                self._user_store.add_history_entry(
                    {
                        "timestamp": datetime.now().strftime("%d.%m.%Y %H:%M"),
                        "filename": doc.filename,
                        "profile_title": pol.title_tr,
                        "username": self.current_user["username"] if self.current_user else "yerel",
                        "display_name": self.current_user["display_name"] if self.current_user else "Yerel",
                        "entity_count": len(report.entities),
                        "verified": bool(report.verification and report.verification.verification_passed),
                        "elapsed_seconds": report.elapsed_seconds,
                    }
                )
                self._notify_complete(self.serialize_current_state())
            except Exception as exc:
                self._notify_complete({"ok": False, "error": str(exc)})

        self._worker_thread = threading.Thread(target=_run, daemon=True)
        self._worker_thread.start()
        return {"started": True}

    def _notify_complete(self, payload: dict[str, Any]) -> None:
        if self._window:
            js_payload = json.dumps(payload, ensure_ascii=False)
            try:
                self._window.evaluate_js(f"window.__onPipelineComplete({js_payload})")
            except Exception:
                pass

    def cancel_job(self) -> dict[str, Any]:
        if self._cancel_event is not None:
            self._cancel_event.set()
        return {"ok": True}

    def toggle_entity(self, entity_id: str, is_active: bool) -> dict[str, Any]:
        if not self.current_report:
            return {"ok": False}
        for node in self.current_report.entities:
            if node.entity_id == entity_id:
                node.is_active = bool(is_active)
                break
        return self.serialize_current_state()

    def resolve_ambiguous(self, ref_id: str, target_canonical_name: str) -> dict[str, Any]:
        """Resolve a 2x same-name collision from Review Queue and bind it to the chosen EntityNode."""
        if not self.current_report:
            return {"ok": False}
        target_amb = None
        for amb in self.current_report.ambiguous_references:
            if amb.ref_id == ref_id:
                target_amb = amb
                break
        if target_amb is None:
            return self.serialize_current_state()

        for node in self.current_report.entities:
            if node.canonical_name == target_canonical_name:
                if target_amb.span is not None:
                    node.mentions.append(
                        VerifiedEntity(
                            exact_text=target_amb.exact_text,
                            root_surface=target_amb.exact_text,
                            category=node.category,
                            canonical_id=node.entity_id,
                            canonical_name=node.canonical_name,
                            confidence=1.0,
                            span=target_amb.span,
                        )
                    )
                break

        self.current_report.ambiguous_references = [
            a for a in self.current_report.ambiguous_references if a.ref_id != ref_id
        ]
        return self.serialize_current_state()

    def export_package(self, passphrase: str = "") -> dict[str, Any]:
        if not self.current_doc or not self.current_report or not self._window:
            return {"ok": False, "error": "Dışa aktarılacak aktif analiz bulunamadı."}

        folder_mode = getattr(getattr(webview, "FileDialog", None), "FOLDER", getattr(webview, "FOLDER_DIALOG", 20))
        default_dir = str(self.current_file_path.parent) if self.current_file_path else ""
        selected = self._window.create_file_dialog(folder_mode, directory=default_dir)
        if not selected:
            return {"ok": False}

        target_dir = selected[0] if isinstance(selected, (list, tuple)) else str(selected)
        label_format = str(((self.current_user or {}).get("preferences") or {}).get("label_format") or "standard")
        try:
            out_folder = export_package(
                doc=self.current_doc,
                report=self.current_report,
                output_parent_dir=Path(target_dir),
                source_file_path=self.current_file_path,
                passphrase=passphrase.strip() or None,
                label_format=label_format,
            )
            return {"ok": True, "folder": str(out_folder)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_folder(self, folder_path: str) -> dict[str, Any]:
        try:
            if hasattr(os, "startfile") and Path(folder_path).exists():
                os.startfile(folder_path)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def get_pdf_page_image(self, page_number: int = 1) -> dict[str, Any]:
        """Render the live visually redacted original PDF page for the Review screen."""
        if (
            not self.current_doc
            or not self.current_report
            or not self.current_file_path
            or self.current_doc.source_format != ".pdf"
            or not self.current_file_path.is_file()
        ):
            return {"ok": False, "error": "PDF kaynağı bulunamadı."}
        try:
            data_url = render_redacted_pdf_page_b64(
                source_pdf_path=self.current_file_path,
                doc=self.current_doc,
                nodes=self.current_report.entities,
                page_number=int(page_number),
            )
            return {"ok": True, "page_number": int(page_number), "data_url": data_url}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def serialize_current_state(self) -> dict[str, Any]:
        if not self.current_doc or not self.current_report:
            return {"ok": False}

        label_format = str(((self.current_user or {}).get("preferences") or {}).get("label_format") or "standard")
        pol = load_policy(self.current_report.profile_id)
        rep_map = build_replacement_map(self.current_report.entities, label_format=label_format)

        spans_by_block: dict[str, list[dict[str, Any]]] = {}
        serialized_entities: list[dict[str, Any]] = []

        for node in self.current_report.entities:
            cat_disp = CATEGORY_DISPLAY_TR.get(node.category, node.category.value)
            serialized_entities.append(
                {
                    "entity_id": node.entity_id,
                    "category": node.category.value,
                    "category_display": cat_disp,
                    "label": node.format_label(label_format),
                    "canonical_name": node.canonical_name,
                    "count": len(node.mentions),
                    "is_active": node.is_active,
                }
            )
            if node.is_active:
                for m in node.mentions:
                    if m.span is None:
                        continue
                    key = f"{m.span.block_id}:{m.span.start}:{m.span.end}"
                    rep_str = rep_map.get(key)
                    if rep_str:
                        spans_by_block.setdefault(m.span.block_id, []).append(
                            {
                                "start": m.span.start,
                                "end": m.span.end,
                                "original": m.exact_text,
                                "replacement": rep_str,
                                "entity_id": node.entity_id,
                                "category_display": cat_disp,
                            }
                        )

        for bid in spans_by_block:
            spans_by_block[bid].sort(key=lambda s: s["start"])

        has_native_pages = any(b.page_number is not None for b in self.current_doc.blocks)
        blocks_out: list[dict[str, Any]] = []
        v_page = 1
        v_chars = 0
        for b in self.current_doc.blocks:
            if has_native_pages:
                pnum = b.page_number or 1
            else:
                if v_chars > 0 and v_chars + len(b.canonical_text) > 2400:
                    v_page += 1
                    v_chars = 0
                pnum = v_page
                v_chars += len(b.canonical_text) + 40

            blocks_out.append(
                {
                    "block_id": b.block_id,
                    "kind": b.kind.value,
                    "page_number": pnum,
                    "table_coord": (
                        {
                            "table_index": b.table_coord.table_index,
                            "row_index": b.table_coord.row_index,
                            "col_index": b.table_coord.col_index,
                        }
                        if b.table_coord
                        else None
                    ),
                    "text": b.canonical_text,
                    "spans": spans_by_block.get(b.block_id, []),
                }
            )

        total_pages = (
            max(self.current_doc.page_count, max((b["page_number"] for b in blocks_out), default=1))
            if self.current_doc.source_format == ".pdf"
            else max((b["page_number"] for b in blocks_out), default=1)
        )

        return {
            "ok": True,
            "filename": self.current_doc.filename,
            "is_pdf": self.current_doc.source_format == ".pdf",
            "profile_id": self.current_report.profile_id.value,
            "profile_title": pol.title_tr,
            "elapsed_seconds": self.current_report.elapsed_seconds,
            "total_pages": total_pages,
            "verification": (
                self.current_report.verification.model_dump(mode="json")
                if self.current_report.verification
                else None
            ),
            "blocks": blocks_out,
            "entities": serialized_entities,
            "ambiguous": [a.model_dump(mode="json") for a in self.current_report.ambiguous_references],
            "indirect_risks": [r.model_dump(mode="json") for r in self.current_report.indirect_risks],
        }
