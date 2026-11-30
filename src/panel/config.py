# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/config.py  |  app_id (boards.id): 13
# ============================================================
"""
إعدادات الاتصال بلوحة الأم (Mother Panel).

مصادر الإعدادات بالأولوية:
  1) متغيرا البيئة FASTERPC_PANEL_URL / FASTERPC_PANEL_TOKEN (للخوادم والاختبارات).
  2) ملف panel.json في مجلد بيانات التطبيق (يُنشأ من شاشة الدخول عند أول تشغيل).
لا يُخزَّن التوكن في المستودع ولا في السجلات؛ PanelConfig يعرض التوكن مقنّعًا دائمًا.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

from src.panel.identity import APP_ID
from src.utils.paths import writable_path

logger = logging.getLogger(__name__)

ENV_URL = "FASTERPC_PANEL_URL"
ENV_TOKEN = "FASTERPC_PANEL_TOKEN"
CONFIG_FILE = "panel.json"
DEFAULT_TIMEOUT_SEC = 15.0


def normalize_base_url(url: str) -> str:
    """توحيد رابط لوحة الأم: https افتراضيًا، بلا شرطة زائدة، وبلا لاحقة /api/v1."""
    value = (url or "").strip()
    if not value:
        return ""
    if "://" not in value:
        value = "https://" + value
    parts = urlsplit(value)
    path = parts.path.rstrip("/")
    if path.lower().endswith("/api/v1"):
        path = path[: -len("/api/v1")].rstrip("/")
    return urlunsplit((parts.scheme, parts.netloc, path, "", "")).rstrip("/")


@dataclass(frozen=True)
class PanelConfig:
    """إعدادات اتصال كاملة بلوحة الأم (غير قابلة للتعديل — أعد الإنشاء عند التغيير)."""

    base_url: str = ""
    app_token: str = ""
    app_id: int = APP_ID
    timeout_sec: float = DEFAULT_TIMEOUT_SEC
    extra_headers: dict = field(default_factory=dict)

    @property
    def api_base(self) -> str:
        return f"{self.base_url}/api/v1" if self.base_url else ""

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.app_token)

    @property
    def masked_token(self) -> str:
        token = self.app_token
        if not token:
            return ""
        if len(token) <= 8:
            return "****"
        return f"{token[:4]}…{token[-4:]}"

    def __repr__(self) -> str:  # pragma: no cover - لمنع تسريب التوكن في السجلات
        return (
            f"PanelConfig(base_url={self.base_url!r}, app_id={self.app_id}, "
            f"app_token={self.masked_token!r}, timeout_sec={self.timeout_sec})"
        )


def config_file_path() -> str:
    return writable_path(CONFIG_FILE)


def _atomic_write(path: str, text: str) -> None:
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".panel-", dir=directory)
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


def load_config(path: str | None = None) -> PanelConfig:
    """قراءة الإعدادات: البيئة أولًا ثم الملف. أي خطأ في الملف → إعدادات فارغة (غير مُعدّ)."""
    env_url = (os.environ.get(ENV_URL) or "").strip()
    env_token = (os.environ.get(ENV_TOKEN) or "").strip()
    if env_url and env_token:
        return PanelConfig(base_url=normalize_base_url(env_url), app_token=env_token)
    data: dict = {}
    try:
        with open(path or config_file_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            data = {}
    except FileNotFoundError:
        return PanelConfig()
    except (OSError, ValueError) as exc:
        logger.warning("panel.json unreadable (%s); starting unconfigured.", exc)
        return PanelConfig()
    return PanelConfig(
        base_url=normalize_base_url(str(data.get("base_url") or "")),
        app_token=str(data.get("app_token") or ""),
        timeout_sec=float(data.get("timeout_sec") or DEFAULT_TIMEOUT_SEC),
    )


def save_config(config: PanelConfig, path: str | None = None) -> str:
    """حفظ الإعدادات في ملف محلي (atomic). يرجع المسار. لا يسجّل التوكن في السجلات."""
    target = path or config_file_path()
    payload = {
        "base_url": normalize_base_url(config.base_url),
        "app_token": config.app_token,
        "timeout_sec": config.timeout_sec,
    }
    _atomic_write(target, json.dumps(payload, ensure_ascii=False, indent=2))
    logger.info("Mother Panel connection saved to %s (token masked: %s)", target, config.masked_token)
    return target


__all__ = [
    "CONFIG_FILE",
    "DEFAULT_TIMEOUT_SEC",
    "ENV_TOKEN",
    "ENV_URL",
    "PanelConfig",
    "config_file_path",
    "load_config",
    "normalize_base_url",
    "save_config",
]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
