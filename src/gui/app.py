# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/gui/app.py  |  app_id (boards.id): 13
# ============================================================
"""
نقطة تشغيل التطبيق:
- تهيئة البيئة (الأيقونة، DPI، هوية التطبيق لويندوز).
- تشغيل نسخة واحدة فقط (منع فتح البرنامج مرتين).
- تسجيل دخول إلزامي عبر لوحة الأم (AppContext.panel) ثم النافذة الرئيسية،
  وبعده في الخلفية: مزامنة الإعدادات، فحص التحديثات، وإرسال المقاييس.
- التقاط أي خطأ فادح وعرضه برسالة واضحة بدل انهيار صامت.
"""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

from src.core.app_context import AppContext
from src.gui.main_window import MainWindow, load_app_icon
from src.gui.panel_login_window import PanelLoginWindow
from src.gui.theme import dark_palette, stylesheet
from src.panel.identity import APP_ID as PANEL_APP_ID
from src.panel.updates import UpdateInfo
from src.utils.logger import install_excepthook, setup_logging
from src.utils.paths import ensure_dirs, migrate_legacy_files
from src.utils.winapi import (
    MB_ICONERROR,
    MB_OK,
    enable_dpi_awareness,
    message_box,
    set_app_user_model_id,
)
from src.version import APP_ID, APP_NAME, APP_URL, APP_VERSION

logger = logging.getLogger(__name__)

_SINGLE_INSTANCE_KEY = f"{APP_ID}_single_instance"


class SingleInstance:
    """
    يضمن تشغيل نسخة واحدة من البرنامج لكل مستخدم:
    النسخة الثانية تُرسل "show" للنسخة الأولى وتخرج مباشرة.
    """

    def __init__(self, key: str = _SINGLE_INSTANCE_KEY):
        self.key = key
        self.server: QLocalServer | None = None
        self.is_primary = False

    def try_acquire(self, on_message=None) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self.key)
        if socket.waitForConnected(300):
            socket.write(b"show")
            socket.waitForBytesWritten(300)
            socket.disconnectFromServer()
            self.is_primary = False
            return False

        # تنظيف مقبس قديم متروك من انهيار سابق
        QLocalServer.removeServer(self.key)
        self.server = QLocalServer()
        self.server.newConnection.connect(lambda: self._on_connection(on_message))
        if not self.server.listen(self.key):
            logger.warning("Single-instance server could not start: %s", self.server.errorString())
            self.is_primary = True  # لا نمنع التشغيل بسبب فشل هذه الميزة
            return True
        self.is_primary = True
        return True

    def _on_connection(self, on_message) -> None:
        while self.server is not None and self.server.hasPendingConnections():
            connection = self.server.nextPendingConnection()
            try:
                connection.readyRead.connect(lambda: self._read(connection, on_message))
                if connection.bytesAvailable():
                    self._read(connection, on_message)
            except Exception:  # pragma: no cover
                pass

    @staticmethod
    def _read(connection, on_message) -> None:
        try:
            connection.readAll()
        finally:
            connection.disconnectFromServer()
        if on_message is not None:
            on_message()


def _configure_application(app: QApplication, language: str) -> None:
    app.setStyle("Fusion")
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_NAME)
    app.setWindowIcon(load_app_icon())
    app.setPalette(dark_palette())
    app.setStyleSheet(stylesheet())
    if language == "ar":
        app.setLayoutDirection(Qt.RightToLeft)


def _fatal_error_handler(exc_type, exc_value, exc_tb, crash_path: str) -> None:
    """عرض خطأ فادح للمستخدم بطريقة مفهومة (بدل traceback أو إغلاق صامت)."""
    lines = [
        "حدث خطأ غير متوقع وأُغلق البرنامج بشكل آمن.",
        "",
        f"التفاصيل: {exc_value}",
    ]
    if crash_path:
        lines.append(f"سُجّلت التفاصيل في: {crash_path}")
    text = "\n".join(lines)
    try:
        app = QApplication.instance()
        if app is not None:
            QMessageBox.critical(None, f"{APP_NAME} — خطأ", text)
        else:
            message_box(f"{APP_NAME} — خطأ", text, MB_OK | MB_ICONERROR)
    except Exception:
        print(text, file=sys.stderr)


