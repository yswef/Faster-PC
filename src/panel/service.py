# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/service.py  |  app_id (boards.id): 13
# ============================================================
"""
PanelService — الواجهة الواحدة التي تستخدمها الواجهة الرسومية لكل ما يخص لوحة الأم:
الاتصال والإعدادات، الجلسة والمستخدم، المزامنة، الترخيص، التحديثات، التتبّع، والتحكم.

مبادئ:
- لا اتصال بالشبكة عند الإنشاء (الاختبارات تبني الواجهة بلا خادم).
- كل الدوال الشبكية حاجبة (blocking) وتُستدعى من خيط مهام (TaskManager) في الواجهة.
- أي خطأ شبكة لا يُسقط التطبيق: يُسجَّل ويُعرض كرسالة واضحة.
"""

from __future__ import annotations

import logging

from src.panel.auth import PanelAuthenticator
from src.panel.client import MotherPanelClient, PanelError, Transport
from src.panel.config import PanelConfig, load_config, save_config
from src.panel.control import AdminControl
from src.panel.licenses import LicenseManager
from src.panel.session import SessionStore
from src.panel.sync import SettingsSync
from src.panel.telemetry import Telemetry
from src.panel.updates import UpdateInfo, evaluate_release
from src.version import APP_VERSION

logger = logging.getLogger(__name__)

DEFAULT_APP_SETTINGS: dict = {
    "requires_login": True,
    "sync_enabled": True,
    "telemetry_enabled": True,
    "licenses_enabled": False,
    "update_channel": "stable",
    "github_enabled": False,
}


