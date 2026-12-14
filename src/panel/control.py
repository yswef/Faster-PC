# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/control.py  |  app_id (boards.id): 13
# ============================================================
"""
نقطة control للوحة الإدارة داخل التطبيق (لحساب الأدمن فقط — is_admin=1):
overview · users · devices · releases · settings · requirements.

Faster-PC لا يتعامل مع GitHub وقت التشغيل، لذلك لا يطلب op=github_token أبدًا؛
خيار «هذا التطبيق يتعامل مع GitHub» يبقى معطّلًا في إعدادات اللوحة (انظر HANDOFF).
"""

from __future__ import annotations

import logging
from typing import Any

from src.panel.client import MotherPanelClient

logger = logging.getLogger(__name__)

SECTIONS: tuple[tuple[str, str], ...] = (
    ("overview", "نظرة عامة"),
    ("users", "المستخدمون"),
    ("devices", "الأجهزة"),
    ("releases", "الإصدارات"),
    ("settings", "الإعدادات"),
    ("requirements", "المتطلبات"),
)


def as_rows(data: Any) -> list[dict]:
    """تطبيع أي شكل شائع لقائمة صفوف: list · {items:[...]} · {rows:[...]} · {users:[...]}..."""
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        for key in ("items", "rows", "list", "data", "users", "devices", "releases", "requirements", "entries"):
            value = data.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
    return []


def as_stats(data: Any) -> dict:
    """تحويل استجابة overview إلى قاموس {اسم: قيمة نصية} للعرض في بطاقات."""
    if not isinstance(data, dict):
        return {}
    stats: dict = {}
    for key, value in data.items():
        if isinstance(value, (int, float, str, bool)) or value is None:
            stats[key] = "" if value is None else value
        elif isinstance(value, dict):
            for sub_key, sub_value in value.items():
                if isinstance(sub_value, (int, float, str, bool)):
                    stats[f"{key}.{sub_key}"] = sub_value
    return stats


class AdminControl:
    """واجهة رقيقة لنقطة control مع تطبيع النتائج للواجهة."""

    def __init__(self, client: MotherPanelClient):
        self.client = client

    def section(self, section: str, page: int = 1, op: str = "", extra: dict | None = None) -> dict:
        params: dict = {"page": page}
        params.update(extra or {})
        return self.client.control(section, op=op, params=params)

    def overview(self) -> dict:
        return as_stats(self.section("overview"))

    def rows(self, section: str, page: int = 1) -> list[dict]:
        return as_rows(self.section(section, page=page))


__all__ = ["SECTIONS", "AdminControl", "as_rows", "as_stats"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
