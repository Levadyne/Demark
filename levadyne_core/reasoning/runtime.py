"""Layer 2: Model-Agnostic Local GGUF Runtime powered by official llama.cpp (`llama-server`).

Why official `llama-server` local IPC instead of C-extension wheels:
- Dynamic CPU instruction dispatch (SSE4.2 / AVX / AVX2 / AVX-512) -> zero `0xc000001d` crashes.
- 100% independent of Python minor versions (3.11 / 3.12 / 3.13+) and PyInstaller ABI issues.
- Strict loopback-only (`127.0.0.1`) ephemeral port with automatic lifecycle cleanup (`atexit`).
- Native GBNF JSON-Schema constrained decoding (`response_format: {type: "json_schema"}`).
"""

from __future__ import annotations

import atexit
import json
import math
import os
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

import yaml

from levadyne_core.reasoning.grammar import ADJUDICATION_JSON_SCHEMA, parse_adjudication_json
from levadyne_core.schemas.entities import AdjudicationResponse

_CONFIG_PATH = Path(__file__).resolve().parent / "model_config.yaml"
_DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[2] / "models"


@dataclass
class ModelProfileConfig:
    profile_id: str
    display_name: str
    license: str
    model_path: Path
    n_ctx: int = 4096
    n_threads: int = 8
    n_gpu_layers: int = 0
    temperature: float = 0.0
    max_tokens: int = 1536
    disable_thinking_prefix: bool = True


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _resolve_llama_server_binary(models_dir: Path) -> Path:
    """Locate `llama-server.exe` (or `llama-server` on Linux/macOS) inside models/llama_bin."""
    exe_name = "llama-server.exe" if os.name == "nt" else "llama-server"
    candidates = [
        models_dir / "llama_bin" / exe_name,
        models_dir / exe_name,
    ]
    for c in candidates:
        if c.is_file():
            return c
    if (models_dir / "llama_bin").is_dir():
        for found in (models_dir / "llama_bin").rglob(exe_name):
            if found.is_file():
                return found
    raise FileNotFoundError(
        f"`{exe_name}` bulunamadı. Lütfen resmi llama.cpp paketini `{models_dir / 'llama_bin'}` içine yerleştirin."
    )


def load_model_profile(
    profile_id: Optional[str] = None,
    models_dir: Optional[Path] = None,
) -> ModelProfileConfig:
    """Resolve a model profile from `model_config.yaml`."""
    raw = yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8"))
    pid = profile_id or raw.get("default_profile", "desktop_pro")
    profiles = raw.get("profiles", {})
    if pid not in profiles:
        raise ValueError(f"Bilinmeyen model profili: {pid}. Mevcut profiller: {list(profiles.keys())}")

    cfg = profiles[pid]
    m_dir = models_dir or _DEFAULT_MODELS_DIR
    m_path = m_dir / cfg["filename"]

    if not m_path.is_file() and m_dir.is_dir():
        target_low = cfg["filename"].lower()
        for cand in m_dir.glob("*.gguf"):
            if cand.name.lower() == target_low or (pid == "desktop_pro" and "qwen3-4b" in cand.name.lower()):
                m_path = cand
                break

    cpu_count = os.cpu_count() or 8
    threads = min(int(cfg.get("n_threads", 8)), max(1, cpu_count - 2))

    return ModelProfileConfig(
        profile_id=pid,
        display_name=str(cfg.get("display_name", pid)),
        license=str(cfg.get("license", "unknown")),
        model_path=m_path,
        n_ctx=int(cfg.get("n_ctx", 4096)),
        n_threads=threads,
        n_gpu_layers=int(cfg.get("n_gpu_layers", 0)),
        temperature=float(cfg.get("temperature", 0.0)),
        max_tokens=int(cfg.get("max_tokens", 1536)),
        disable_thinking_prefix=bool(cfg.get("disable_thinking_prefix", True)),
    )


