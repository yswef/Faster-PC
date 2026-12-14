# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: tests/test_panel.py  |  app_id (boards.id): 13
# ============================================================
"""اختبارات الاندماج مع لوحة الأم (app_id=13) — عبر وسيط نقل وهمي بدون أي شبكة."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from src.panel import PanelConfig, PanelError, PanelService, SessionStore
from src.panel.auth import PanelAuthenticator, validate_credentials
from src.panel.client import MotherPanelClient
from src.panel.config import load_config, normalize_base_url, save_config
from src.panel.control import as_rows, as_stats
from src.panel.licenses import LicenseManager
from src.panel.session import app_user_from_panel
from src.panel.sync import SettingsSync, apply_payload, build_payload
from src.panel.telemetry import Telemetry
from src.panel.updates import evaluate_release, is_newer, parse_version

URL = "https://panel.example.com"
TOKEN = "app-token-12345678"
USER = {"id": 7, "email": "me@example.com", "name": "Me", "is_admin": 1}
SESSION = {"session_token": "sess-abc", "user": USER}


def ok(data):
    return 200, {"ok": True, "req_id": "r1", "data": data}


def fail(code, message, status=400, details=None):
    return status, {"ok": False, "req_id": "r1", "error": {"code": code, "message": message, "details": details or {}}}


class FakeTransport:
    """يسجل كل طلب ويرجع استجابات محددة مسبقًا حسب (method, path)."""

    def __init__(self, responses=None, default=None):
        self.calls: list[dict] = []
        self.responses = responses or {}
        self.default = default or fail("not_implemented", "no response", 500)

    def call(self, method, url, headers, body):
        parts = urlsplit(url)
        path = parts.path.split("/api/v1/", 1)[-1]
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        payload = json.loads(body.decode("utf-8")) if body else None
        self.calls.append({"method": method, "path": path, "query": query, "body": payload, "headers": headers})
        handler = self.responses.get((method, path), self.default)
        status, data = handler(method, path, query, payload, headers) if callable(handler) else handler
        return status, json.dumps(data).encode("utf-8")

    def last(self):
        return self.calls[-1]


def make_client(transport=None, session=""):
    return MotherPanelClient(PanelConfig(base_url=URL, app_token=TOKEN), transport or FakeTransport(), session_token=session,
                             device={"uid": "dev-1", "name": "pc", "platform": "Windows", "app_version": "2.1.0"})


# ---------------------------------------------------------------- config
def test_normalize_base_url():
    assert normalize_base_url("panel.example.com") == "https://panel.example.com"
    assert normalize_base_url("https://panel.example.com/") == "https://panel.example.com"
    assert normalize_base_url("https://panel.example.com/api/v1/") == "https://panel.example.com"
    assert normalize_base_url("http://localhost:8080/panel/") == "http://localhost:8080/panel"
    assert normalize_base_url("") == ""


def test_config_roundtrip_and_env_override(tmp_path, monkeypatch):
    path = str(tmp_path / "panel.json")
    monkeypatch.delenv("FASTERPC_PANEL_URL", raising=False)
    monkeypatch.delenv("FASTERPC_PANEL_TOKEN", raising=False)
    assert load_config(path).is_configured is False
    save_config(PanelConfig(base_url=URL, app_token=TOKEN), path)
    loaded = load_config(path)
    assert loaded.is_configured and loaded.api_base == f"{URL}/api/v1"
    assert TOKEN not in repr(loaded)  # التوكن مقنّع في repr
    monkeypatch.setenv("FASTERPC_PANEL_URL", "https://env.example.com")
    monkeypatch.setenv("FASTERPC_PANEL_TOKEN", "env-token")
    assert load_config(path).base_url == "https://env.example.com"


def test_config_masks_token():
    cfg = PanelConfig(base_url=URL, app_token="abcdefghijklmnop")
    assert "abcdefgh" not in repr(cfg) and "…" in cfg.masked_token


# ---------------------------------------------------------------- client
def test_client_headers_and_envelope():
    transport = FakeTransport({("GET", "auth/session"): ok({"user": USER})})
    client = make_client(transport, session="tok")
    data = client.session()
    assert data["user"]["email"] == USER["email"]
    call = transport.last()
    assert call["headers"]["X-App-Id"] == "13"
    assert call["headers"]["X-App-Token"] == TOKEN
    assert call["headers"]["Accept"] == "application/json"
    assert len(call["headers"]["X-Req-Id"]) == 32
    assert "Authorization" in call["headers"] and call["headers"]["Authorization"].startswith("Bearer ")


def test_client_req_id_unique_and_body_json():
    transport = FakeTransport({("POST", "auth/login"): ok(SESSION)})
    client = make_client(transport)
    client.login("me@example.com", "secret12")
    client.login("me@example.com", "secret12")
    ids = {c["headers"]["X-Req-Id"] for c in transport.calls}
    assert len(ids) == 2
    assert transport.last()["body"]["email"] == "me@example.com"
    assert transport.last()["body"]["device"]["uid"] == "dev-1"
    assert transport.last()["headers"]["Content-Type"] == "application/json"
    assert "Authorization" not in transport.last()["headers"]  # login بلا جلسة


def test_client_error_envelope_raises_panel_error():
    transport = FakeTransport({("GET", "auth/session"): fail("session_expired", "انتهت الجلسة", 401)})
    client = make_client(transport, session="old")
    with pytest.raises(PanelError) as info:
        client.session()
    assert info.value.code == "session_expired" and info.value.status == 401
    assert info.value.is_auth_error


def test_client_bad_json_and_not_configured():
    class Raw:
        def call(self, method, url, headers, body):
            return 200, b"<html>not json</html>"

    with pytest.raises(PanelError) as info:
        make_client(Raw()).status()
    assert info.value.code == "bad_response"
    with pytest.raises(PanelError) as info:
        MotherPanelClient(PanelConfig(), transport=FakeTransport()).status()
    assert info.value.code == "not_configured"


def test_client_control_query_and_sync_bodies():
    transport = FakeTransport({("GET", "control"): ok({"items": []}), ("POST", "sync"): ok({"sync_version": 3})})
    client = make_client(transport, session="tok")
    client.control("users", op="", params={"page": 1})
    assert transport.last()["query"] == {"section": "users", "page": "1"}
    client.sync_push({"monitoring": {}}, 2)
    assert transport.last()["body"]["op"] == "push" and transport.last()["body"]["base_version"] == 2
    client.sync_pull(None)
    assert transport.last()["body"]["op"] == "pull"


# ---------------------------------------------------------------- session/auth
def test_session_store_device_uid_stable_and_clear(tmp_path):
    store = SessionStore(str(tmp_path / "s.json"))
    uid = store.device_uid
    assert uid
    info = store.device_info()
    assert info["uid"] == uid and info["app_version"]
    store.session_token = "t"
    store.clear()
    assert SessionStore(str(tmp_path / "s.json")).device_uid == uid
    assert store.session_token == ""


def test_app_user_from_panel_admin_flag():
    assert app_user_from_panel(USER)["role"] == "admin"
    assert app_user_from_panel({"email": "x@y.z", "is_admin": 0})["role"] == "user"
    assert app_user_from_panel({"email": "x@y.z", "role": "admin"})["is_admin"] is True
    assert app_user_from_panel(None) is None


def test_validate_credentials():
    assert validate_credentials("bad", "12345678") == "أدخل بريدًا إلكترونيًا صحيحًا."
    assert "8" in validate_credentials("a@b.co", "short")
    assert validate_credentials("a@b.co", "longenough") == ""


def test_authenticator_login_restore_logout(tmp_path):
    transport = FakeTransport(
        {
            ("POST", "auth/login"): ok(SESSION),
            ("GET", "auth/session"): ok({"user": USER}),
            ("POST", "auth/logout"): ok({}),
        }
    )
    store = SessionStore(str(tmp_path / "s.json"))
    client = make_client(transport)
    auth = PanelAuthenticator(client, store)
    assert auth.restore() is None  # لا جلسة محفوظة → لا طلب
    user = auth.login("me@example.com", "secret12")
    assert user["username"] == "me@example.com" and auth.is_admin
    assert store.session_token == "sess-abc" and client.session_token == "sess-abc"
    assert PanelAuthenticator(client, SessionStore(str(tmp_path / "s.json"))).current_user["role"] == "admin"
    assert auth.restore()["email"] == "me@example.com"
    auth.logout()
    assert store.session_token == "" and client.session_token == ""


def test_authenticator_restore_rejected_and_logout_offline(tmp_path):
    transport = FakeTransport(
        {
            ("GET", "auth/session"): fail("session_expired", "منتهية", 401),
            ("POST", "auth/logout"): fail("network", "down", 503),
        }
    )
    store = SessionStore(str(tmp_path / "s.json"))
    store.session_token = "old"
    store.user = USER
    client = make_client(transport)
    auth = PanelAuthenticator(client, store)
    assert auth.restore() is None and store.session_token == "" and store.user is None
    store.session_token = "x"
    auth.logout()  # فشل الخادم لا يمنع الخروج المحلي
    assert store.session_token == ""


# ---------------------------------------------------------------- sync
def test_sync_payload_whitelist_and_apply(settings):
    settings.set("users", [{"username": "local"}], persist=False)
    settings.set("process_exclusions", ["a.exe"], persist=False)
    payload = build_payload(settings)
    assert "process_exclusions" in payload and "users" not in payload
    applied = apply_payload(settings, {"users": [{"username": "evil"}], "protected_apps": ["b.exe"]})
    assert applied == ["protected_apps"]
    assert settings.get("users") == [{"username": "local"}]


def test_sync_pull_and_push_and_conflict(settings, tmp_path):
    state = {"server_version": 5}

    def handler(method, path, query, body, headers):
        if body["op"] == "pull":
            return ok({"sync_version": state["server_version"], "payload": {"protected_apps": ["srv.exe"]}, "changed": True})
        if body["base_version"] != state["server_version"]:
            return fail("sync_conflict", "تعارض", 409, {"server_version": state["server_version"]})
        state["server_version"] += 1
        return ok({"sync_version": state["server_version"]})

    responses = {("POST", "sync"): handler}
    store = SessionStore(str(tmp_path / "s.json"))
    sync = SettingsSync(make_client(FakeTransport(responses)), store, settings)
    pulled = sync.pull()
    assert pulled.ok and pulled.version == 5 and pulled.applied_keys == ["protected_apps"]
    assert store.sync_version == 5
    pushed = sync.push()
    assert pushed.ok and pushed.pushed and store.sync_version == 6 and not pushed.conflict
    store.sync_version = 5  # نسخة قديمة → تعارض
    conflicted = sync.push()
    assert conflicted.conflict and conflicted.ok
    assert settings.get("protected_apps") == ["srv.exe"]


# ---------------------------------------------------------------- updates/licenses/telemetry/control
def test_updates_evaluate():
    assert parse_version("2.1.0") == (2, 1, 0) and parse_version("") == ()
    assert is_newer("2.2.0", "2.1.9") and not is_newer("2.1.0", "2.1.0") and not is_newer("x", "1.0")
    info = evaluate_release({"full": {"version": "2.2.0", "url": "u"}}, "2.1.0")
    assert info.has_update and not info.forced and info.url == "u" and "2.2.0" in info.message
    forced = evaluate_release({"min_version": "2.1.0"}, "2.0.3")
    assert forced.forced and not forced.has_update
    assert evaluate_release(None, "2.1.0").has_update is False


def test_licenses_verify_activate(tmp_path):
    transport = FakeTransport(
        {
            ("POST", "licenses/verify"): ok({"valid": True, "plan": "pro", "expires_at": "2027-01-01"}),
            ("POST", "licenses/activate"): ok({"activated": True, "status": "active", "plan": "pro"}),
        }
    )
    store = SessionStore(str(tmp_path / "s.json"))
    lic = LicenseManager(make_client(transport, session="tok"), store)
    assert lic.status["state"] == "none"
    assert lic.verify("KEY-1")["plan"] == "pro"
    assert lic.activate("KEY-1")["status"] == "active"
    assert LicenseManager(make_client(transport), SessionStore(str(tmp_path / "s.json"))).status["state"] == "active"


def test_telemetry_batches_and_retains_on_error():
    sent = []

    def handler(method, path, query, body, headers):
        sent.append(body["events"])
        return ok({"accepted": len(body["events"])})

    transport = FakeTransport({("POST", "telemetry"): handler})
    client = make_client(transport)
    telemetry = Telemetry(client, enabled=True)
    assert telemetry.flush() == 0
    for i in range(60):
        telemetry.track("clean", i, tab="x")
    assert telemetry.flush() == 60 and sum(len(b) for b in sent) == 60 and len(sent[0]) == 50
    assert sent[0][0]["meta"] == {"tab": "x"} and sent[0][0]["app_version"]
    # فشل الشبكة يحافظ على الأحداث
    broken = FakeTransport(default=fail("network", "down", 503))
    t2 = Telemetry(make_client(broken), enabled=True)
    t2.track("app_start")
    assert t2.flush() == 0 and t2.pending() == 1
    assert Telemetry(make_client(FakeTransport()), enabled=False).flush() == 0


def test_control_normalizers():
    assert as_rows({"items": [{"id": 1}, "bad"]}) == [{"id": 1}]
    assert as_rows([{"a": 1}]) == [{"a": 1}]
    assert as_rows({"stats": 1}) == []
    assert as_stats({"users": 5, "app": {"version": "2.1.0", "enabled": True}, "list": []}) == {
        "users": 5,
        "app.version": "2.1.0",
        "app.enabled": True,
    }
    assert as_stats("nope") == {}


# ---------------------------------------------------------------- service
def make_service(settings, tmp_path, responses=None, configured=True):
    transport = FakeTransport(responses)
    config = PanelConfig(base_url=URL, app_token=TOKEN) if configured else PanelConfig()
    return PanelService(settings, config=config, transport=transport, store_path=str(tmp_path / "panel.json"))


def test_service_login_after_login_hooks_and_siblings(settings, tmp_path):
    transport_responses = {
        ("POST", "auth/login"): ok(SESSION),
        ("GET", "status"): ok({
            "app": {"id": 13, "settings": {"telemetry_enabled": False, "sync_enabled": True}, "releases": {"full": {"version": "2.1.0"}}},
            "siblings": [{"id": 2, "name": "Other App", "url": "https://x"}, "bad"],
        }),
        ("POST", "sync"): ok({"sync_version": 2, "payload": {"protected_apps": ["z.exe"]}, "changed": True}),
    }
    service = make_service(settings, tmp_path, transport_responses)
    assert service.is_configured and service.current_user is None
    user = service.login("me@example.com", "secret12")
    assert user["role"] == "admin" and service.is_admin
    assert service.telemetry_enabled is False  # الخادم عطّل التتبّع
    assert service.sync_enabled
    assert [s["name"] for s in service.siblings()] == ["Other App"]
    assert settings.get("protected_apps") == ["z.exe"]
    assert service.check_updates().has_update is False  # من status دون استدعاء إضافي
    paths = [c["path"] for c in service.client.transport.calls]
    assert "releases/check" not in paths and paths.count("status") == 1
    service.logout()
    assert service.current_user is None


def test_service_after_login_is_best_effort_and_local_telemetry_opt_out(settings, tmp_path):
    service = make_service(settings, tmp_path, {("POST", "auth/login"): ok(SESSION)}, configured=True)
    service.client.transport.default = fail("network", "down", 503)  # status/sync غير متاحة
    notes = service.after_login()
    assert notes and any("حالة التطبيق" in n for n in notes) and any("مزامنة" in n for n in notes)
    settings.set("telemetry_enabled", False, persist=False)
    assert service.telemetry_enabled is False  # إيقاف محلي يتفوق على الخادم


def test_service_unconfigured_raises_not_configured(settings, tmp_path):
    service = make_service(settings, tmp_path, configured=False)
    assert service.siblings() == [] and service.telemetry.flush() == 0
    with pytest.raises(PanelError) as info:
        service.refresh_status()
    assert info.value.code == "not_configured"


# ---------------------------------------------------------------- GUI
@pytest.fixture()
def ctx(qapp, settings, tmp_path):
    from src.core.app_context import AppContext

    context = AppContext(settings)
    context.panel.store = SessionStore(str(tmp_path / "ctx-panel.json"))
    context.panel._build()
    return context


def test_panel_login_window_builds_unconfigured_without_network(qapp, settings, tmp_path):
    from src.gui.panel_login_window import PanelLoginWindow

    service = make_service(settings, tmp_path, configured=False)
    window = PanelLoginWindow(service)
    assert window.conn_box.isVisibleTo(window)  # صندوق الإعداد ظاهر
    assert window.authenticated_user is None
    window.handle_submit()  # غير مُعدّ → رسالة خطأ دون أي طلب شبكة
    assert window.error_label.text()
    assert service.client.transport.calls == []
    window.toggle_mode()
    assert window.submit_btn.text() == "إنشاء الحساب والدخول"
    window.close()


def test_admin_and_other_apps_tabs_build_without_network(qapp, ctx, tmp_path):
    from src.gui.admin_panel import AdminPanelTab
    from src.gui.other_apps import OtherAppsTab

    ctx.panel.store.status_cache = {"siblings": [{"id": 2, "name": "Sibling", "version": "1.0", "url": "https://s"}]}
    other = OtherAppsTab(ctx)
    assert other.cards_layout.count() == 2  # بطاقة + stretch
    admin = AdminPanelTab(ctx)
    assert admin.section == "overview"
    admin._show({"users": 3, "app": {"version": "2.1.0"}})
    assert admin.stats_grid.count() == 2
    admin.section_combo.setCurrentIndex(1)  # المستخدمون (غير مُعدّ → لا شبكة)
    assert admin.section == "users"
    admin._show({"items": [{"id": 1, "email": "a@b.co", "is_admin": True}], "total": 1})
    assert admin.table.rowCount() == 1 and admin.table.item(0, 2).text() == "نعم"
    assert "1 سجلًا" in admin.status_label.text()
    other.close()
    admin.close()


def test_login_window_allows_offline_mode(ctx):
    from src.gui.panel_login_window import PanelLoginWindow

    win = PanelLoginWindow(ctx.panel)
    win.continue_offline()
    assert win.offline_mode is True
    assert win.authenticated_user is not None
    assert win.authenticated_user["offline"] is True
    win.close()
