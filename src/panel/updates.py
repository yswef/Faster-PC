# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/updates.py  |  app_id (boards.id): 13
# ============================================================
"""
فحص التحديثات عبر releases/check (إصدار كامل full + تحديثات فرعية sub + min_version).

لا يُحمَّل أي شيء تلقائيًا هنا: التطبيق يعرض التنبيه ويفتح رابط الإصدار،
والتثبيت يتم من الإصدار الكامل (Faster-PC-Setup.exe أو FasterPC.exe).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


def parse_version(version: str) -> tuple[int, ...]:
    """'2.1.0' -> (2, 1, 0)؛ أي نص غير رقمي يُهمل. فارغ -> ()."""
    parts = re.findall(r"\d+", str(version or ""))
    return tuple(int(p) for p in parts)


def is_newer(candidate: str, current: str) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    if not a:
        return False
    if not b:
        return True
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


@dataclass
class UpdateInfo:
    current_version: str
    latest_version: str = ""
    min_version: str = ""
    has_update: bool = False
    forced: bool = False
    permissions_changed: bool = False
    full: dict = field(default_factory=dict)   # {version, url, size, notes, published_at}
    sub: dict = field(default_factory=dict)    # {version, url, notes}
    url: str = ""

    @property
    def message(self) -> str:
        if self.forced:
            return f"يتطلب التطبيق تحديثًا إجباريًا إلى الإصدار {self.min_version} أو أحدث."
        if self.has_update:
            return f"يتوفر إصدار جديد {self.latest_version} (الحالي {self.current_version})."
        return ""


def evaluate_release(release: dict | None, current_version: str) -> UpdateInfo:
    """تحويل استجابة releases/check إلى قرار واضح (تحديث/إجباري/لا شيء)."""
    release = release if isinstance(release, dict) else {}
    full = release.get("full") if isinstance(release.get("full"), dict) else {}
    sub = release.get("sub") if isinstance(release.get("sub"), dict) else {}
    info = UpdateInfo(current_version=current_version, full=full, sub=sub)
    latest = str(full.get("version") or sub.get("version") or release.get("latest_version") or "")
    info.latest_version = latest
    info.min_version = str(release.get("min_version") or "")
    info.permissions_changed = bool(release.get("permissions_changed"))
    info.url = str(full.get("url") or release.get("url") or "")
    info.has_update = bool(latest) and is_newer(latest, current_version)
    info.forced = bool(info.min_version) and parse_version(current_version) < parse_version(info.min_version)
    if info.has_update:
        logger.info("Update available: %s -> %s (forced=%s)", current_version, latest, info.forced)
    return info


__all__ = ["UpdateInfo", "evaluate_release", "is_newer", "parse_version"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