class PanelService:
    """تجمع كل خدمات الاندماج مع لوحة الأم في كائن واحد."""

    def __init__(
        self,
        settings_manager,
        config: PanelConfig | None = None,
        transport: Transport | None = None,
        store_path: str | None = None,
    ):
        self.settings = settings_manager
        self.config = config or load_config()
        self.transport = transport
        self.store = SessionStore(store_path)
        self.last_error = ""
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        self.client = MotherPanelClient(
            self.config,
            transport=self.transport,
            session_token=self.store.session_token,
            device=self.store.device_info(),
        )
        self.auth = PanelAuthenticator(self.client, self.store)
        self.sync = SettingsSync(self.client, self.store, self.settings)
        self.licenses = LicenseManager(self.client, self.store)
        self.telemetry = Telemetry(
            self.client, enabled=self.telemetry_enabled, device_uid=self.store.device_uid
        )
        self.control = AdminControl(self.client)

    def reconfigure(self, config: PanelConfig) -> None:
        """تغيير إعدادات الاتصال (من شاشة الدخول) وحفظها محليًا ثم إعادة بناء العميل."""
        self.config = PanelConfig(
            base_url=config.base_url, app_token=config.app_token, timeout_sec=config.timeout_sec
        )
        save_config(self.config)
        self._build()

    # ------------------------------------------------------------------
    @property
    def is_configured(self) -> bool:
        return self.config.is_configured

    @property
    def current_user(self) -> dict | None:
        return self.auth.current_user

    @property
    def is_admin(self) -> bool:
        return self.auth.is_admin

    @property
    def has_stored_session(self) -> bool:
        return self.auth.has_stored_session

    # ------------------------------------------------------------------
    # status: إعدادات التطبيق من الخادم + التطبيقات الشقيقة
    # ------------------------------------------------------------------
    @property
    def status(self) -> dict:
        return self.store.status_cache or {}

    @property
    def app_settings(self) -> dict:
        app = self.status.get("app") if isinstance(self.status.get("app"), dict) else {}
        remote = app.get("settings") if isinstance(app.get("settings"), dict) else {}
        merged = dict(DEFAULT_APP_SETTINGS)
        merged.update({k: v for k, v in remote.items() if k in DEFAULT_APP_SETTINGS})
        # المستخدم يستطيع إيقاف التتبّع محليًا (لا يمكن للخادم إجباره)
        if self.settings.get("telemetry_enabled", True) is False:
            merged["telemetry_enabled"] = False
        return merged

    @property
    def requires_login(self) -> bool:
        return bool(self.app_settings.get("requires_login", True))

    @property
    def sync_enabled(self) -> bool:
        return bool(self.app_settings.get("sync_enabled", True))

    @property
    def telemetry_enabled(self) -> bool:
        local = self.settings.get("telemetry_enabled", True)
        return local is not False and bool(self.app_settings.get("telemetry_enabled", True))

    @property
    def licenses_enabled(self) -> bool:
        return bool(self.app_settings.get("licenses_enabled", False))

    @property
    def update_channel(self) -> str:
        return str(self.app_settings.get("update_channel", "stable"))

    def refresh_status(self) -> dict:
        """GET status — يحدّث الإعدادات البعيدة والتطبيقات الشقيقة (best-effort)."""
        data = self.client.status()
        if isinstance(data, dict):
            self.store.status_cache = data
            self.telemetry.enabled = self.telemetry_enabled
        return self.status

    def siblings(self) -> list[dict]:
        """التطبيقات الأخرى عند المطوّر (من آخر status محفوظة — بلا شبكة)."""
        items = self.status.get("siblings")
        if not isinstance(items, list):
            return []
        return [item for item in items if isinstance(item, dict) and item.get("name")]

    # ------------------------------------------------------------------
    # المصادقة
    # ------------------------------------------------------------------
    def login(self, email: str, password: str) -> dict:
        user = self.auth.login(email, password)
        self.after_login()
        return user

    def register(self, email: str, password: str, name: str = "") -> dict:
        user = self.auth.register(email, password, name)
        self.after_login()
        return user

    def restore_session(self) -> dict | None:
        user = self.auth.restore()
        if user:
            self.after_login()
        return user

    def logout(self) -> None:
        try:
            self.telemetry.flush()
        except Exception as exc:  # pragma: no cover
            logger.debug("telemetry flush on logout failed: %s", exc)
        self.auth.logout()

    def after_login(self) -> list[str]:
        """بعد نجاح الدخول: تحديث status، سحب الإعدادات، تتبّع بدء التشغيل — كل منها best-effort."""
        notes: list[str] = []
        try:
            self.refresh_status()
        except PanelError as exc:
            notes.append(f"تعذر جلب حالة التطبيق من لوحة الأم ({exc.code}).")
        if self.sync_enabled:
            try:
                result = self.sync.pull()
                if result.applied_keys:
                    notes.append(f"طُبّقت إعداداتك من جهاز آخر ({len(result.applied_keys)} إعداد).")
            except PanelError as exc:
                notes.append(f"تعذرت مزامنة الإعدادات ({exc.code}).")
        try:
            self.telemetry.track("app_start")
        except Exception as exc:  # pragma: no cover
            logger.debug("telemetry track failed: %s", exc)
        self.last_error = ""
        return notes

    # ------------------------------------------------------------------
    # المزامنة / التحديثات / الترخيص
    # ------------------------------------------------------------------
    def sync_now(self) -> dict:
        """دفع الإعدادات المحلية (مع كشف التعارض)."""
        return self.sync.push()

    def check_updates(self) -> UpdateInfo:
        """releases/check — يفضّل releases داخل status، وإلا يستدعي النقطة مباشرة."""
        app = self.status.get("app") if isinstance(self.status.get("app"), dict) else {}
        release = app.get("releases") if isinstance(app.get("releases"), dict) else None
        if release is None:
            release = self.client.releases_check(APP_VERSION, self.update_channel)
        return evaluate_release(release, APP_VERSION)

    def verify_license(self, key: str) -> dict:
        return self.licenses.verify(key)

    def activate_license(self, key: str) -> dict:
        return self.licenses.activate(key)

    @property
    def license_status(self) -> dict:
        return self.licenses.status


__all__ = ["DEFAULT_APP_SETTINGS", "PanelService"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
