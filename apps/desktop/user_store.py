"""Local Offline User Authentication & Persistent Profile Preferences (`~/.levadyne/users.json`).

Security-by-Architecture:
- Passwords are NEVER stored in plaintext; hashed with PBKDF2-HMAC-SHA256 (200,000 iterations) + 16-byte random salt.
- Stores each user's selected default vertical profile (`academic`, `legal`, `healthcare`, `corporate`)
  so onboarding appears ONLY on first login, while remaining switchable anytime from the TopBar.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Any, Optional

from levadyne_core.schemas.policy import DomainProfileId


def _default_store_path() -> Path:
    home = Path.home() / ".levadyne"
    home.mkdir(parents=True, exist_ok=True)
    return home / "users.json"


def _hash_password(password: str, salt: bytes) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000, dklen=32)
    return base64.b64encode(dk).decode("ascii")


class LocalUserStore:
    """Offline persistent user account & vertical profile manager."""

    def __init__(self, store_path: Optional[Path] = None) -> None:
        self._path = store_path or _default_store_path()
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if self._path.is_file():
            try:
                return json.loads(self._path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"users": {}, "last_username": None, "history": []}

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")

    def has_any_users(self) -> bool:
        return len(self._data.get("users", {})) > 0

    def get_last_username(self) -> Optional[str]:
        return self._data.get("last_username")

    def register(self, username: str, display_name: str, password: str) -> dict[str, Any]:
        uname = username.strip().lower()
        dname = display_name.strip() or uname
        if len(uname) < 3:
            return {"ok": False, "error": "Kullanıcı adı en az 3 karakter olmalıdır."}
        if len(password) < 4:
            return {"ok": False, "error": "Parola en az 4 karakter olmalıdır."}
        if uname in self._data["users"]:
            return {"ok": False, "error": "Bu kullanıcı adı zaten kayıtlı."}

        salt = os.urandom(16)
        user_rec = {
            "username": uname,
            "display_name": dname,
            "salt_b64": base64.b64encode(salt).decode("ascii"),
            "password_hash": _hash_password(password, salt),
            "default_profile_id": None,  # Triggers one-time onboarding!
            "preferences": {
                "label_format": "standard",
                "always_mask": [],
                "never_mask": [],
            },
        }
        self._data["users"][uname] = user_rec
        self._data["last_username"] = uname
        self._save()
        return {"ok": True, "user": self._public_user(user_rec)}

    def authenticate(self, username: str, password: str) -> dict[str, Any]:
        uname = username.strip().lower()
        user_rec = self._data.get("users", {}).get(uname)
        if not user_rec:
            return {"ok": False, "error": "Kullanıcı adı veya parola hatalı."}

        salt = base64.b64decode(user_rec["salt_b64"])
        expected = user_rec["password_hash"]
        actual = _hash_password(password, salt)
        if not hmac.compare_digest(expected, actual):
            return {"ok": False, "error": "Kullanıcı adı veya parola hatalı."}

        self._data["last_username"] = uname
        self._save()
        return {"ok": True, "user": self._public_user(user_rec)}

    def set_user_profile(self, username: str, profile_id: str) -> dict[str, Any]:
        uname = username.strip().lower()
        user_rec = self._data.get("users", {}).get(uname)
        if not user_rec:
            return {"ok": False, "error": "Kullanıcı bulunamadı."}
        pid = DomainProfileId(profile_id).value
        user_rec["default_profile_id"] = pid
        self._save()
        return {"ok": True, "user": self._public_user(user_rec)}

    def list_users(self) -> list[dict[str, Any]]:
        return [self._public_user(rec) for rec in self._data.get("users", {}).values()]

    def update_display_name(self, username: str, display_name: str) -> dict[str, Any]:
        uname = username.strip().lower()
        user_rec = self._data.get("users", {}).get(uname)
        if not user_rec:
            return {"ok": False, "error": "Kullanıcı bulunamadı."}
        dname = display_name.strip()
        if len(dname) < 2:
            return {"ok": False, "error": "Ad soyad en az 2 karakter olmalıdır."}
        user_rec["display_name"] = dname
        self._save()
        return {"ok": True, "user": self._public_user(user_rec)}

    def change_password(self, username: str, current_password: str, new_password: str) -> dict[str, Any]:
        uname = username.strip().lower()
        user_rec = self._data.get("users", {}).get(uname)
        if not user_rec:
            return {"ok": False, "error": "Kullanıcı bulunamadı."}
        salt = base64.b64decode(user_rec["salt_b64"])
        if not hmac.compare_digest(user_rec["password_hash"], _hash_password(current_password, salt)):
            return {"ok": False, "error": "Mevcut parola hatalı."}
        if len(new_password) < 4:
            return {"ok": False, "error": "Yeni parola en az 4 karakter olmalıdır."}
        new_salt = os.urandom(16)
        user_rec["salt_b64"] = base64.b64encode(new_salt).decode("ascii")
        user_rec["password_hash"] = _hash_password(new_password, new_salt)
        self._save()
        return {"ok": True}

    def delete_user(self, username: str, active_username: str) -> dict[str, Any]:
        uname = username.strip().lower()
        if uname == active_username.strip().lower():
            return {"ok": False, "error": "Aktif oturumdaki hesap silinemez."}
        if uname not in self._data.get("users", {}):
            return {"ok": False, "error": "Kullanıcı bulunamadı."}
        del self._data["users"][uname]
        if self._data.get("last_username") == uname:
            self._data["last_username"] = active_username.strip().lower()
        self._save()
        return {"ok": True, "users": self.list_users()}

    def update_preferences(
        self,
        username: str,
        label_format: Optional[str] = None,
        always_mask: Optional[list[str]] = None,
        never_mask: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        uname = username.strip().lower()
        user_rec = self._data.get("users", {}).get(uname)
        if not user_rec:
            return {"ok": False, "error": "Kullanıcı bulunamadı."}
        prefs = dict(user_rec.get("preferences") or {"label_format": "standard", "always_mask": [], "never_mask": []})
        if label_format in {"standard", "llm", "block"}:
            prefs["label_format"] = label_format
        if always_mask is not None:
            prefs["always_mask"] = [s.strip() for s in always_mask if s and s.strip()]
        if never_mask is not None:
            prefs["never_mask"] = [s.strip() for s in never_mask if s and s.strip()]
        user_rec["preferences"] = prefs
        self._save()
        return {"ok": True, "user": self._public_user(user_rec)}

    def add_history_entry(self, entry: dict[str, Any]) -> None:
        hist = list(self._data.get("history") or [])
        hist.insert(0, entry)
        self._data["history"] = hist[:100]
        self._save()

    def list_history(self) -> list[dict[str, Any]]:
        return list(self._data.get("history") or [])

    def clear_history(self) -> dict[str, Any]:
        self._data["history"] = []
        self._save()
        return {"ok": True, "history": []}

    @staticmethod
    def _public_user(rec: dict[str, Any]) -> dict[str, Any]:
        dname = str(rec.get("display_name") or rec["username"])
        parts = [p for p in dname.split() if p]
        initials = (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper() if parts else "LV"
        raw_prefs = rec.get("preferences") or {}
        prefs = {
            "label_format": raw_prefs.get("label_format", "standard"),
            "always_mask": list(raw_prefs.get("always_mask") or []),
            "never_mask": list(raw_prefs.get("never_mask") or []),
        }
        return {
            "username": rec["username"],
            "display_name": dname,
            "initials": initials,
            "default_profile_id": rec.get("default_profile_id"),
            "preferences": prefs,
        }