class LocalReasoningRuntime:
    """Model-agnostic local GGUF inference engine backed by loopback-only `llama-server`."""

    def __init__(
        self,
        config: Optional[ModelProfileConfig] = None,
        models_dir: Optional[Path] = None,
        startup_timeout_s: float = 60.0,
    ) -> None:
        self.models_dir = models_dir or _DEFAULT_MODELS_DIR
        self.config = config or load_model_profile(models_dir=self.models_dir)
        if not self.config.model_path.is_file():
            raise FileNotFoundError(
                f"Yerel GGUF model dosyası bulunamadı: {self.config.model_path}\n"
                f"Lütfen `{self.config.profile_id}` profiline ait .gguf ağırlığını `models/` klasörüne yerleştirin."
            )

        self._server_bin = _resolve_llama_server_binary(self.models_dir)
        self._port = _find_free_port()
        self._base_url = f"http://127.0.0.1:{self._port}"
        self._proc: Optional[subprocess.Popen[bytes]] = None
        self._start_server(timeout_s=startup_timeout_s)
        atexit.register(self.close)

    def _start_server(self, timeout_s: float) -> None:
        cmd = [
            str(self._server_bin),
            "-m",
            str(self.config.model_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(self._port),
            "-c",
            str(self.config.n_ctx),
            "-t",
            str(self.config.n_threads),
            "-ngl",
            str(self.config.n_gpu_layers),
            "--reasoning-budget",
            "0",
            "--slots",
            "--log-disable",
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(self._server_bin.parent),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )

        deadline = time.monotonic() + timeout_s
        health_url = f"{self._base_url}/health"
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                raise RuntimeError(
                    f"llama-server beklenmedik şekilde sonlandı (exit code: {self._proc.returncode})."
                )
            try:
                with urllib.request.urlopen(health_url, timeout=1.5) as resp:
                    if resp.status == 200:
                        body = json.loads(resp.read().decode("utf-8", errors="ignore"))
                        if body.get("status") == "ok":
                            return
            except Exception:
                pass
            time.sleep(0.25)

        self.close()
        raise TimeoutError(f"llama-server {timeout_s}s içinde hazır duruma geçemedi.")

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def close(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=5)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
        self._proc = None

    def __enter__(self) -> "LocalReasoningRuntime":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    @property
    def model_name(self) -> str:
        return self.config.display_name

    def _poll_slots_loop(
        self,
        stop_evt: threading.Event,
        on_progress_ratio: Callable[[float], None],
    ) -> None:
        """Poll local `llama-server /slots` for real prefill & decode progress without overhead."""
        slots_url = f"{self._base_url}/slots"
        t_start = time.monotonic()
        last_ratio = 0.0

        while not stop_evt.wait(0.45):
            ratio = last_ratio
            try:
                with urllib.request.urlopen(slots_url, timeout=0.4) as resp:
                    slots = json.loads(resp.read().decode("utf-8", errors="ignore"))
                if isinstance(slots, list) and slots:
                    slot = slots[0]
                    # llama.cpp exposes either top-level or nested `next_token[0]` counters
                    n_decoded = int(slot.get("n_decoded") or 0)
                    next_tok = slot.get("next_token")
                    if isinstance(next_tok, list) and next_tok and isinstance(next_tok[0], dict):
                        n_decoded = max(n_decoded, int(next_tok[0].get("n_decoded") or 0))

                    if n_decoded > 0:
                        # Generation phase: 0.35 -> 0.95 driven by real decoded token count
                        ratio = 0.35 + 0.60 * (1.0 - math.exp(-n_decoded / 150.0))
                    else:
                        # Prefill phase: check explicit prompt progress if exposed, else gentle prefill estimate
                        p_proc = slot.get("n_prompt_tokens_processed") or slot.get("prompt_progress")
                        p_tot = slot.get("n_prompt_tokens") or slot.get("n_ctx")
                        if isinstance(p_proc, (int, float)) and isinstance(p_tot, (int, float)) and p_tot > 0:
                            ratio = min(0.34, 0.34 * (float(p_proc) / float(p_tot)))
                        else:
                            elapsed = time.monotonic() - t_start
                            ratio = min(0.32, 0.32 * (1.0 - math.exp(-elapsed / 12.0)))
            except Exception:
                elapsed = time.monotonic() - t_start
                ratio = min(0.30, 0.30 * (1.0 - math.exp(-elapsed / 14.0)))

            if ratio > last_ratio + 0.008:
                last_ratio = min(0.96, ratio)
                try:
                    on_progress_ratio(last_ratio)
                except Exception:
                    pass

    def adjudicate_window(
        self,
        system_prompt: str,
        user_prompt: str,
        request_timeout_s: float = 240.0,
        on_progress_ratio: Optional[Callable[[float], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> AdjudicationResponse:
        """Run strict JSON-Schema constrained adjudication with KV prompt caching & real /slots telemetry."""
        sys_text = system_prompt
        if self.config.disable_thinking_prefix and "/no_think" not in sys_text:
            sys_text = f"{sys_text}\n/no_think"

        payload = {
            "model": self.config.profile_id,
            "messages": [
                {"role": "system", "content": sys_text},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.config.temperature,
            "repeat_penalty": 1.05,
            "max_tokens": self.config.max_tokens,
            "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "adjudication_response",
                    "strict": True,
                    "schema": ADJUDICATION_JSON_SCHEMA,
                },
            },
        }

        req = urllib.request.Request(
            f"{self._base_url}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        stop_evt = threading.Event()
        poller: Optional[threading.Thread] = None
        if on_progress_ratio is not None:
            poller = threading.Thread(
                target=self._poll_slots_loop,
                args=(stop_evt, on_progress_ratio),
                daemon=True,
            )
            poller.start()

        try:
            with urllib.request.urlopen(req, timeout=request_timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        finally:
            stop_evt.set()
            if poller is not None:
                poller.join(timeout=1.0)

        content = data["choices"][0]["message"]["content"]
        return parse_adjudication_json(content)
