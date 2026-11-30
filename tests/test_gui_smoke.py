"""
اختبارات دخان للواجهة (تعمل بدون شاشة عبر offscreen) — تضمن أن كل النوافذ
تُبنى بدون أخطاء وأن الربط بين الخدمات والواجهة سليم.
"""

import pytest

from src.core.app_context import AppContext


@pytest.fixture()
def ctx(tmp_path, monkeypatch):
    """سياق تطبيق معزول بملفات مؤقتة (لا يلمس إعدادات المستخدم الحقيقية)."""
    from src.config.settings import SettingsManager
    from src.core.journal import ChangeJournal

    settings = SettingsManager(str(tmp_path / "config.json"))
    context = AppContext(settings)
    monkeypatch.setattr(context, "journal", ChangeJournal(str(tmp_path / "changes.json")))
    return context


def test_main_window_builds_all_tabs(qapp, ctx):
    from src.gui.main_window import MainWindow

    window = MainWindow(ctx, {"username": "tester", "role": "admin"})
    assert window.tabs.count() >= 11
    titles = [window.tabs.tabText(i) for i in range(window.tabs.count())]
    assert "لوحة الأداء" in titles
    assert "الحماية والاستثناءات" in titles
    assert "الأعطال والصحة" in titles
    assert "سجل التغييرات" in titles
    assert not window.windowIcon().isNull()
    window.close()


def test_main_window_without_admin_hides_users_tab(qapp, ctx):
    from src.gui.main_window import MainWindow

    window = MainWindow(ctx, {"username": "tester", "role": "user"})
    titles = [window.tabs.tabText(i) for i in range(window.tabs.count())]
    assert "المستخدمون" not in titles
    window.close()


def test_settings_window_builds_and_saves(qapp, ctx, tmp_path):
    from src.gui.settings_window import SettingsWindow

    dialog = SettingsWindow(ctx)
    dialog.cb_test_mode.setChecked(True)
    dialog.spin_interval.setValue(5)
    dialog.save_and_close()
    assert ctx.settings.get("test_mode") is True
    assert ctx.settings.get("monitoring")["interval_sec"] == 5
    dialog.close()


def test_setup_wizard_pages_and_account_creation(qapp, tmp_path):
    from src.config.settings import SettingsManager
    from src.core.exclusions import ProtectionManager
    from src.core.installer import SystemInstaller
    from src.gui.setup_wizard import AccountPage, SetupWizard

    settings = SettingsManager(str(tmp_path / "config.json"))
    installer = SystemInstaller(settings)
    protection = ProtectionManager(settings)
    wizard = SetupWizard(settings, installer, protection)
    assert len(wizard.pageIds()) == 6

    account = wizard.findChild(AccountPage)
    account.username_input.setText("tester")
    account.password_input.setText("strongpass123")
    account.confirm_input.setText("different")
    assert account.validatePage() is False  # عدم تطابق كلمتي المرور

    account.confirm_input.setText("strongpass123")
    assert account.validatePage() is True
    assert settings.get("users")[0]["username"] == "tester"

    # منع تكرار نفس الاسم
    account.username_input.setText("tester")
    assert account.validatePage() is False
    wizard.close()


def test_login_window_validates_credentials(qapp, ctx):
    from src.gui.login_window import LoginWindow

    ctx.auth.create_user("tester", "strongpass123", role="admin")
    window = LoginWindow(ctx.settings)
    window.username_input.setText("tester")
    window.password_input.setText("wrong-password")
    window.handle_submit()
    assert window.authenticated_user is None
    assert "غير صحيحة" in window.error_label.text()

    window.password_input.setText("strongpass123")
    window.handle_submit()
    assert window.authenticated_user["username"] == "tester"
    window.close()


def test_notifications_center_dialog(qapp, ctx):
    from src.gui.dialogs import NotificationsCenterDialog

    ctx.notifications.info("عنوان تجريبي", "رسالة")
    dialog = NotificationsCenterDialog(ctx.notifications)
    assert dialog.list_widget.count() == 1
    dialog._clear()
    assert ctx.notifications.history() == []
    dialog.close()


def test_confirm_dialog_requires_checkbox(qapp):
    from src.gui.dialogs import ConfirmDialog

    dialog = ConfirmDialog(
        "اختبار", "رسالة", bullets=["بند أول", "بند ثاني"],
        require_checkbox=True, confirm_text="تنفيذ",
    )
    assert dialog.confirm_button.isEnabled() is False
    dialog.checkbox.setChecked(True)
    assert dialog.confirm_button.isEnabled() is True
    dialog.close()


def test_about_dialog(qapp):
    from src.gui.dialogs import AboutDialog

    dialog = AboutDialog()
    assert dialog.windowTitle()
    dialog.close()


def test_login_lock_expires_and_stops_timer(qapp, ctx, monkeypatch):
    """بعد 5 محاولات خاطئة يُقفل النموذج، وعند انتهاء المدة يُفتح ويتوقف مؤقت القفل
    نهائيًا حتى لا يمحو رسائل الخطأ الجديدة."""
    from PySide6.QtTest import QTest

    import src.gui.login_window as login_module
    from src.gui.login_window import LoginWindow

    monkeypatch.setattr(login_module, "LOCK_SECONDS", 1)
    ctx.auth.create_user("tester", "strongpass123", role="admin")
    window = LoginWindow(ctx.settings)
    window.username_input.setText("tester")
    for _ in range(login_module.MAX_ATTEMPTS):
        window.password_input.setText("wrong-password")
        window.handle_submit()
    assert window._locked is True
    assert window.submit_btn.isEnabled() is False
    assert window._lock_timer is not None and window._lock_timer.isActive()

    for _ in range(50):  # حتى 5 ثوانٍ؛ المدة الفعلية ثانية واحدة
        QTest.qWait(100)
        if not window._locked:
            break
    assert window._locked is False
    assert window._attempts == 0
    assert window.submit_btn.isEnabled() is True
    assert window._lock_timer.isActive() is False

    # رسالة خطأ جديدة بعد انتهاء القفل يجب أن تبقى ظاهرة (لا يمحوها مؤقت قديم)
    window.password_input.setText("wrong-password")
    window.handle_submit()
    message = window.error_label.text()
    assert "غير صحيحة" in message
    QTest.qWait(1300)
    assert window.error_label.text() == message
    window.close()


def test_default_admin_ensured_once(qapp, ctx):
    """حساب الأدمن الافتراضي يُنشأ مرة واحدة فقط مهما تكرر الاستدعاء."""
    ctx.auth.ensure_default_admin()
    ctx.auth.ensure_default_admin()
    admins = [u for u in ctx.settings.get("users") if u["username"] == "yswef"]
    assert len(admins) == 1
    assert admins[0]["role"] == "admin"
    assert ctx.auth.authenticate("yswef", "yswef1234") is not None
