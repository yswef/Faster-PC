# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/panel/telemetry.py  |  app_id (boards.id): 13
# ============================================================
"""
مقاييس خفيفة عبر نقطة telemetry (تنزيل/تقييم/استخدام) — بلا أي بيانات شخصية:
نوع الحدث، قيمة رقمية/نصية قصيرة، وقت، وإصدار التطبيق. لا تُرسل مسارات ولا أسماء ملفات.

تُفعَّل فقط إذا سمح بها خادم اللوحة (status.app.settings.telemetry_enabled) ولم يعطلها
المستخدم من الإعدادات. الفشل في الإرسال لا يعطّل شيئًا أبدًا.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone

from src.panel.client import MotherPanelClient, PanelError
from src.version import APP_VERSION

logger = logging.getLogger(__name__)

MAX_QUEUE = 200
BATCH_SIZE = 50


class Telemetry:
    def __init__(self, client: MotherPanelClient, enabled: bool = True, device_uid: str = ""):
        self.client = client
        self.enabled = enabled
        self.device_uid = device_uid
        self._queue: deque[dict] = deque(maxlen=MAX_QUEUE)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    def track(self, event_type: str, value=None, **meta) -> dict:
        event = {
            "type": str(event_type)[:64],
            "at": datetime.now(timezone.utc).isoformat(),
            "app_version": APP_VERSION,
            "value": value if isinstance(value, (int, float, str, bool)) or value is None else str(value),
            "meta": {str(k)[:32]: str(v)[:120] for k, v in meta.items()} if meta else {},
        }
        with self._lock:
            self._queue.append(event)
        return event

    def pending(self) -> int:
        with self._lock:
            return len(self._queue)

    def flush(self) -> int:
        """إرسال ما في الطابور على دفعات. يرجع عدد الأحداث المُرسلة (0 عند التعطيل/الفشل)."""
        if not self.enabled or not self.client.is_configured:
            return 0
        sent = 0
        while True:
            with self._lock:
                if not self._queue:
                    break
                batch = [self._queue.popleft() for _ in range(min(BATCH_SIZE, len(self._queue)))]
            try:
                self.client.telemetry(batch)
                sent += len(batch)
            except PanelError as exc:
                # إعادة الأحداث للطابور حتى لا تضيع عند خطأ شبكة مؤقت
                with self._lock:
                    for item in reversed(batch):
                        if len(self._queue) < MAX_QUEUE:
                            self._queue.appendleft(item)
                logger.info("Telemetry flush skipped: %s", exc.code)
                break
            time.sleep(0)
        return sent


__all__ = ["BATCH_SIZE", "MAX_QUEUE", "Telemetry"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
