# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/gui/admin_panel.py  |  app_id (boards.id): 13
# ============================================================
"""
تبويب «لوحة التحكم» داخل التطبيق — لحساب الأدمن فقط (app_users.is_admin = 1).

يعرض بيانات التطبيق من نقطة control في لوحة الأم فقط (لا قاعدة بيانات مباشرة):
نظرة عامة (إحصائيات) · المستخدمون · الأجهزة · الإصدارات · الإعدادات · المتطلبات.
الحسابات العادية لا يظهر لها هذا التبويب أصلًا، والخادم يرفض الطلب لغير الأدمن.
"""

from __future__ import annotations

import logging

from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.gui.theme import COLORS
from src.gui.widgets import Card
from src.panel.control import SECTIONS, as_rows, as_stats

logger = logging.getLogger(__name__)

STAT_LABELS = {
    "users": "المستخدمون",
    "users_count": "المستخدمون",
    "total_users": "إجمالي المستخدمين",
    "active_users": "مستخدمون نشطون",
    "devices": "الأجهزة",
    "devices_count": "الأجهزة",
    "sessions": "الجلسات",
    "downloads": "التنزيلات",
    "downloads_count": "التنزيلات",
    "licenses": "التراخيص",
    "licenses_count": "التراخيص",
    "ratings": "التقييمات",
    "rating": "متوسط التقييم",
    "rating_avg": "متوسط التقييم",
    "version": "الإصدار",
    "latest_version": "آخر إصدار",
    "min_version": "أدنى إصدار",
    "enabled": "مفعّل",
    "updated_at": "آخر تحديث",
}


def _pretty_key(key: str) -> str:
    if key in STAT_LABELS:
        return STAT_LABELS[key]
    return key.replace("_", " ").replace(".", " — ")


class AdminPanelTab(QWidget):
    """لوحة إدارة التطبيق من لوحة الأم (قراءة فقط من التطبيق)."""

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        head = QHBoxLayout()
        title = QLabel("لوحة التحكم — بيانات Faster-PC من لوحة الأم (app_id 13)")
        title.setStyleSheet(f"font-weight: bold; color: {COLORS['text']};")
        head.addWidget(title)
        head.addStretch()
        head.addWidget(QLabel("القسم:"))
        self.section_combo = QComboBox()
        for key, label in SECTIONS:
            self.section_combo.addItem(label, key)
        self.section_combo.currentIndexChanged.connect(self.refresh)
        head.addWidget(self.section_combo)
        self.refresh_btn = QPushButton("تحديث")
        self.refresh_btn.setObjectName("primaryButton")
        self.refresh_btn.clicked.connect(self.refresh)
        head.addWidget(self.refresh_btn)
        layout.addLayout(head)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(f"color: {COLORS['text_muted']};")
        layout.addWidget(self.status_label)

        self.stats_card = Card("إحصائيات")
        self.stats_grid = QGridLayout()
        self.stats_grid.setHorizontalSpacing(12)
        self.stats_grid.setVerticalSpacing(10)
        self.stats_card.add_layout(self.stats_grid)
        layout.addWidget(self.stats_card)

        table_card = Card("التفاصيل")
        self.table = QTableWidget(0, 1)
        self.table.setHorizontalHeaderLabels(["—"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(220)
        table_card.add(self.table)
        layout.addWidget(table_card, 1)

        if not self.ctx.panel.is_configured:
            self.status_label.setText("الاتصال بلوحة الأم غير مُعدّ — لا توجد بيانات لعرضها.")
            self._show_stats({"الحالة": "غير متصل"})
        else:
            self.status_label.setText("اضغط «تحديث» لجلب البيانات من لوحة الأم.")

    # ------------------------------------------------------------------
    @property
    def section(self) -> str:
        return str(self.section_combo.currentData() or "overview")

    def refresh(self) -> None:
        if not self.ctx.panel.is_configured:
            self.status_label.setText("الاتصال بلوحة الأم غير مُعدّ.")
            return
        section = self.section
        self.status_label.setText("جارٍ الجلب من لوحة الأم…")
        self.refresh_btn.setEnabled(False)
        self.ctx.tasks.run(
            lambda: self.ctx.panel.control.section(section, page=1),
            on_success=self._show,
            on_error=self._error,
            label=f"لوحة التحكم: {section}",
        )

    def _error(self, message: str) -> None:
        self.refresh_btn.setEnabled(True)
        self.status_label.setStyleSheet(f"color: {COLORS['danger']};")
        self.status_label.setText(str(message))

    def _show(self, data: dict) -> None:
        self.refresh_btn.setEnabled(True)
        self.status_label.setStyleSheet(f"color: {COLORS['text_muted']};")
        section = self.section
        if section == "overview":
            stats = as_stats(data)
            self._show_stats(stats or {"الحالة": "لا توجد بيانات"})
            self._show_rows([])
            self.status_label.setText(f"تم جلب النظرة العامة ({len(stats)} مؤشرًا).")
            return
        rows = as_rows(data)
        self._show_rows(rows)
        total = ""
        if isinstance(data, dict):
            for key in ("total", "count"):
                if key in data:
                    total = f" من {data[key]}"
        self.status_label.setText(f"تم جلب {len(rows)} سجلًا{total}.")
        if not rows:
            self._show_stats({"السجلات": "0"})

    def _show_stats(self, stats: dict) -> None:
        while self.stats_grid.count():
            item = self.stats_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if not stats:
            return
        columns = 4
        for index, (key, value) in enumerate(list(stats.items())[:24]):
            cell = QLabel(
                f"<div style='color:{COLORS['text_muted']}; font-size:11px;'>{_pretty_key(str(key))}</div>"
                f"<div style='font-size:16px; font-weight:bold; color:{COLORS['text']};'>{value if value != '' else '—'}</div>"
            )
            cell.setStyleSheet(f"background: {COLORS['panel_alt']}; border-radius: 6px; padding: 8px;")
            self.stats_grid.addWidget(cell, index // columns, index % columns)

    def _show_rows(self, rows: list[dict]) -> None:
        if not rows:
            self.table.setRowCount(0)
            self.table.setColumnCount(1)
            self.table.setHorizontalHeaderLabels(["—"])
            return
        headers: list[str] = []
        for row in rows:
            for key in row.keys():
                if key not in headers:
                    headers.append(key)
        preferred = ["id", "email", "name", "username", "is_admin", "role", "status", "version", "device_uid", "platform", "created_at", "last_seen"]
        headers.sort(key=lambda h: (preferred.index(h) if h in preferred else len(preferred), h))
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels([_pretty_key(h) for h in headers])
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, key in enumerate(headers):
                value = row.get(key, "")
                if isinstance(value, bool):
                    text = "نعم" if value else "لا"
                elif isinstance(value, (dict, list)):
                    text = str(value)
                else:
                    text = "" if value is None else str(value)
                self.table.setItem(r, c, QTableWidgetItem(text))


__all__ = ["AdminPanelTab"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