def launch_app(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)

    # 1) تهيئة البيئة قبل أي نافذة
    enable_dpi_awareness()
    set_app_user_model_id(APP_ID)
    ensure_dirs()
    migrate_legacy_files()
    setup_logging()

    app = QApplication(argv)
    app.setQuitOnLastWindowClosed(False)  # نبقى في شريط المهام عند إغلاق النافذة

    # 2) نسخة واحدة فقط
    single = SingleInstance()
    holder: dict = {}
    ctx_holder: dict = {}

    def _activate_existing() -> None:
        window = holder.get("window")
        if window is not None:
            window.show_normal()

    if not single.try_acquire(on_message=_activate_existing):
        logger.info("Another instance is already running; activating it.")
        return 0

    install_excepthook(on_error=_fatal_error_handler)

    start_minimized = "--minimized" in argv
    exit_code = 0
    telemetry_timer = QTimer(app)
    telemetry_timer.setInterval(TELEMETRY_FLUSH_MS)
    telemetry_timer.timeout.connect(lambda: _flush_telemetry(ctx_holder.get("ctx")))
    try:
        ctx = AppContext()
        ctx_holder["ctx"] = ctx
        _configure_application(app, str((ctx.settings.get("appearance") or {}).get("language", "ar")))

        # 3) تسجيل دخول إلزامي عبر لوحة الأم ثم النافذة الرئيسية (مع دعم الخروج وإعادة الدخول)
        while True:
            login = PanelLoginWindow(ctx.panel)
            if login.exec() != PanelLoginWindow.Accepted or login.authenticated_user is None:
                logger.info("Login cancelled; exiting.")
                return exit_code
            ctx.current_user = login.authenticated_user
            window = MainWindow(ctx, login.authenticated_user, start_minimized=start_minimized)
            holder["window"] = window
            window.show()
            start_minimized = False
            telemetry_timer.start()
            if not login.offline_mode:
                _check_updates_async(ctx, window)
            app.exec()

            if not window.logged_out:
                break
            holder["window"] = None
            telemetry_timer.stop()
            ctx.panel.logout()
        return exit_code
    except Exception as exc:  # pragma: no cover
        logger.exception("Fatal error during startup")
        _fatal_error_handler(type(exc), exc, exc.__traceback__, "")
        return 1
    finally:
        telemetry_timer.stop()
        try:
            if single.server is not None:
                single.server.close()
        except Exception:
            pass


TELEMETRY_FLUSH_MS = 10 * 60 * 1000  # كل 10 دقائق (best-effort، في خيط خلفي)


def _flush_telemetry(ctx) -> None:
    """إرسال المقاييس المتراكمة في الخلفية — بلا أي تأثير على الواجهة."""
    if ctx is None or not ctx.panel.is_configured or ctx.panel.telemetry.pending() == 0:
        return
    ctx.tasks.run(ctx.panel.telemetry.flush, label="إرسال المقاييس")


def _check_updates_async(ctx, window) -> None:
    """فحص التحديثات (releases/check) بعد الدخول مباشرة في خيط خلفي."""
    if not ctx.panel.is_configured:
        return

    def _on_info(info: UpdateInfo) -> None:
        if not info.has_update:
            return
        url = info.url or APP_URL
        ctx.notifications.info("يتوفر تحديث لـ Faster PC", f"{info.message}\n{url}", source="updates")
        if info.forced:
            answer = QMessageBox.warning(
                window,
                f"{APP_NAME} — تحديث إجباري",
                f"{info.message}\n\n{url}",
                QMessageBox.Open | QMessageBox.Close,
                QMessageBox.Open,
            )
            if answer == QMessageBox.Open:
                QDesktopServices.openUrl(QUrl(url))
            else:
                window.quit_app()

    ctx.tasks.run(
        ctx.panel.check_updates,
        on_success=_on_info,
        on_error=lambda message: logger.info("Update check skipped: %s", message),
        label="فحص التحديثات",
    )


def run_headless_check() -> int:
    """
    فحص سريع بدون واجهة (يُستخدم في الاختبارات وفي التحقق بعد التثبيت):
    يتحقق من أن كل الموديولات تُستورد وتُبنى الخدمات الأساسية بنجاح.
    """
    setup_logging()
    ctx = AppContext()
    info = {
        "version": APP_VERSION,
        "config": ctx.settings.config_path,
        "journal": ctx.journal.path,
        "mother_panel": {
            "app_id": PANEL_APP_ID,
            "configured": ctx.panel.is_configured,
            "base_url": ctx.panel.config.base_url,
        },
    }
    print("OK", info)
    return 0


__all__ = ["launch_app", "run_headless_check", "SingleInstance"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
