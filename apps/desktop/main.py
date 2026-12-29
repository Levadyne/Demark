"""Entry point for LEVADYNE Privacy Core v2 Desktop Application (Monochrome 3-Screen Flow)."""

from __future__ import annotations

import ctypes
import sys

import webview

from apps.desktop.bridge import LevadyneDesktopBridge
from apps.desktop.frontend.renderer import build_desktop_html


def main() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LEVADYNE.DEMARK.Desktop.1.0")
        except Exception:
            pass

    bridge = LevadyneDesktopBridge()
    html = build_desktop_html()

    window = webview.create_window(
        title="DEMARK — by LEVADYNE",
        html=html,
        js_api=bridge,
        width=1360,
        height=840,
        min_size=(1060, 680),
        background_color="#09090B",
    )
    bridge.set_window(window)
    webview.start(debug=False)


if __name__ == "__main__":
    main()
