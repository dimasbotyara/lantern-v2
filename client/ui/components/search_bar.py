"""
Lantern — Search Bar
Панель поиска по сообщениям чата. Разворачивается под шапкой по кнопке 🔍.
Результаты — кликабельные, скроллят чат к найденному сообщению.
"""

from typing import Optional

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QLineEdit, QPushButton, QLabel
)
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt, pyqtSignal, QSize

from client.ui.components.icons import apply_icon
from client.themes.fonts import get_font_family
from client.themes.catppuccin import Palette, AccentColor
from client.utils.helpers import format_timestamp, truncate_text


class SearchBar(QWidget):
    """
    Панель поиска по сообщениям.

    Сигналы:
        search_submitted(str): запрос отправлен (Enter или кнопка)
        result_selected(dict): выбран результат (dict сообщения)
        close_requested(): закрыть панель
    """

    search_submitted = pyqtSignal(str)
    result_selected = pyqtSignal(dict)
    close_requested = pyqtSignal()

    PREVIEW_LEN = 60

    def __init__(self, palette: Palette, accent: AccentColor,
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("searchPanel")
        self._palette = palette
        self._accent = accent
        self._results: list[dict] = []
        self.setVisible(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(6)

        # === Строка ввода ===
        row = QHBoxLayout()
        row.setSpacing(8)

        self._input = QLineEdit()
        self._input.setObjectName("searchInput")
        self._input.setPlaceholderText("🔍 Поиск по сообщениям... (Enter)")
        self._input.returnPressed.connect(self._on_submit)
        self._input.textChanged.connect(self._on_text_changed)
        row.addWidget(self._input, 1)

        self._close_btn = QPushButton()
        self._close_btn.setObjectName("replyCloseButton")
        self._close_btn.setCursor(Qt.PointingHandCursor)
        self._close_btn.setToolTip("Закрыть поиск")
        self._close_btn.clicked.connect(self._on_close)
        self._apply_close_icon()
        row.addWidget(self._close_btn)

        layout.addLayout(row)

        # === Статус ===
        self._status_label = QLabel("")
        self._status_label.setObjectName("searchResultCount")
        self._status_label.setVisible(False)
        layout.addWidget(self._status_label)

        # === Результаты ===
        self._results_list = QListWidget()
        self._results_list.setObjectName("searchResultList")
        self._results_list.setVisible(False)
        self._results_list.setMaximumHeight(220)
        self._results_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self._results_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._results_list.itemClicked.connect(self._on_result_clicked)
        layout.addWidget(self._results_list)

    # ========================
    # Public API
    # ========================

    def open_for_chat(self) -> None:
        """Открывает панель и ставит фокус в поле ввода."""
        self._input.clear()
        self._clear_results()
        self.setVisible(True)
        self._input.setFocus()

    def set_results(self, query: str, messages: list[dict], total: int) -> None:
        """Показывает результаты поиска."""
        self._results = messages
        self._results_list.clear()

        if not messages:
            self._show_status(f"По «{query}» ничего не найдено")
            return

        self._show_status(f"Найдено сообщений: {total}")

        for msg in messages:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, msg)
            item.setSizeHint(QSize(0, 54))
            self._results_list.addItem(item)
            self._results_list.setItemWidget(item, self._create_result_widget(msg))

        self._results_list.setVisible(True)

    def set_error(self, error: str) -> None:
        """Показывает ошибку поиска."""
        self._clear_results()
        self._show_status(error)

    def set_theme(self, palette: Palette, accent: AccentColor) -> None:
        """Обновляет тему."""
        self._palette = palette
        self._accent = accent
        self._apply_close_icon()

    # ========================
    # Internals
    # ========================

    def _apply_close_icon(self) -> None:
        apply_icon(self._close_btn, "close", self._palette.overlay1, 12, "✕", 11)

    def _show_status(self, text: str) -> None:
        self._status_label.setText(text)
        self._status_label.setVisible(True)
        self._results_list.setVisible(False)

    def _clear_results(self) -> None:
        self._results = []
        self._results_list.clear()
        self._results_list.setVisible(False)
        self._status_label.setVisible(False)

    def _create_result_widget(self, msg: dict) -> QWidget:
        """Строка результата: автор + превью + дата."""
        widget = QWidget()
        widget.setObjectName("searchResultItem")
        row = QHBoxLayout(widget)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(8)

        author = msg.get("author", {}) or {}
        content = msg.get("content") or ""
        msg_type = msg.get("message_type", "text")

        if msg_type == "sticker":
            content = "🎨 Стикер"
        elif msg_type == "poll":
            content = "📊 Опрос"
        elif msg_type == "file":
            file_att = msg.get("file_attachment") or {}
            content = f"📎 {file_att.get('original_filename', 'Файл')}"

        info = QVBoxLayout()
        info.setSpacing(1)

        name_label = QLabel(author.get("display_name", "?"))
        name_label.setFont(QFont(get_font_family("ui"), 12, QFont.DemiBold))
        name_label.setStyleSheet(
            f"color: {author.get('nick_color', self._accent.hex)};"
            f"background: transparent;"
        )
        info.addWidget(name_label)

        preview_label = QLabel(truncate_text(content or "", self.PREVIEW_LEN))
        preview_label.setObjectName("chatItemPreview")
        info.addWidget(preview_label)

        row.addLayout(info, 1)

        time_label = QLabel(format_timestamp(msg.get("created_at"), show_date=True))
        time_label.setObjectName("chatItemTime")
        row.addWidget(time_label)

        return widget

    # ========================
    # Events
    # ========================

    def _on_submit(self) -> None:
        query = self._input.text().strip()
        if query:
            self.search_submitted.emit(query)

    def _on_text_changed(self, text: str) -> None:
        if not text.strip():
            self._clear_results()

    def _on_result_clicked(self, item: QListWidgetItem) -> None:
        msg = item.data(Qt.UserRole)
        if msg:
            self.result_selected.emit(msg)
            self._on_close()

    def _on_close(self) -> None:
        self.setVisible(False)
        self.close_requested.emit()
