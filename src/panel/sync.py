# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/sync.py  |  app_id (boards.id): 13
# ============================================================
"""
مزامنة الإعدادات بين الأجهزة عبر نقطة sync (دفع/سحب مع إصدار مزامنة وكشف تعارض).

ما يُزامَن: تفضيلات المستخدم القابلة للنقل (الاستثناءات، الحماية، المراقبة، الصحة،
التنبيهات، المظهر، بدء التشغيل، الوضع التجريبي...).
ما لا يُزامَن أبدًا: users (حسابات اللوحة في اللوحة الأم)، الاختصارات (خاصة بالجهاز)،
schema_version، وأي بيانات حساسة.

سياسة التعارض: عند رفض الدفع بسبب تعارض (sync_conflict) تفوز نسخة الخادم (server-wins)
ويُعاد دفع ما بعده لاحقًا — قرار متوقع وآمن لمستخدم واحد بعدة أجهزة.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from src.panel.client import MotherPanelClient, PanelError
from src.panel.session import SessionStore

logger = logging.getLogger(__name__)

# مفاتيح الإعدادات القابلة للمزامنة (نقل تفضيلات المستخدم فقط)
SYNC_KEYS: tuple[str, ...] = (
    "test_mode",
    "auto_clean_temp",
    "process_exclusions",
    "protected_apps",
    "service_exclusions",
    "monitoring",
    "health",
    "notifications",
    "appearance",
    "startup",
    "feature_flags",
)
# مفاتيح لا تغادر الجهاز أبدًا
LOCAL_ONLY_KEYS: tuple[str, ...] = (
    "users",
    "setup_completed",
    "schema_version",
    "shortcuts",
    "force_kill_list",
    "restore_point_description",
    "donate_url",
    "donate_message",
)


def build_payload(settings_manager) -> dict:
    """استخراج الحمولة القابلة للمزامنة من مدير الإعدادات."""
    payload: dict = {}
    for key in SYNC_KEYS:
        if key in settings_manager.settings:
            payload[key] = settings_manager.settings[key]
    return payload


def filter_payload(payload: dict) -> dict:
    """حماية صارمة: أي مفتاح خارج SYNC_KEYS يُهمل حتى لو أرسله الخادم."""
    if not isinstance(payload, dict):
        return {}
    return {k: v for k, v in payload.items() if k in SYNC_KEYS}


def apply_payload(settings_manager, payload: dict) -> list[str]:
    """تطبيق حمولة من الخادم على الإعدادات المحلية (مع تحقق SettingsManager). يرجع المفاتيح المطبقة."""
    safe = filter_payload(payload)
    if not safe:
        return []
    if not settings_manager.save(safe, merge=True):
        raise PanelError("تعذر حفظ الإعدادات المزامنة محليًا.", code="local_write")
    return sorted(safe.keys())


@dataclass
class SyncResult:
    ok: bool
    message: str
    version: int = 0
    applied_keys: list[str] = field(default_factory=list)
    conflict: bool = False
    pushed: bool = False

    def __bool__(self) -> bool:
        return self.ok


class SettingsSync:
    """دفع/سحب الإعدادات عبر sync مع sync_version وكشف التعارض."""

    def __init__(self, client: MotherPanelClient, store: SessionStore, settings_manager):
        self.client = client
        self.store = store
        self.settings = settings_manager

    # ------------------------------------------------------------------
    def pull(self) -> SyncResult:
        data = self.client.sync_pull(self.store.sync_version)
        version = int(data.get("sync_version") or self.store.sync_version or 0)
        payload = data.get("payload") if isinstance(data.get("payload"), dict) else {}
        changed = bool(data.get("changed", bool(payload)))
        applied = apply_payload(self.settings, payload) if changed else []
        self.store.sync_version = version
        logger.info("Settings pulled from Mother Panel: version=%s applied=%s", version, applied)
        return SyncResult(True, "تمت مزامنة الإعدادات من لوحة الأم.", version, applied)

    def push(self) -> SyncResult:
        payload = build_payload(self.settings)
        base_version = self.store.sync_version or None
        try:
            data = self.client.sync_push(payload, base_version)
        except PanelError as exc:
            if not exc.is_conflict:
                raise
            server = self.client.sync_pull(None)
            server_payload = server.get("payload") if isinstance(server.get("payload"), dict) else {}
            applied = apply_payload(self.settings, server_payload) if server_payload else []
            version = int(server.get("sync_version") or 0)
            self.store.sync_version = version
            logger.warning("Sync conflict detected; server version %s applied (%s).", version, applied)
            return SyncResult(
                True,
                "اكتُشف تعارض في المزامنة — طُبّقت النسخة الأحدث من لوحة الأم.",
                version,
                applied,
                conflict=True,
            )
        version = int(data.get("sync_version") or (base_version or 0) + 1)
        self.store.sync_version = version
        logger.info("Settings pushed to Mother Panel: version=%s keys=%s", version, sorted(payload))
        return SyncResult(True, "تم رفع الإعدادات إلى لوحة الأم.", version, pushed=True)


__all__ = [
    "LOCAL_ONLY_KEYS",
    "SYNC_KEYS",
    "SettingsSync",
    "SyncResult",
    "apply_payload",
    "build_payload",
    "filter_payload",
]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
