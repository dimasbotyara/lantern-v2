"""
Lantern — Pinned Messages Dialog
Диалог закреплённых сообщений чата. Клик по сообщению — скролл к нему.
"""

from typing import Optional

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QLabel, QPushButton, QWidget
)
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt, pyqtSignal, QSize

from client.themes.fonts import get_font_family
from client.themes.catppuccin import Palette, AccentColor
from client.utils.helpers import format_timestamp, truncate_text


class PinnedMessagesDialog(QDialog):
    """
    Список закреплённых сообщений чата.

    Сигналы:
        message_selected(str): выбрано сообщение (message_id) — скролл к нему
    """

    message_selected = pyqtSignal(str)

    PREVIEW_LEN = 70

    def __init__(self, pinned: list[dict], palette: Palette, accent: AccentColor,
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("📌 Закреплённые сообщения")
        self.setMinimumSize(460, 400)
        self.setModal(True)

        self._palette = palette
        self._accent = accent

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel(f"📌 Закреплённые сообщения ({len(pinned)})")
        title.setObjectName("dialogTitle")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        self._list = QListWidget()
        self._list.setSpacing(2)
        self._list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._list.itemClicked.connect(self._on_item_clicked)
        layout.addWidget(self._list, 1)

        for pin in pinned:
            msg = pin.get("message") or {}
            item = QListWidgetItem()
            item.setData(Qt.UserRole, msg.get("id", ""))
            item.setSizeHint(QSize(0, 58))
            self._list.addItem(item)
            self._list.setItemWidget(item, self._create_item_widget(msg))

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        close_btn = QPushButton("Закрыть")
        close_btn.setObjectName("secondaryButton")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.reject)
        btn_row.addWidget(close_btn)

        layout.addLayout(btn_row)

    def _message_preview(self, msg: dict) -> str:
        """Человекочитаемое превью сообщения."""
        msg_type = msg.get("message_type", "text")
        content = msg.get("content") or ""

        if msg.get("is_deleted"):
            return "🚫 Сообщение удалено"
        if msg_type == "sticker":
            return "🎨 Стикер"
        if msg_type == "poll":
            return "📊 Опрос"
        if msg_type == "file":
            file_att = msg.get("file_attachment") or {}
            return f"📎 {file_att.get('original_filename', 'Файл')}"
        return content

    def _create_item_widget(self, msg: dict) -> QWidget:
        """Строка: автор + превью + дата закрепа."""
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(8)

        author = msg.get("author", {}) or {}

        info = QVBoxLayout()
        info.setSpacing(2)

        name_label = QLabel(author.get("display_name", "?"))
        name_label.setFont(QFont(get_font_family("ui"), 12, QFont.DemiBold))
        name_label.setStyleSheet(
            f"color: {author.get('nick_color', self._accent.hex)};"
            f"background: transparent;"
        )
        info.addWidget(name_label)

        preview_label = QLabel(truncate_text(self._message_preview(msg), self.PREVIEW_LEN))
        preview_label.setObjectName("chatItemPreview")
        preview_label.setWordWrap(True)
        info.addWidget(preview_label)

        row.addLayout(info, 1)

        time_label = QLabel(format_timestamp(msg.get("created_at"), show_date=True))
        time_label.setObjectName("chatItemTime")
        row.addWidget(time_label)

        return widget

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        message_id = item.data(Qt.UserRole)
        if message_id:
            self.message_selected.emit(message_id)
            self.accept()
