"""Layer 4A: Declarative YAML Policy Loader & Runtime Override Resolver."""

from __future__ import annotations

from pathlib import Path

import yaml

from levadyne_core.schemas.entities import EntityCategory
from levadyne_core.schemas.policy import (
    DomainPolicy,
    DomainProfileId,
    RuntimePolicyOverride,
)

_POLICIES_DIR = Path(__file__).resolve().parent


def load_policy(profile_id: DomainProfileId | str) -> DomainPolicy:
    """Load a domain policy YAML file into a validated DomainPolicy object."""
    pid = DomainProfileId(profile_id)
    yaml_path = _POLICIES_DIR / f"{pid.value}.yaml"
    if not yaml_path.is_file():
        raise FileNotFoundError(f"Politika dosyası bulunamadı: {yaml_path}")
    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    return DomainPolicy.model_validate(raw)


def list_all_policies() -> list[DomainPolicy]:
    """Return all 4 vertical policies in canonical display order (used by Frontend Screen 1 & 2)."""
    order = (
        DomainProfileId.ACADEMIC,
        DomainProfileId.LEGAL,
        DomainProfileId.HEALTHCARE,
        DomainProfileId.CORPORATE,
    )
    return [load_policy(pid) for pid in order]


def resolve_enabled_categories(
    policy: DomainPolicy,
    override: RuntimePolicyOverride | None = None,
) -> set[EntityCategory]:
    """Compute effective enabled EntityCategory set from policy defaults + user UI toggles."""
    if override is not None and override.enabled_categories:
        return set(override.enabled_categories)
    return {et.category for et in policy.entity_types if et.default_enabled}


def resolve_enabled_protection_rules(
    policy: DomainPolicy,
    override: RuntimePolicyOverride | None = None,
) -> set[str]:
    """Compute effective enabled protection rule_ids from policy defaults + user UI toggles.

    When `override.enabled_protection_rules` is None, all rules with `default_enabled=True`
    are active. When an explicit list (including empty `[]`) is supplied by the UI/caller,
    it is honored verbatim.
    """
    if override is not None and override.enabled_protection_rules is not None:
        return set(override.enabled_protection_rules)
    return {r.rule_id for r in policy.protection_rules if r.default_enabled}
