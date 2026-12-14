# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/identity.py  |  app_id (boards.id): 13
# ============================================================
"""
هوية التطبيق في «لوحة الأم» — ثوابت واحدة لا تتغير من مكان آخر.

- app_id = 13 هو معرّف التطبيق في اللوحة الأم (boards.id) ويُرسل في كل طلب.
- بيانات المطوّر تُسجَّل هنا وتظهر في «حول» وفي ترويسات طلبات الـ API.
- لا يحتوي هذا الملف أي توكن أو كلمة مرور.
"""

from __future__ import annotations

APP_ID = 13                     # boards.id في لوحة الأم
APP_KEY = "faster_pc"           # مفتاح نصي ثابت للتطبيق (للمسارات والأسماء)
APP_TYPE = "desktop"            # نوع التطبيق: سطح مكتب فقط
APP_PLATFORM = "windows"        # منصة التشغيل المستهدفة

DEVELOPER_NAME = "يوسف الحمزي"
DEVELOPER_NAME_EN = "Yousef Alhamzy"
# بريد المطوّر غير مُتاح وقت كتابة هذا الملف — مسجّل كمتطلب ناقص (info/high)
# في MOTHER_PANEL_HANDOFF.md؛ يُستكمل من المطوّر فقط ولا يُخمَّن هنا.
DEVELOPER_EMAIL = ""
DEVELOPER_URL = "https://github.com/yswef"

SIGNATURE = f"© {DEVELOPER_NAME_EN} ({DEVELOPER_NAME}) — Faster-PC (app_id {APP_ID})"


def user_agent(app_version: str) -> str:
    """User-Agent لطلبات الـ API (بدون أي بيانات حساسة)."""
    return f"FasterPC/{app_version} ({APP_PLATFORM}; {APP_KEY}; app_id={APP_ID})"


__all__ = [
    "APP_ID",
    "APP_KEY",
    "APP_TYPE",
    "APP_PLATFORM",
    "DEVELOPER_NAME",
    "DEVELOPER_NAME_EN",
    "DEVELOPER_EMAIL",
    "DEVELOPER_URL",
    "SIGNATURE",
    "user_agent",
]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
