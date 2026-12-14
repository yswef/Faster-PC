<!-- ============================================================
  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
  file: mother_panel/MOTHER_PANEL_HANDOFF.md  |  app_id (boards.id): 13
============================================================ -->

# دليل تسليم اندماج Faster-PC مع «لوحة الأم» (Mother Panel)

- **معرّف التطبيق (`app_id` / `boards.id`)**: `13`
- **المفتاح (`app_key`)**: `faster_pc`
- **النوع**: تطبيق سطح مكتب (`desktop` / `windows`)
- **المطوّر**: يوسف الحمزي (Yousef Alhamzy) — `https://github.com/yswef`

---

## 1. الملفات المُنشأة والمعدّلة في المستودع

| المسار | الدور |
|---|---|
| `src/panel/identity.py` | ثوابت الهوية (`APP_ID=13`, `APP_KEY`, `APP_TYPE`, بيانات المطوّر) |
| `src/panel/config.py` | تحميل/حفظ إعدادات الاتصال (`panel.json` أو `FASTERPC_PANEL_URL` / `FASTERPC_PANEL_TOKEN`) مع إخفاء التوكن في السجلات |
| `src/panel/client.py` | عميل `/api/v1` (JSON فقط، `X-App-Token`, `X-App-Id: 13`, `X-Req-Id`, `Authorization: Bearer`) |
| `src/panel/session.py` | تخزين الجلسة وحالة الترخيص وذاكرة الحالة محليًا (`panel_session.json`) + بصمة الجهاز |
| `src/panel/auth.py` | تسجيل الدخول/إنشاء حساب/استعادة الجلسة/الخروج (`is_admin` من الخادم) |
| `src/panel/sync.py` | مزامنة الإعدادات (`SYNC_KEYS` فقط؛ `LOCAL_ONLY_KEYS` لا تغادر الجهاز) مع كشف التعارض (`server-wins`) |
| `src/panel/updates.py` | فحص التحديثات (`releases/check`: `full` / `sub` / `min_version` / `permissions_changed`) |
| `src/panel/licenses.py` | التحقق من الترخيص وتفعيله (تُستخدم فقط عند تفعيل `licenses_enabled`) |
| `src/panel/telemetry.py` | تجميع وإرسال أحداث Telemetry خفيفة بلا بيانات شخصية |
| `src/panel/control.py` | واجهة أقسام لوحة الإدارة للأدمن (`overview`, `users`, `devices`, `releases`, `settings`, `requirements`) |
| `src/panel/service.py` | طبقة الخدمة الموحّدة `PanelService` |
| `src/gui/panel_login_window.py` | شاشة الدخول الإلزامية وإعداد الاتصال أول مرة |
| `src/gui/admin_panel.py` | تبويب «لوحة التحكم» (يظهر للأدمن فقط عند `is_admin=1`) |
| `src/gui/other_apps.py` | تبويب «تطبيقات أخرى» لعرض التطبيقات الشقيقة من `status` |
| `src/core/app_context.py` | ربط `self.panel = PanelService(self.settings)` |
| `src/gui/app.py` | حلقة الدخول الإلزامي، فحص التحديثات، وإرسال Telemetry كل 10 دقائق |
| `src/gui/main_window.py` | استبدال تبويب المستخدمين المحلي بتبويبي «لوحة التحكم» و«تطبيقات أخرى» |
| `tests/test_panel.py` | 24 اختبار وحدة لتكامل لوحة الأم |

---

## 2. نقاط الـ API المستخدمة (`/api/v1`)

- `GET /api/v1/status` — حالة التطبيق، الإعدادات (`app_settings_kv`)، والتطبيقات الشقيقة (`siblings`).
- `POST /api/v1/auth/register` · `POST /api/v1/auth/login` · `GET /api/v1/auth/session` · `POST /api/v1/auth/logout` — الحسابات لكل تطبيق (`app_id=13`).
- `POST /api/v1/sync` (`op=push` / `op=pull`) — مزامنة الإعدادات مع `sync_version` وكشف التعارض.
- `GET /api/v1/releases/check` — فحص التحديثات (`full` / `sub` / `min_version` / `permissions_changed`).
- `POST /api/v1/licenses/verify` · `POST /api/v1/licenses/activate` — التراخيص.
- `POST /api/v1/telemetry` — إرسال المقاييس.
- `GET /api/v1/control` — أقسام الإدارة للأدمن فقط (`is_admin=1`).

> **ملاحظة حول `content_packs` (`content`)**: لم يُضف عميل لحزم المحتوى لأن Faster-PC تطبيق سطح مكتب لا يعتمد على حزم محتوى إضافية.
> **ملاحظة حول GitHub (`op=github_token`)**: خيار `github_enabled` معطّل (`false`) في `settings.json`، والتطبيق لا يطلب `op=github_token` أبدًا.

---

## 3. الجداول المشتركة ونطاق `app_id=13`

جميع العمليات محصورة في الجداول المشتركة للوحة الأم بنطاق `app_id = 13` (لا توجد جداول مخصصة للتطبيق ولا وصول مباشر لقاعدة البيانات من التطبيق):
- `boards` (`id = 13`)
- `app_users` (`app_id`, `email UNIQUE`, `is_admin 0/1`)
- `app_sessions`
- `devices` (`UNIQUE(app_id, device_uid)`)
- `releases`
- `app_settings_kv`
- `app_requirements`
- `sync_log` و `audit_log` (كل طلب يحمل `X-Req-Id` فريدًا)

---

## 4. الصلاحيات والمتطلبات الناقصة

- **الصلاحيات**: `is_admin` يُقرأ من الخادم فقط (`app_users.is_admin`)، وتبويب «لوحة التحكم» لا يظهر إلا للأدمن مع تحقق الخادم عند كل طلب `control`.
- **متطلب ناقص (`info` / `high`)**: البريد الإلكتروني للمطوّر (`DEVELOPER_EMAIL`) غير متاح حاليًا ومُسجّل في `requirements.json` بحالة `missing`؛ يُستكمل لاحقًا من المطوّر.

---

## 5. خطوات التحقق (Verify)

1. تطبيق `mother_panel/map.json` على لوحة الأم (أو استيراد `app.json`، `settings.json`، `requirements.json`، `min_version.json`).
2. استدعاء `GET /api/v1/status` بترويسات `X-App-Token` و`X-App-Id: 13` و`X-Req-Id` والتأكد من عودة `"ok": true` و`"requires_login": true` و`"github_enabled": false`.
3. تشغيل التطبيق محليًا وإدخال رابط لوحة الأم و`X-App-Token` في شاشة الدخول، ثم تجربة تسجيل الدخول والمزامنة.

<!-- ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ==== -->
