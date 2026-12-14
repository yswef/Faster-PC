# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/licenses.py  |  app_id (boards.id): 13
# ============================================================
"""
التراخيص عبر licenses/verify و licenses/activate (إنشاء/إلغاء/تفعيل الترخيص من لوحة الأم فقط).

التطبيق حاليًا مجاني؛ تفعيل فحص الترخيص يتحكم به خادم اللوحة عبر
status.app.settings.licenses_enabled — لا يُفعَّل محليًا أبدًا.
"""

from __future__ import annotations

import logging

from src.panel.client import MotherPanelClient, PanelError
from src.panel.session import SessionStore

logger = logging.getLogger(__name__)


class LicenseManager:
    def __init__(self, client: MotherPanelClient, store: SessionStore):
        self.client = client
        self.store = store

    # ------------------------------------------------------------------
    @property
    def status(self) -> dict:
        lic = self.store.license or {}
        return {
            "key": str(lic.get("key") or ""),
            "state": str(lic.get("status") or "none"),
            "plan": str(lic.get("plan") or ""),
            "expires_at": str(lic.get("expires_at") or ""),
        }

    def _record(self, data: dict, default_state: str, license_key: str = "") -> dict:
        record = {
            "key": str(data.get("license_key") or data.get("key") or license_key or self.status["key"]),
            "status": str(data.get("status") or default_state),
            "plan": str(data.get("plan") or data.get("tier") or ""),
            "expires_at": str(data.get("expires_at") or ""),
            "device_uid": self.store.device_uid,
        }
        self.store.license = record
        return record

    def verify(self, license_key: str) -> dict:
        """التحقق من ترخيص (بدون تفعيل). يرفع PanelError إن كان غير صالح."""
        data = self.client.license_verify(license_key.strip())
        valid = bool(data.get("valid", True))
        record = self._record(data, "valid" if valid else "invalid", license_key.strip())
        if not valid:
            raise PanelError(str(data.get("message") or "الترخيص غير صالح."), code="license_invalid", data=data)
        return record

    def activate(self, license_key: str) -> dict:
        """تفعيل ترخيص على هذا الجهاز (UNIQUE(app_id, device_uid) في اللوحة الأم)."""
        data = self.client.license_activate(license_key.strip())
        if data.get("activated") is False:
            raise PanelError(str(data.get("message") or "تعذر تفعيل الترخيص."), code="license_activation_failed", data=data)
        return self._record(data, "active", license_key.strip())

    def clear(self) -> None:
        self.store.license = None


__all__ = ["LicenseManager"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
