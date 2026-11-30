# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/session.py  |  app_id (boards.id): 13
# ============================================================
"""
تخزين الجلسة محليًا (ملف واحد في مجلد بيانات التطبيق، ضمن حساب المستخدم فقط):
session_token، بيانات المستخدم (is_admin)، معرّف الجهاز، إصدار المزامنة، حالة الترخيص،
وآخر حالة للتطبيق من نقطة status. لا يحتوي كلمات مرور.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import socket
import tempfile
import uuid
from typing import Any

from src.utils.paths import writable_path
from src.version import APP_VERSION

logger = logging.getLogger(__name__)

SESSION_FILE = "panel_session.json"


def _atomic_write(path: str, text: str) -> None:
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".session-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class SessionStore:
    """ملف جلسة محلي بسيط بقيم افتراضية — كل القراءات آمنة حتى لو فُقد الملف."""

    DEFAULTS: dict = {
        "session_token": "",
        "user": None,            # {id, email, name, is_admin}
        "device_uid": "",
        "device_name": "",
        "sync_version": 0,
        "license": None,         # {key, status, plan, expires_at, activated_at}
        "status_cache": None,    # آخر استجابة من نقطة status
        "status_cached_at": "",
        "last_email": "",
    }

    def __init__(self, path: str | None = None):
        self.path = path or writable_path(SESSION_FILE)
        self._data: dict = dict(self.DEFAULTS)
        self.load()

    # ------------------------------------------------------------------
    def load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                self._data.update(loaded)
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            logger.warning("Panel session file unreadable (%s); starting fresh.", exc)
        self._ensure_device()
        return dict(self._data)

    def save(self) -> None:
        try:
            _atomic_write(self.path, json.dumps(self._data, ensure_ascii=False, indent=2))
        except OSError as exc:
            logger.warning("Could not persist panel session: %s", exc)

    def clear(self) -> None:
        keep_uid = self._data.get("device_uid", "")
        keep_email = self._data.get("last_email", "")
        self._data = dict(self.DEFAULTS)
        self._data["device_uid"] = keep_uid
        self._data["last_email"] = keep_email
        self._ensure_device()
        self.save()

    def _ensure_device(self) -> None:
        if not self._data.get("device_uid"):
            self._data["device_uid"] = uuid.uuid4().hex
        if not self._data.get("device_name"):
            try:
                self._data["device_name"] = socket.gethostname() or "pc"
            except OSError:
                self._data["device_name"] = "pc"

    # ------------------------------------------------------------------
    def get(self, key: str, default: Any = None) -> Any:
        value = self._data.get(key, self.DEFAULTS.get(key))
        return default if value is None else value

    def set(self, key: str, value: Any, persist: bool = True) -> None:
        self._data[key] = value
        if persist:
            self.save()

    @property
    def session_token(self) -> str:
        return str(self._data.get("session_token") or "")

    @session_token.setter
    def session_token(self, value: str) -> None:
        self.set("session_token", value or "")

    @property
    def user(self) -> dict | None:
        user = self._data.get("user")
        return user if isinstance(user, dict) else None

    @user.setter
    def user(self, value: dict | None) -> None:
        self.set("user", value)

    @property
    def device_uid(self) -> str:
        return str(self._data.get("device_uid") or "")

    @property
    def sync_version(self) -> int:
        try:
            return int(self._data.get("sync_version") or 0)
        except (TypeError, ValueError):
            return 0

    @sync_version.setter
    def sync_version(self, value: int) -> None:
        self.set("sync_version", int(value or 0))

    @property
    def license(self) -> dict | None:
        lic = self._data.get("license")
        return lic if isinstance(lic, dict) else None

    @license.setter
    def license(self, value: dict | None) -> None:
        self.set("license", value)

    @property
    def status_cache(self) -> dict | None:
        cache = self._data.get("status_cache")
        return cache if isinstance(cache, dict) else None

    @status_cache.setter
    def status_cache(self, value: dict | None) -> None:
        from datetime import datetime, timezone

        self._data["status_cache"] = value
        self._data["status_cached_at"] = datetime.now(timezone.utc).isoformat() if value else ""
        self.save()

    @property
    def last_email(self) -> str:
        return str(self._data.get("last_email") or "")

    @last_email.setter
    def last_email(self, value: str) -> None:
        self.set("last_email", value or "")

    # ------------------------------------------------------------------
    def device_info(self) -> dict:
        """بيانات الجهاز المُرسلة في register/login/telemetry (UNIQUE(app_id, device_uid))."""
        return {
            "uid": self.device_uid,
            "name": self._data.get("device_name") or "pc",
            "platform": f"{platform.system()} {platform.release()}".strip(),
            "app_version": APP_VERSION,
        }


def app_user_from_panel(user: dict | None) -> dict | None:
    """تحويل مستخدم اللوحة (app_users) إلى شكل المستخدم الذي تتوقعه الواجهة."""
    if not isinstance(user, dict) or not user:
        return None
    email = str(user.get("email") or user.get("username") or "")
    is_admin = bool(user.get("is_admin")) or str(user.get("role") or "").lower() == "admin"
    return {
        "username": email,
        "email": email,
        "display_name": str(user.get("name") or email),
        "role": "admin" if is_admin else "user",
        "is_admin": is_admin,
        "panel_user_id": user.get("id"),
    }


__all__ = ["SESSION_FILE", "SessionStore", "app_user_from_panel"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
