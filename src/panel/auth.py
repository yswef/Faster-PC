# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/auth.py  |  app_id (boards.id): 13
# ============================================================
"""
المصادقة عبر لوحة الأم — لا حسابات محلية بعد الآن.

- تسجيل الدخول إلزامي قبل فتح التطبيق (auth/login)، والحسابات منفصلة لكل تطبيق
  (app_users بنطاق app_id=13، UNIQUE(app_id,email)).
- is_admin يأتي من app_users.is_admin (0/1) عبر الـ API فقط؛ لا يُحدَّد محليًا.
- الجلسة (app_sessions) تُحفظ محليًا وتُتحقق منه عند كل تشغيل عبر auth/session.
"""

from __future__ import annotations

import logging
import re

from src.panel.client import MotherPanelClient, PanelError
from src.panel.session import SessionStore, app_user_from_panel

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def validate_credentials(email: str, password: str) -> str:
    """تحقق محلي أساسي قبل إرسال أي شيء للخادم. يرجع رسالة خطأ أو ''."""
    email = (email or "").strip()
    if not EMAIL_RE.match(email):
        return "أدخل بريدًا إلكترونيًا صحيحًا."
    if len(password or "") < 8:
        return "كلمة المرور يجب ألا تقل عن 8 أحرف."
    return ""


class PanelAuthenticator:
    """عمليات auth/*: register · login · session · logout."""

    def __init__(self, client: MotherPanelClient, store: SessionStore):
        self.client = client
        self.store = store

    # ------------------------------------------------------------------
    @property
    def current_user(self) -> dict | None:
        """المستخدم الحالي بشكل الواجهة (username/role/is_admin) أو None."""
        return app_user_from_panel(self.store.user)

    @property
    def is_admin(self) -> bool:
        user = self.current_user
        return bool(user and user.get("is_admin"))

    def has_stored_session(self) -> bool:
        return bool(self.store.session_token and self.store.user)

    # ------------------------------------------------------------------
    def _accept(self, data: dict) -> dict:
        token = str(data.get("session_token") or data.get("token") or "")
        user = data.get("user") if isinstance(data.get("user"), dict) else None
        if not token or not user:
            raise PanelError("استجابة دخول غير مكتملة من لوحة الأم.", code="bad_response")
        self.store.session_token = token
        self.store.user = user
        self.store.last_email = str(user.get("email") or "")
        self.client.set_session(token)
        app_user = app_user_from_panel(user)
        logger.info("Panel login ok: %s (is_admin=%s)", app_user["username"], app_user["is_admin"])
        return app_user

    def register(self, email: str, password: str, name: str = "") -> dict:
        problem = validate_credentials(email, password)
        if problem:
            raise PanelError(problem, code="validation")
        return self._accept(self.client.register(email.strip(), password, name.strip()))

    def login(self, email: str, password: str) -> dict:
        problem = validate_credentials(email, password)
        if problem:
            raise PanelError(problem, code="validation")
        return self._accept(self.client.login(email.strip(), password))

    def restore(self) -> dict | None:
        """التحقق من الجلسة المحفوظة عند التشغيل. يرجع المستخدم أو None (بلا جلسة/منتهية)."""
        if not self.has_stored_session():
            return None
        self.client.set_session(self.store.session_token)
        try:
            data = self.client.session()
        except PanelError as exc:
            if exc.is_auth_error:
                logger.info("Stored panel session rejected (%s); login required again.", exc.code)
                self.store.session_token = ""
                self.store.user = None
                self.client.set_session("")
            else:
                logger.warning("Could not verify panel session: %s", exc)
            return None
        user = data.get("user") if isinstance(data.get("user"), dict) else None
        if user:
            self.store.user = user
        return self.current_user

    def logout(self) -> None:
        """إنهاء الجلسة في اللوحة الأم ثم محليًا (أي خطأ شبكة لا يمنع الخروج المحلي)."""
        if self.store.session_token:
            try:
                self.client.logout()
            except PanelError as exc:
                logger.warning("Panel logout failed (%s); clearing local session anyway.", exc.code)
        self.client.set_session("")
        self.store.session_token = ""
        self.store.user = None
        self.store.sync_version = 0
        self.store.save()


__all__ = ["EMAIL_RE", "PanelAuthenticator", "validate_credentials"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
