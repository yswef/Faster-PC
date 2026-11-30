# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/client.py  |  app_id (boards.id): 13
# ============================================================
"""
عميل بوابة الـ API في لوحة الأم (JSON فقط — لا HTML أبدًا).

عقد الاستجابة المتوقع من كل نقطة:
    {"ok": true,  "req_id": "<نفس X-Req-Id>", "data": {...}}
    {"ok": false, "req_id": "...", "error": {"code": "...", "message": "...", "details": {...}}}
وأي استجابة JSON بدون مفتاح ok تُعامل كأنها data مباشرة (تسامح).

الترويسات المرسلة في كل طلب:
    X-App-Token: توكن التطبيق من اللوحة الأم (لا يُسجَّل أبدًا)
    X-App-Id: 13  •  X-Req-Id: معرّف فريد لكل طلب (يُسجَّل في audit_log/sync_log)
    Authorization: Bearer <session_token>  عند وجود جلسة
"""

from __future__ import annotations

import json
import logging
import ssl
import uuid
from typing import Any, Protocol
from urllib import error, parse, request

from src.panel.config import PanelConfig
from src.panel.identity import APP_ID, user_agent
from src.version import APP_VERSION

logger = logging.getLogger(__name__)


class PanelError(Exception):
    """خطأ موحّد من بوابة الـ API (شبكة / HTTP / منطقي). يحمل code و req_id للدعم."""

    AUTH_CODES = {"unauthorized", "session_expired", "forbidden", "not_admin", "invalid_token"}

    def __init__(
        self,
        message: str,
        *,
        status: int = 0,
        code: str = "",
        req_id: str = "",
        data: dict | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.code = code or (f"http_{status}" if status else "error")
        self.req_id = req_id
        self.data = data or {}

    @property
    def is_auth_error(self) -> bool:
        return self.status in (401, 403) or self.code in self.AUTH_CODES

    @property
    def is_conflict(self) -> bool:
        return self.status == 409 or self.code == "sync_conflict"

    @property
    def is_network_error(self) -> bool:
        return self.code in {"network", "timeout"}


class Transport(Protocol):
    """طبقة النقل: تُرجع (status, body) — قابلة للاستبدال في الاختبارات."""

    def call(self, method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:  # pragma: no cover
        ...


class UrllibTransport:
    """نقل حقيقي عبر urllib من المكتبة القياسية (بدون اعتماديات إضافية)."""

    def __init__(self, timeout: float = 15.0):
        self.timeout = timeout

    def call(self, method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
        req = request.Request(url, data=body, method=method, headers=headers)
        context = ssl.create_default_context()
        try:
            with request.urlopen(req, timeout=self.timeout, context=context) as resp:
                return resp.status, resp.read()
        except error.HTTPError as exc:  # 4xx/5xx تحمل جسم JSON من اللوحة
            try:
                payload = exc.read()
            except Exception:  # pragma: no cover
                payload = b""
            return exc.code, payload
        except error.URLError as exc:
            reason = str(exc.reason or exc)
            if "timed out" in reason.lower() or isinstance(exc.reason, TimeoutError):
                raise PanelError("انتهت مهلة الاتصال بلوحة الأم.", code="timeout") from exc
            raise PanelError(f"تعذر الاتصال بلوحة الأم: {reason}", code="network") from exc
        except (TimeoutError, OSError) as exc:
            raise PanelError(f"تعذر الاتصال بلوحة الأم: {exc}", code="network") from exc


class MotherPanelClient:
    """كل النقاط المطلوبة من بوابة /api/v1 — بنطاق app_id صارم في كل طلب."""

    def __init__(
        self,
        config: PanelConfig,
        transport: Transport | None = None,
        session_token: str = "",
        device: dict | None = None,
    ):
        self.config = config
        self.transport = transport or UrllibTransport(timeout=config.timeout_sec)
        self.session_token = session_token
        self.device = dict(device or {})

    # ------------------------------------------------------------------
    @property
    def is_configured(self) -> bool:
        return self.config.is_configured

    def set_session(self, token: str) -> None:
        self.session_token = token or ""

    def _url(self, path: str, params: dict | None = None) -> str:
        url = f"{self.config.api_base}/{path.lstrip('/')}"
        if params:
            clean = {k: v for k, v in params.items() if v is not None and v != ""}
            if clean:
                url += "?" + parse.urlencode(clean)
        return url

    def _headers(self, req_id: str, has_body: bool, authenticated: bool) -> dict:
        headers = {
            "Accept": "application/json",
            "X-App-Token": self.config.app_token,
            "X-App-Id": str(self.config.app_id),
            "X-Req-Id": req_id,
            "User-Agent": user_agent(APP_VERSION),
        }
        if has_body:
            headers["Content-Type"] = "application/json"
        if authenticated and self.session_token:
            headers["Authorization"] = f"Bearer {self.session_token}"
        headers.update(self.config.extra_headers)
        return headers

    # ------------------------------------------------------------------
    def request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        params: dict | None = None,
        authenticated: bool = True,
        raw: bool = False,
    ) -> Any:
        """تنفيذ طلب JSON. يرجع data (أو الاستجابة كاملة عند raw=True)."""
        if not self.config.is_configured:
            raise PanelError("لم يتم إعداد الاتصال بلوحة الأم.", code="not_configured")
        req_id = uuid.uuid4().hex
        url = self._url(path, params)
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        headers = self._headers(req_id, has_body=data is not None, authenticated=authenticated)
        try:
            status, payload = self.transport.call(method.upper(), url, headers, data)
        except PanelError:
            raise
        except Exception as exc:  # pragma: no cover - أي خطأ غير متوقع في النقل
            raise PanelError(f"خطأ في الاتصال بلوحة الأم: {exc}", code="network") from exc

        try:
            parsed = json.loads(payload.decode("utf-8")) if payload else {}
        except (ValueError, UnicodeDecodeError) as exc:
            raise PanelError(
                f"استجابة غير صالحة من لوحة الأم (HTTP {status}).", status=status, code="bad_response", req_id=req_id
            ) from exc

        if not isinstance(parsed, dict):
            parsed = {"ok": True, "req_id": req_id, "data": parsed}
        if "ok" not in parsed:  # تسامح: استجابة بدون غلاف
            parsed = {"ok": True, "req_id": req_id, "data": parsed}

        ok = bool(parsed.get("ok"))
        response_req_id = str(parsed.get("req_id") or req_id)
        if not ok:
            err = parsed.get("error") or {}
            message = str(err.get("message") or parsed.get("message") or f"رفضت لوحة الأم الطلب (HTTP {status}).")
            code = str(err.get("code") or (f"http_{status}" if status else "error"))
            details = err.get("details") if isinstance(err.get("details"), dict) else {}
            logger.warning("Panel API %s %s -> %s code=%s req_id=%s", method.upper(), path, status, code, response_req_id)
            raise PanelError(message, status=status, code=code, req_id=response_req_id, data=details)
        if status >= 400:
            raise PanelError(f"خطأ من لوحة الأم (HTTP {status}).", status=status, req_id=response_req_id)

        logger.debug("Panel API %s %s -> %s req_id=%s", method.upper(), path, status, response_req_id)
        if raw:
            return parsed
        data_out = parsed.get("data")
        return data_out if data_out is not None else {}

    # ------------------------------------------------------------------
    # النقاط المطلوبة
    # ------------------------------------------------------------------
    def status(self) -> dict:
        """حالة التطبيق + الإعدادات + التحديثات + التطبيقات الشقيقة."""
        return self.request("GET", "status", authenticated=False)

    def register(self, email: str, password: str, name: str = "") -> dict:
        return self.request(
            "POST",
            "auth/register",
            body={"email": email, "password": password, "name": name, "device": self.device},
            authenticated=False,
        )

    def login(self, email: str, password: str) -> dict:
        return self.request(
            "POST",
            "auth/login",
            body={"email": email, "password": password, "device": self.device},
            authenticated=False,
        )

    def session(self) -> dict:
        return self.request("GET", "auth/session")

    def logout(self) -> dict:
        return self.request("POST", "auth/logout")

    def sync_push(self, payload: dict, base_version: int | None) -> dict:
        """دفع الإعدادات المحلية مع إصدار المزامنة الأساسي (لكشف التعارض)."""
        return self.request(
            "POST",
            "sync",
            body={"op": "push", "device_uid": self.device.get("uid", ""), "base_version": base_version, "payload": payload},
        )

    def sync_pull(self, since_version: int | None) -> dict:
        return self.request(
            "POST",
            "sync",
            body={"op": "pull", "device_uid": self.device.get("uid", ""), "since_version": since_version},
        )

    def releases_check(self, current_version: str, channel: str = "stable") -> dict:
        return self.request(
            "GET", "releases/check", params={"current": current_version, "channel": channel}, authenticated=False
        )

    def license_verify(self, license_key: str) -> dict:
        return self.request(
            "POST", "licenses/verify", body={"license_key": license_key, "device": self.device}
        )

    def license_activate(self, license_key: str) -> dict:
        return self.request(
            "POST", "licenses/activate", body={"license_key": license_key, "device": self.device}
        )

    def telemetry(self, events: list[dict]) -> dict:
        return self.request("POST", "telemetry", body={"device_uid": self.device.get("uid", ""), "events": events})

    def control(self, section: str, op: str = "", params: dict | None = None) -> dict:
        """نظرة عامة/مستخدمون/أجهزة/إصدارات/إعدادات/متطلبات — لحساب الأدمن فقط (is_admin=1)."""
        query = {"section": section, "op": op or None}
        query.update(params or {})
        return self.request("GET", "control", params=query)


__all__ = [
    "APP_ID",
    "MotherPanelClient",
    "PanelError",
    "Transport",
    "UrllibTransport",
]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
