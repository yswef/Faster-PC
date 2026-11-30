# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: src/gui/other_apps.py  |  app_id (boards.id): 13
# ============================================================
"""
تبويب «تطبيقات أخرى» — بطاقات التطبيقات الشقيقة عند المطوّر من نقطة status
(كل تطبيق منفصل بمعرّفه وإحصاءاته في لوحة الأم). فتح الرابط يتم في المتصفح الافتراضي.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.gui.theme import COLORS
from src.version import APP_URL

logger = logging.getLogger(__name__)


class OtherAppsTab(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        head = QHBoxLayout()
        title = QLabel("تطبيقات المطوّر الأخرى")
        title.setStyleSheet(f"font-weight: bold; color: {COLORS['text']};")
        head.addWidget(title)
        head.addStretch()
        self.refresh_btn = QPushButton("تحديث القائمة")
        self.refresh_btn.setObjectName("primaryButton")
        self.refresh_btn.clicked.connect(self.refresh)
        head.addWidget(self.refresh_btn)
        layout.addLayout(head)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(f"color: {COLORS['text_muted']};")
        layout.addWidget(self.status_label)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.container = QWidget()
        self.cards_layout = QVBoxLayout(self.container)
        self.cards_layout.setSpacing(10)
        self.cards_layout.addStretch()
        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll, 1)

        self._show(self.ctx.panel.siblings())

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        if not self.ctx.panel.is_configured:
            self.status_label.setText("الاتصال بلوحة الأم غير مُعدّ — تعذّر جلب قائمة التطبيقات.")
            return
        self.status_label.setText("جارٍ جلب قائمة التطبيقات من لوحة الأم…")
        self.refresh_btn.setEnabled(False)

        def _load():
            self.ctx.panel.refresh_status()
            return self.ctx.panel.siblings()

        self.ctx.tasks.run(_load, on_success=self._loaded, on_error=self._error, label="تطبيقات أخرى")

    def _loaded(self, items: list[dict]) -> None:
        self.refresh_btn.setEnabled(True)
        self.status_label.setStyleSheet(f"color: {COLORS['text_muted']};")
        self.status_label.setText(f"عدد التطبيقات: {len(items)}")
        self._show(items)

    def _error(self, message: str) -> None:
        self.refresh_btn.setEnabled(True)
        self.status_label.setStyleSheet(f"color: {COLORS['danger']};")
        self.status_label.setText(str(message))

    def _clear(self) -> None:
        while self.cards_layout.count() > 1:
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _show(self, items: list[dict]) -> None:
        self._clear()
        if not items:
            placeholder = QLabel(
                "لا توجد تطبيقات شقيقة في لوحة الأم حاليًا.\n"
                f"يمكنك دائمًا زيارة صفحة المطوّر: {APP_URL}"
            )
            placeholder.setWordWrap(True)
            placeholder.setStyleSheet(f"color: {COLORS['text_muted']}; padding: 12px;")
            self.cards_layout.insertWidget(0, placeholder)
            return
        for index, app in enumerate(items):
            self.cards_layout.insertWidget(index, self._make_card(app))

    def _make_card(self, app: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 10, 14, 10)
        badge = QLabel((str(app.get("name") or "?")[:1] or "?").upper())
        badge.setFixedSize(40, 40)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(
            f"background: {COLORS['accent']}; color: white; border-radius: 20px; font-weight: bold; font-size: 18px;"
        )
        row.addWidget(badge)
        text_col = QVBoxLayout()
        name = str(app.get("name") or "")
        version = str(app.get("version") or "")
        title = QLabel(f"<b>{name}</b>" + (f"  <span style='color:{COLORS['text_muted']}; font-size:11px;'>v{version}</span>" if version else ""))
        title.setTextFormat(Qt.RichText)
        text_col.addWidget(title)
        description = str(app.get("description") or app.get("summary") or "")
        desc_label = QLabel(description)
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet(f"color: {COLORS['text_muted']}; font-size:12px;")
        text_col.addWidget(desc_label)
        row.addLayout(text_col, 1)
        url = str(app.get("url") or app.get("link") or "")
        if url:
            btn = QPushButton("فتح")
            btn.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            row.addWidget(btn)
        return card


__all__ = ["OtherAppsTab"]

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
