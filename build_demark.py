"""PyInstaller Build Script for LEVADYNE Privacy Core v2 Desktop Application (Community Edition)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
ENTRY_POINT = ROOT_DIR / "run_desktop.py"
POLICIES_DIR = ROOT_DIR / "levadyne_core" / "policies"
REASONING_CFG = ROOT_DIR / "levadyne_core" / "reasoning" / "model_config.yaml"
FRONTEND_DIR = ROOT_DIR / "apps" / "desktop" / "frontend"
NER_ONNX_DIR = ROOT_DIR / "models" / "tr_ner_onnx"
ICON_PATH = FRONTEND_DIR / "assets" / "demark" / "demark.ico"


def build() -> None:
    print("[*] Building DEMARK (by LEVADYNE) Desktop Executable...")
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--windowed",
        "--name",
        "DEMARK",
        *(["--icon", str(ICON_PATH)] if ICON_PATH.is_file() else []),
        f"--add-data={POLICIES_DIR};levadyne_core/policies",
        f"--add-data={REASONING_CFG};levadyne_core/reasoning",
        f"--add-data={FRONTEND_DIR};apps/desktop/frontend",
        f"--add-data={NER_ONNX_DIR};models/tr_ner_onnx",
        "--collect-all",
        "onnxruntime",
        "--collect-all",
        "tokenizers",
        "--collect-all",
        "pymupdf",
        "--collect-all",
        "webview",
        "--collect-all",
        "pythonnet",
        "--collect-all",
        "clr_loader",
        "--paths",
        str(ROOT_DIR),
        str(ENTRY_POINT),
    ]
    res = subprocess.run(cmd, cwd=str(ROOT_DIR))
    if res.returncode != 0:
        sys.exit(res.returncode)
    print(f"[+] SUCCESS! Built at: {ROOT_DIR / 'dist' / 'DEMARK' / 'DEMARK.exe'}")


if __name__ == "__main__":
    build()
