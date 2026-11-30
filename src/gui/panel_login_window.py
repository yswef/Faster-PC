# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/gui/panel_login_window.py  |  app_id (boards.id): 13
# ============================================================
"""
شاشة الدخول عبر لوحة الأم (إلزامية قبل فتح التطبيق).

- نفس الحساب يعمل على أي جهاز ويُزامَن (الحسابات في app_users بنطاق app_id=13).
- إنشاء حساب جديد من نفس الشاشة (auth/register).
- عند أول تشغيل: إعداد الاتصال (رابط اللوحة + توكن التطبيق X-App-Token) ويُحفظ محليًا
  في panel.json — لا يُخزَّن أي توكن في المستودع أو السجلات.
- الجلسة المحفوظة تُتحقق تلقائيًا عند الفتح (auth/session) فلا يُطلب الدخول كل مرة.
- كل الطلبات في خيط خلفي (TaskManager) حتى لا تتجمد الواجهة.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from src.gui.theme import COLORS
from src.panel.auth import validate_credentials
from src.panel.config import PanelConfig, normalize_base_url
from src.panel.service import PanelService
from src.utils.workers import TaskManager
from src.version import APP_NAME, APP_VERSION

logger = logging.getLogger(__name__)


class PanelLoginWindow(QDialog):
    """تسجيل الدخول/الإنشاء عبر لوحة الأم."""

    def __init__(self, service: PanelService, parent=None):
        super().__init__(parent)
        self.service = service
        self.authenticated_user: dict | None = None
        self.offline_mode: bool = False
        self._register_mode = False
        self._busy = False
        self.tasks = TaskManager(self)

        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — تسجيل الدخول")
        self.setMinimumWidth(440)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QLabel(f"<h2 style='margin:0'>{APP_NAME}</h2>")
        layout.addWidget(header)
        layout.addWidget(QLabel(
            "سجّل الدخول بحسابك — نفس الحساب يعمل على كل أجهزتك وتُزامَن إعداداتك تلقائيًا."
        ))

        # --- إعداد الاتصال (يظهر فقط عندما لا يكون الاتصال مُعدًّا) ---
        self.conn_box = QGroupBox("إعداد الاتصال بلوحة الأم (مرة واحدة)")
        conn_form = QFormLayout(self.conn_box)
        self.base_url_input = QLineEdit(service.config.base_url)
        self.base_url_input.setPlaceholderText("https://panel.example.com")
        self.app_token_input = QLineEdit(service.config.app_token)
        self.app_token_input.setEchoMode(QLineEdit.Password)
        self.app_token_input.setPlaceholderText("X-App-Token من لوحة الأم")
        conn_form.addRow("رابط اللوحة:", self.base_url_input)
        conn_form.addRow("توكن التطبيق:", self.app_token_input)
        conn_row = QHBoxLayout()
        self.save_conn_btn = QPushButton("حفظ الاتصال")
        self.save_conn_btn.clicked.connect(self.save_connection)
        conn_row.addWidget(self.save_conn_btn)
        conn_row.addStretch()
        conn_form.addRow(conn_row)
        layout.addWidget(self.conn_box)

        self.conn_status = QLabel("")
        self.conn_status.setWordWrap(True)
        layout.addWidget(self.conn_status)

        # --- بيانات الدخول ---
        form = QFormLayout()
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("name@example.com")
        self.email_input.setText(service.store.last_email)
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        form.addRow("البريد الإلكتروني:", self.email_input)
        form.addRow("كلمة المرور:", self.password_input)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("اختياري")
        self.confirm_input = QLineEdit()
        self.confirm_input.setEchoMode(QLineEdit.Password)
        form.addRow("الاسم:", self.name_input)
        form.addRow("تأكيد كلمة المرور:", self.confirm_input)
        layout.addLayout(form)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(f"color: {COLORS['danger']};")
        layout.addWidget(self.error_label)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(f"color: {COLORS['text_muted']};")
        layout.addWidget(self.status_label)

        self.remember_cb = QCheckBox("تذكر البريد على هذا الجهاز")
        self.remember_cb.setChecked(True)
        layout.addWidget(self.remember_cb)

        row = QHBoxLayout()
        self.submit_btn = QPushButton("تسجيل الدخول")
        self.submit_btn.setObjectName("primaryButton")
        self.submit_btn.clicked.connect(self.handle_submit)
        row.addWidget(self.submit_btn)
        self.mode_btn = QPushButton("إنشاء حساب جديد")
        self.mode_btn.clicked.connect(self.toggle_mode)
        row.addWidget(self.mode_btn)
        self.offline_btn = QPushButton("متابعة بدون نت")
        self.offline_btn.setToolTip("تشغيل التطبيق محليًا بدون إنترنت؛ ستتم المزامنة لاحقًا عند توفر الاتصال.")
        self.offline_btn.clicked.connect(self.continue_offline)
        row.addWidget(self.offline_btn)
        cancel_btn = QPushButton("خروج")
        cancel_btn.clicked.connect(self.reject)
        row.addWidget(cancel_btn)
        row.addStretch()
        layout.addLayout(row)

        self.password_input.returnPressed.connect(self.handle_submit)
        self.confirm_input.returnPressed.connect(self.handle_submit)
        self._apply_mode()
        self._refresh_conn_state()

        # التحقق من جلسة محفوظة في الخلفية — إن كانت صالحة يُفتح التطبيق مباشرة
        if self.service.has_stored_session():
            self._set_busy(True, "جارٍ التحقق من الجلسة المحفوظة…")
            self.tasks.run(
                self.service.restore_session,
                on_success=self._restored,
                on_error=self._restore_failed,
                label="التحقق من الجلسة",
            )

    # ------------------------------------------------------------------
    def _refresh_conn_state(self) -> None:
        configured = self.service.is_configured
        self.conn_box.setVisible(not configured)
        if configured:
            self.conn_status.setStyleSheet(f"color: {COLORS['success']};")
            self.conn_status.setText(f"متصل بلوحة الأم: {self.service.config.base_url}  (app_id {self.service.config.app_id})")
        else:
            self.conn_status.setStyleSheet(f"color: {COLORS['warning']};")
            self.conn_status.setText("لم يتم إعداد الاتصال بلوحة الأم بعد — أدخل الرابط والتوكن ثم اضغط «حفظ الاتصال».")
        self.submit_btn.setEnabled(not self._busy)

    def save_connection(self) -> None:
        base_url = normalize_base_url(self.base_url_input.text())
        token = self.app_token_input.text().strip()
        if not base_url or not token:
            self.error_label.setText("أدخل رابط اللوحة وتوكن التطبيق (X-App-Token).")
            return
        try:
            self.service.reconfigure(PanelConfig(base_url=base_url, app_token=token))
        except Exception as exc:  # pragma: no cover - حفظ محلي فقط
            self.error_label.setText(f"تعذر حفظ الاتصال: {exc}")
            return
        self.error_label.setText("")
        self.app_token_input.clear()
        self._refresh_conn_state()

    # ------------------------------------------------------------------
    def toggle_mode(self) -> None:
        self._register_mode = not self._register_mode
        self._apply_mode()

    def _apply_mode(self) -> None:
        self.name_input.setVisible(self._register_mode)
        self.confirm_input.setVisible(self._register_mode)
        if self._register_mode:
            self.submit_btn.setText("إنشاء الحساب والدخول")
            self.mode_btn.setText("لديك حساب؟ سجّل الدخول")
        else:
            self.submit_btn.setText("تسجيل الدخول")
            self.mode_btn.setText("إنشاء حساب جديد")
        if not self._busy:
            self._clear_error()

    def _clear_error(self) -> None:
        self.error_label.setText("")

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self._busy = busy
        self.status_label.setText(message)
        self.submit_btn.setEnabled(not busy)
        self.mode_btn.setEnabled(not busy)
        self.save_conn_btn.setEnabled(not busy)
        if busy:
            self.setCursor(Qt.BusyCursor)
        else:
            self.unsetCursor()

    # ------------------------------------------------------------------
    def handle_submit(self) -> None:
        if self._busy:
            return
        if not self.service.is_configured:
            self.save_connection()
            if not self.service.is_configured:
                return
        email = self.email_input.text().strip()
        password = self.password_input.text()
        name = self.name_input.text().strip()
        problem = validate_credentials(email, password)
        if not problem and self._register_mode and password != self.confirm_input.text():
            problem = "كلمتا المرور غير متطابقتين."
        if problem:
            self.error_label.setText(problem)
            return
        self._clear_error()
        if self.remember_cb.isChecked():
            self.service.store.last_email = email
        if self._register_mode:
            fn = lambda: self.service.register(email, password, name)  # noqa: E731
            label = "إنشاء الحساب"
        else:
            fn = lambda: self.service.login(email, password)  # noqa: E731
            label = "تسجيل الدخول"
        self.password_input.clear()
        self.confirm_input.clear()
        self._set_busy(True, "جارٍ التحقق من الحساب عبر لوحة الأم…")
        self.tasks.run(fn, on_success=self._login_ok, on_error=self._login_failed, label=label)

    def _login_ok(self, user: dict) -> None:
        self._set_busy(False)
        self.authenticated_user = user
        self.accept()

    def _login_failed(self, message: str) -> None:
        self._set_busy(False)
        self.error_label.setText(str(message))

    def _restored(self, user: dict | None) -> None:
        if user:
            self._set_busy(False)
            self.authenticated_user = user
            self.accept()
        else:
            self._set_busy(False)

    def _restore_failed(self, message: str) -> None:
        self._set_busy(False)
        logger.info("Session restore skipped: %s", message)

    def continue_offline(self) -> None:
        """الدخول في وضع الأوفلاين بدون نت أو بدون اتصال بلوحة الأم."""
        self.offline_mode = True
        saved = dict(self.service.store.user or {})
        if saved:
            saved["offline"] = True
            self.authenticated_user = saved
        else:
            self.authenticated_user = {
                "email": "offline@local",
                "name": "مستخدم محلي",
                "is_admin": False,
                "offline": True,
            }
        self.accept()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._busy:
            self.tasks.wait_all(timeout_ms=2000)
        super().closeEvent(event)


__all__ = ["PanelLoginWindow"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
