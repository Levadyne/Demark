"""Sprint 4 Verification Tests: Modular Component Frontend, Local Auth & Persistent Profile Onboarding, Bridge & CLI."""

from pathlib import Path

from apps.cli.main import main as cli_main
from apps.desktop.bridge import LevadyneDesktopBridge
from apps.desktop.frontend.renderer import build_desktop_html
from apps.desktop.user_store import LocalUserStore
from benchmarks.evaluate import DATASETS_DIR
from levadyne_core.pipeline import LevadynePipeline
from levadyne_core.schemas.entities import AdjudicationResponse, EntityCategory, VerifiedEntity


class _MockRuntime:
    @property
    def model_name(self) -> str:
        return "mock-single-channel"

    def adjudicate_window(self, system_prompt: str, user_prompt: str) -> AdjudicationResponse:
        return AdjudicationResponse(
            verified_entities=[
                VerifiedEntity(exact_text="Mehmet Özdemir", root_surface="Mehmet Özdemir", category=EntityCategory.PERSON, canonical_name="Mehmet Özdemir"),
                VerifiedEntity(exact_text="Kemal Arslan", root_surface="Kemal Arslan", category=EntityCategory.PERSON, canonical_name="Kemal Arslan"),
            ]
        )

    def close(self) -> None:
        pass


def test_modular_monochrome_frontend_bundles_variables_components_and_views(tmp_path: Path) -> None:
    store = LocalUserStore(store_path=tmp_path / "users.json")
    html = build_desktop_html(user_store=store)
    assert "--btn-h-lg: 52px;" in html
    assert "LV.Components.Button" in html
    assert "LV.Components.Toggle" in html
    assert "LV.Components.SectionHeader" in html
    assert "LV.Components.PageHeader" in html
    assert "LV.Components.PageRail" in html
    assert "LV.Components.Modal" in html
    assert "LV.Components.Dropdown" in html
    assert "LV.Components.Alert" in html
    assert "LV.Components.TopBar" in html
    assert "LV.Views.Settings" in html
    assert "__DEMARK_LOGO_SVG__" in html
    assert "DEMARK — by LEVADYNE" in html
    assert "LV.Views.Login" in html
    assert "LV.Views.Onboarding" in html
    assert "LV.Views.Workspace" in html
    assert "LV.Views.Review" in html
    assert "Akademik Nitel Araştırma" in html
    assert "Hukuk ve Mevzuat" in html


def test_local_auth_one_time_onboarding_and_topbar_profile_switch(tmp_path: Path) -> None:
    store = LocalUserStore(store_path=tmp_path / "users.json")
    bridge = LevadyneDesktopBridge(
        pipeline=LevadynePipeline(reasoning_runtime=_MockRuntime()),
        user_store=store,
    )

    # 1. Register -> default_profile_id is None (triggers one-time onboarding!)
    reg = bridge.register_user("beytullah", "Beytullah Erden", "secret1234")
    assert reg["ok"] is True
    assert reg["user"]["default_profile_id"] is None
    assert reg["user"]["initials"] == "BE"

    # 2. Complete onboarding with 'legal' -> persisted permanently
    prof = bridge.set_user_profile("legal")
    assert prof["ok"] is True
    assert prof["user"]["default_profile_id"] == "legal"

    # 3. Logout and re-login -> default_profile_id is already 'legal' (skips onboarding!)
    bridge.logout_user()
    login = bridge.login_user("beytullah", "secret1234")
    assert login["ok"] is True
    assert login["user"]["default_profile_id"] == "legal"

    # 4. Wrong password MUST be rejected
    bad = bridge.login_user("beytullah", "wrongpass")
    assert bad["ok"] is False

    # 5. Switch profile via Settings -> persisted as 'academic'
    switched = bridge.set_user_profile("academic")
    assert switched["ok"] is True
    assert switched["user"]["default_profile_id"] == "academic"

    # 6. Multi-user management: create second local user, list, update name, delete non-active user
    created = bridge.create_local_user("selin", "Selin Kaya", "pass5678")
    assert created["ok"] is True
    assert len(created["users"]) == 2
    # Active user cannot be deleted
    self_del = bridge.delete_local_user("beytullah")
    assert self_del["ok"] is False
    # Secondary user can be deleted
    del_res = bridge.delete_local_user("selin")
    assert del_res["ok"] is True
    assert len(del_res["users"]) == 1

    # 7. User preferences & local audit history persistence
    pref_res = bridge.update_preferences(label_format="llm", always_mask=["Proje Atlas"], never_mask=["Maslach"])
    assert pref_res["ok"] is True
    assert pref_res["user"]["preferences"]["label_format"] == "llm"
    assert pref_res["user"]["preferences"]["always_mask"] == ["Proje Atlas"]
    assert bridge.list_history()["ok"] is True
    assert bridge.clear_history()["ok"] is True


def test_desktop_bridge_single_channel_async_job(tmp_path: Path) -> None:
    bridge = LevadyneDesktopBridge(
        pipeline=LevadynePipeline(reasoning_runtime=_MockRuntime()),
        user_store=LocalUserStore(store_path=tmp_path / "users.json"),
    )
    pol_res = bridge.get_policies()
    assert pol_res["ok"] is True
    assert len(pol_res["policies"]) == 4

    start_res = bridge.start_job_for_path(
        file_path=str(DATASETS_DIR / "legal_litigation.txt"),
        profile_id="legal",
        enabled_categories=["PERSON", "ORGANIZATION", "NATIONAL_ID", "FINANCIAL_ID", "PHONE", "EMAIL_WEB", "PROTOCOL_CASE_NO"],
        enabled_protection_rules=["legal_statutes", "court_precedents"],
    )
    assert start_res["started"] is True

    if bridge._worker_thread is not None:
        bridge._worker_thread.join(timeout=20.0)

    state = bridge.serialize_current_state()
    assert state["ok"] is True
    assert state["profile_id"] == "legal"
    assert state["verification"]["verification_passed"] is True
    assert state["total_pages"] >= 1
    assert len(state["entities"]) >= 6


def test_batch_cli_processes_document_end_to_end(tmp_path: Path) -> None:
    mock_pipeline = LevadynePipeline(reasoning_runtime=_MockRuntime())
    rc = cli_main(
        [
            "--input", str(DATASETS_DIR / "healthcare_epicrisis.txt"),
            "--output", str(tmp_path),
            "--profile", "healthcare",
        ],
        pipeline=mock_pipeline,
    )
    assert rc == 0
    out_dir = tmp_path / "healthcare_epicrisis_Anonim"
    assert (out_dir / "healthcare_epicrisis_Maskeli.txt").is_file()
    assert (out_dir / "healthcare_epicrisis_Esleme_Anahtari.json").is_file()
    assert (out_dir / "healthcare_epicrisis_Denetim_Raporu.md").is_file()
    assert (out_dir / "healthcare_epicrisis_Audit_Manifest.json").is_file()
