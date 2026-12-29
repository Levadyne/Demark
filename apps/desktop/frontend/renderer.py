"""Modular Offline Frontend Bundler for LEVADYNE Privacy Core v2.

Assembles:
- Embedded offline WOFF2 typography (`styles/fonts_css.py`)
- Design tokens (`styles/variables.css`), component styles (`styles/components.css`), layout (`styles/layout.css`)
- State store (`store.js`), global components (`components/*.js`), views (`views/*.js`), controller (`app.js`)
- Pre-hydrated policies & local auth metadata (0 ms startup delay)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from apps.desktop.frontend.styles.fonts_css import EMBEDDED_FONT_CSS
from apps.desktop.user_store import LocalUserStore
from levadyne_core.policies.loader import list_all_policies

_FRONTEND_DIR = Path(__file__).resolve().parent

_CSS_FILES = (
    "styles/variables.css",
    "styles/components.css",
    "styles/layout.css",
)

_JS_FILES = (
    "store.js",
    "components/button.js",
    "components/input.js",
    "components/card.js",
    "components/toggle.js",
    "components/toggle_row.js",
    "components/section_header.js",
    "components/page_header.js",
    "components/page_rail.js",
    "components/modal.js",
    "components/dropdown.js",
    "components/alert.js",
    "components/topbar.js",
    "views/login_view.js",
    "views/onboarding_view.js",
    "views/workspace_view.js",
    "views/settings_view.js",
    "views/review_view.js",
    "app.js",
)


def build_desktop_html(user_store: Optional[LocalUserStore] = None) -> str:
    """Compile all modular CSS & JS components into a single zero-network HTML document."""
    store = user_store or LocalUserStore()

    css_bundle = "\n".join(
        (_FRONTEND_DIR / rel).read_text(encoding="utf-8") for rel in _CSS_FILES
    )
    js_bundle = "\n".join(
        (_FRONTEND_DIR / rel).read_text(encoding="utf-8") for rel in _JS_FILES
    )

    policies_json = json.dumps([p.model_dump(mode="json") for p in list_all_policies()], ensure_ascii=False)
    auth_json = json.dumps(
        {
            "has_users": store.has_any_users(),
            "last_username": store.get_last_username() or "",
        },
        ensure_ascii=False,
    )
    logo_svg_path = _FRONTEND_DIR / "assets" / "demark" / "demark_lockup_dark.svg"
    logo_svg_json = json.dumps(
        logo_svg_path.read_text(encoding="utf-8") if logo_svg_path.is_file() else "",
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>DEMARK — by LEVADYNE</title>
<style>
{EMBEDDED_FONT_CSS}
{css_bundle}
</style>
</head>
<body>
  <div id="appRoot"></div>
  <script>
    window.__INITIAL_POLICIES__ = {policies_json};
    window.__INITIAL_AUTH__ = {auth_json};
    window.__DEMARK_LOGO_SVG__ = {logo_svg_json};
  </script>
  <script>
{js_bundle}
  </script>
</body>
</html>
"""
