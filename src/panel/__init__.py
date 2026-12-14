# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  package: src/panel  |  app_id (boards.id): 13
# ============================================================
"""
حزمة الاندماج مع «لوحة الأم» لتطبيق Faster-PC (سطح مكتب).

الترتيب المنطقي للوحدات:
  identity  → ثوابت التطبيق والمطوّر (app_id=13)
  config    → إعدادات الاتصال (base_url + X-App-Token) من البيئة أو panel.json
  client    → عميل /api/v1 (JSON فقط، X-App-Id/X-Req-Id/Bearer)
  session   → الجلسة المحلية + معرّف الجهاز
  auth      → auth/register · login · session · logout (is_admin من الخادم)
  sync      → sync push/pull مع sync_version وكشف التعارض
  updates   → releases/check (full/sub/min_version)
  licenses  → licenses/verify · activate
  telemetry → telemetry (أحداث خفيفة بلا بيانات شخصية)
  control   → control (لوحة الإدارة للأدمن) + status (التطبيقات الشقيقة)
  service   → PanelService: الواجهة الواحدة للواجهة الرسومية
"""

from src.panel.client import MotherPanelClient, PanelError, UrllibTransport
from src.panel.config import PanelConfig, load_config, save_config
from src.panel.identity import APP_ID, DEVELOPER_NAME, DEVELOPER_NAME_EN, SIGNATURE
from src.panel.service import PanelService
from src.panel.session import SessionStore

__all__ = [
    "APP_ID",
    "DEVELOPER_NAME",
    "DEVELOPER_NAME_EN",
    "SIGNATURE",
    "MotherPanelClient",
    "PanelConfig",
    "PanelError",
    "PanelService",
    "SessionStore",
    "UrllibTransport",
    "load_config",
    "save_config",
]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
