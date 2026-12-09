"""
Lantern v2 — Client Entry Point
Главное окно приложения. Связывает все компоненты.
"""

import os
import sys
from pathlib import Path

# Запуск скриптом (python client/main.py): корень репозитория в sys.path,
# чтобы пакет `client` импортировался из любого рабочего каталога.
# В frozen-сборке (PyInstaller) модули и так внутри бандла — не нужно.
if __package__ in (None, "") and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Фикс для Linux: используем Qt plugins из venv/PyQt5, а не системные
# ВАЖНО: этот блок ДОЛЖЕН быть ДО импортов PyQt5.QtWidgets
# (в frozen-сборке PyInstaller сам находит свои plugins — пропускаем)
if sys.platform.startswith("linux") and not getattr(sys, "frozen", False):
    import PyQt5
    pyqt_qt_root = Path(PyQt5.__file__).resolve().parent / "Qt5"
    qt_plugins = pyqt_qt_root / "plugins"
    os.environ["QT_PLUGIN_PATH"] = str(qt_plugins)
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(qt_plugins / "platforms")
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import asyncio
import json
from typing import Optional

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout,
    QVBoxLayout, QStackedWidget, QSplitter, QFileDialog,
    QSystemTrayIcon, QMenu, QAction, QLabel, QMessageBox,
    QPushButton,
)
from PyQt5.QtGui import (
    QIcon, QFont, QPixmap, QCloseEvent, QColor, QPainter,
    QLinearGradient, QPen
)
from PyQt5.QtCore import Qt, QSize, QTimer, pyqtSignal, QSettings, QRectF

import qasync

from client.config import ClientConfig, AuthTokenStorage, CONFIG_DIR
from client.themes.fonts import get_font_family
from client.themes.catppuccin import get_palette, PALETTES
from client.themes.stylesheet import generate_stylesheet
from client.network.api_client import api_client
from client.network.ws_client import ws_client, WSCallbacks, WSState
from client.network.file_transfer import file_transfer_manager

from client.ui.login_widget import LoginWidget
from client.ui.chat_list import ChatListSidebar
from client.ui.chat_view import ChatView
from client.ui.message_input import MessageInput
from client.ui.settings_dialog import SettingsDialog
from client.ui.forward_dialog import ForwardDialog
from client.ui.poll_dialog import PollDialog
from client.ui.new_chat_dialog import NewChatDialog
from client.ui.components.emoji_picker import EmojiPicker
from client.ui.components.connection_bar import ConnectionBar
from client.ui.components.notification import ToastNotification, send_system_notification
from client.ui.components.avatar import set_avatar_theme
from client.ui.components.icons import apply_icon
from client.ui.components.search_bar import SearchBar
from client.ui.components.pinned_dialog import PinnedMessagesDialog


class MainWindow(QMainWindow):
    """Главное окно Lantern v2."""

    def __init__(self):
        super().__init__()

        self._config = ClientConfig.load()
        self._tokens = AuthTokenStorage()
        self._current_user: Optional[dict] = None
        self._current_chat_id: Optional[str] = None
        self._chats: list[dict] = []
        self._all_users: list[dict] = []
        self._emoji_picker: Optional[EmojiPicker] = None

        # Тема
        self._palette = get_palette(self._config.theme.palette)
        self._accent = self._palette.get_accent(self._config.theme.accent_color)

        self._setup_window()
        self._setup_ui()
        self._setup_tray()
        self._apply_theme()
        self._setup_ws_callbacks()

        # Автоподключение
        QTimer.singleShot(100, self._try_auto_connect)

        self._quitting = False

        self._tmp_dir = self._get_tmp_dir()
        self._cleanup_stale_temp_files()

    def _setup_window(self) -> None:
        self.setWindowTitle("🏮 Lantern v2")
        self.setMinimumSize(900, 600)

        # Восстанавливаем геометрию
        settings = QSettings("Lantern", "v2")
        geometry = settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        else:
            self.resize(1100, 700)

        state = settings.value("windowState")
        if state:
            self.restoreState(state)

    def _setup_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        self._main_layout = QVBoxLayout(central)
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setSpacing(0)

        # Stacked: login / main
        self._stack = QStackedWidget()
        self._main_layout.addWidget(self._stack, 1)

        # === Login Page ===
        self._login_widget = LoginWidget(self._palette, self._accent)
        self._login_widget.login_requested.connect(self._on_login)
        self._login_widget.register_requested.connect(self._on_register)
        self._login_widget.server_selected.connect(self._on_server_selected)
        self._login_widget.manual_connect_requested.connect(self._on_manual_connect)
        self._stack.addWidget(self._login_widget)

        # === Main Chat Page ===
        main_page = QWidget()
        main_page_layout = QVBoxLayout(main_page)
        main_page_layout.setContentsMargins(0, 0, 0, 0)
        main_page_layout.setSpacing(0)

        # Splitter: sidebar | chat
        self._splitter = QSplitter(Qt.Horizontal)

        # Sidebar
        self._sidebar = ChatListSidebar(self._palette, self._accent)
        self._sidebar.chat_selected.connect(self._on_chat_selected)
        self._sidebar.new_chat_requested.connect(self._on_new_chat)
        self._sidebar.settings_requested.connect(self._on_settings)
        self._sidebar.status_change_requested.connect(self._on_status_change)
        self._splitter.addWidget(self._sidebar)

        # Chat area
        chat_container = QWidget()
        chat_layout = QVBoxLayout(chat_container)
        chat_layout.setContentsMargins(0, 0, 0, 0)
        chat_layout.setSpacing(0)

        # Empty state
        self._empty_state = QWidget()
        empty_layout = QVBoxLayout(self._empty_state)
        empty_layout.setAlignment(Qt.AlignCenter)

        logo = QLabel("🏮")
        logo.setFont(QFont(get_font_family("emoji"), 64))
        logo.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(logo)

        title = QLabel("Lantern v2")
        title.setObjectName("appTitle")
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont(get_font_family("ui"), 28, QFont.Bold))
        empty_layout.addWidget(title)

        subtitle = QLabel("Выберите чат, чтобы начать общение")
        subtitle.setObjectName("subtitleLabel")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setFont(QFont(get_font_family("ui"), 14))
        empty_layout.addWidget(subtitle)

        credit = QLabel("Made by dimasbotyara")
        credit.setObjectName("mutedLabel")
        credit.setAlignment(Qt.AlignCenter)
        credit.setFont(QFont(get_font_family("ui"), 11))
        empty_layout.addSpacing(20)
        empty_layout.addWidget(credit)

        # Chat content (stacked: empty / chat)
        self._chat_stack = QStackedWidget()
        self._chat_stack.addWidget(self._empty_state)

        # Active chat widget
        self._active_chat = QWidget()
        active_layout = QVBoxLayout(self._active_chat)
        active_layout.setContentsMargins(0, 0, 0, 0)
        active_layout.setSpacing(0)

        # Chat header
        self._chat_header = QWidget()
        self._chat_header.setObjectName("chatHeader")
        header_layout = QHBoxLayout(self._chat_header)
        header_layout.setContentsMargins(16, 0, 16, 0)

        self._chat_header_name = QLabel("")
        self._chat_header_name.setObjectName("chatHeaderName")
        header_layout.addWidget(self._chat_header_name)

        self._chat_header_status = QLabel("")
        self._chat_header_status.setObjectName("chatHeaderStatus")
        header_layout.addWidget(self._chat_header_status)
        header_layout.addStretch()

        # Header buttons (SVG-иконки, эмодзи — fallback если QtSvg недоступен)
        self._search_btn = self._header_button("search", "🔍", "Поиск по сообщениям")
        self._search_btn.clicked.connect(self._on_toggle_search)
        self._pin_btn = self._header_button("pin", "📌", "Закреплённые сообщения")
        self._pin_btn.clicked.connect(self._on_show_pinned)
        self._poll_btn = self._header_button("poll", "📊", "Создать опрос")
        self._poll_btn.clicked.connect(self._on_create_poll)

        header_layout.addWidget(self._search_btn)
        header_layout.addWidget(self._pin_btn)
        header_layout.addWidget(self._poll_btn)

        active_layout.addWidget(self._chat_header)

        # Панель поиска по сообщениям (скрыта, открывается кнопкой 🔍)
        self._search_bar = SearchBar(self._palette, self._accent)
        self._search_bar.search_submitted.connect(self._on_search_submitted)
        self._search_bar.result_selected.connect(self._on_search_result_selected)
        active_layout.addWidget(self._search_bar)

        # Chat view
        self._chat_view = ChatView(self._palette, self._accent)
        self._chat_view.load_more_requested.connect(self._on_load_more)
        self._chat_view.reply_requested.connect(self._on_reply)
        self._chat_view.edit_requested.connect(self._on_edit)
        self._chat_view.delete_requested.connect(self._on_delete_message)
        self._chat_view.reaction_requested.connect(self._on_reaction)
        self._chat_view.pin_requested.connect(self._on_pin)
        self._chat_view.forward_requested.connect(self._on_forward)
        self._chat_view.save_file_requested.connect(self._on_save_file)
        self._chat_view.message_visible.connect(self._on_message_visible)
        active_layout.addWidget(self._chat_view, 1)

        # Typing indicator
        self._typing_label = QLabel("")
        self._typing_label.setObjectName("typingIndicator")
        self._typing_label.setVisible(False)
        active_layout.addWidget(self._typing_label)

        # Message input
        self._message_input = MessageInput(self._palette, self._accent)
        self._message_input.message_submitted.connect(self._on_send_message)
        self._message_input.file_attach_requested.connect(self._on_attach_file)
        self._message_input.file_upload_requested.connect(self._on_file_upload_requested)
        self._message_input.typing_started.connect(self._on_typing)
        self._message_input.emoji_picker_requested.connect(self._on_show_emoji_picker)
        self._message_input.edit_submitted.connect(self._on_edit_submit)
        active_layout.addWidget(self._message_input)

        self._chat_stack.addWidget(self._active_chat)
        chat_layout.addWidget(self._chat_stack, 1)

        # Connection bar
        self._connection_bar = ConnectionBar()
        chat_layout.addWidget(self._connection_bar)

        self._splitter.addWidget(chat_container)
        self._splitter.setSizes([300, 700])

        main_page_layout.addWidget(self._splitter)
        self._stack.addWidget(main_page)

    def _header_button(self, icon_name: str, fallback_emoji: str, tooltip: str) -> QPushButton:
        from PyQt5.QtWidgets import QPushButton
        btn = QPushButton()
        btn.setObjectName("iconButton")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip(tooltip)
        btn.setFixedSize(36, 36)
        self._apply_header_icon(btn, icon_name, fallback_emoji)
        return btn

    def _apply_header_icon(self, btn: QPushButton, icon_name: str, fallback_emoji: str) -> None:
        """Перекрашивает иконку кнопки шапки под текущую тему."""
        apply_icon(btn, icon_name, self._palette.subtext0, 18, fallback_emoji, 14)

    # ========================
    # System Tray
    # ========================

    def _setup_tray(self) -> None:
        self._tray = QSystemTrayIcon(self)
        self._tray.setToolTip("Lantern v2 Chat")

        # Создаём красивую иконку фонарика 🏮
        icon = self._create_tray_icon()
        self._tray.setIcon(icon)

        tray_menu = QMenu()
        show_action = QAction("Показать", self)
        show_action.triggered.connect(self.show)
        tray_menu.addAction(show_action)

        quit_action = QAction("Выход", self)
        quit_action.triggered.connect(self._on_quit)
        tray_menu.addAction(quit_action)

        self._tray.setContextMenu(tray_menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

    def _create_tray_icon(self) -> QIcon:
        """Создаёт красивую иконку фонарика для трея."""
        sizes = [16, 22, 24, 32]
        icon = QIcon()
        
        for size in sizes:
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.transparent)
            
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            
            # Вычисляем масштаб
            s = size
            margin = max(1, s // 16)
            
            # === Корпус фонарика (внешний прямоугольник) ===
            body_rect = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)
            
            # Основной цвет из темы
            main_color = QColor(self._accent.hex)
            light_color = main_color.lighter(120)
            dark_color = main_color.darker(120)
            
            # Граница корпуса
            painter.setPen(QPen(dark_color, max(1, s // 20)))
            painter.setBrush(main_color)
            painter.drawRoundedRect(body_rect, s // 8, s // 8)
            
            # === Стекло (верхняя половина светлее) ===
            glass_rect = QRectF(
                body_rect.left() + margin // 2,
                body_rect.top() + margin // 2,
                body_rect.width() - margin,
                body_rect.height() * 0.6
            )
            glass_gradient = QLinearGradient(
                glass_rect.topLeft(),
                glass_rect.bottomLeft()
            )
            glass_gradient.setColorAt(0, light_color)
            glass_gradient.setColorAt(1, main_color)
            
            painter.setPen(Qt.NoPen)
            painter.setBrush(glass_gradient)
            painter.drawRoundedRect(glass_rect, s // 12, s // 12)
            
            # === Огонь внутри (жёлтый/оранжевый) ===
            flame_rect = QRectF(
                body_rect.left() + body_rect.width() * 0.25,
                body_rect.top() + body_rect.height() * 0.15,
                body_rect.width() * 0.5,
                body_rect.height() * 0.4
            )
            
            flame_gradient = QLinearGradient(
                flame_rect.center(),
                flame_rect.bottomLeft()
            )
            flame_gradient.setColorAt(0, QColor(255, 220, 100))
            flame_gradient.setColorAt(0.7, QColor(255, 160, 60))
            flame_gradient.setColorAt(1, main_color)
            
            painter.setBrush(flame_gradient)
            painter.drawEllipse(flame_rect)
            
            # === Блик света ===
            shine = QRectF(
                glass_rect.left() + glass_rect.width() * 0.2,
                glass_rect.top() + glass_rect.height() * 0.15,
                glass_rect.width() * 0.3,
                glass_rect.height() * 0.25
            )
            shine_color = QColor(255, 255, 255, 100)
            painter.setPen(Qt.NoPen)
            painter.setBrush(shine_color)
            painter.drawEllipse(shine)
            
            painter.end()
            
            icon.addPixmap(pixmap)
        
        return icon

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.DoubleClick:
            self.show()
            self.activateWindow()

    # ========================
    # Theme
    # ========================

    def _apply_theme(self) -> None:
        set_avatar_theme(self._palette.crust)
        qss = generate_stylesheet(
            self._palette.name,
            self._accent.name,
            ui_font=self._config.theme.ui_font,
            ui_font_size=self._config.theme.ui_font_size,
            code_font=self._config.theme.code_font,
            code_font_size=self._config.theme.code_font_size,
        )
        QApplication.instance().setStyleSheet(qss)

    # ========================
    # WebSocket Callbacks
    # ========================

    def _setup_ws_callbacks(self) -> None:
        ws_client.set_callbacks(WSCallbacks(
            on_connected=self._ws_on_connected,
            on_disconnected=self._ws_on_disconnected,
            on_reconnecting=self._ws_on_reconnecting,
            on_reconnected=self._ws_on_reconnected,
            on_connection_failed=self._ws_on_connection_failed,
            on_kicked=self._ws_on_kicked,
            on_new_message=self._ws_on_new_message,
            on_message_edited=self._ws_on_message_edited,
            on_message_deleted=self._ws_on_message_deleted,
            on_reaction_update=self._ws_on_reaction_update,
            on_typing=self._ws_on_typing,
            on_status_change=self._ws_on_status_change,
            on_poll_update=self._ws_on_poll_update,
            on_pin_update=self._ws_on_pin_update,
            on_user_update=self._ws_on_user_update,
            on_error=self._ws_on_error,
        ))

        # Прогресс передач файлов → toast-уведомления
        file_transfer_manager.set_callbacks(
            on_complete=self._transfer_on_complete,
            on_error=self._transfer_on_error,
        )

    def _ws_on_connected(self): self._connection_bar.hide_bar()
    def _ws_on_disconnected(self): pass
    def _ws_on_reconnecting(self, attempt): self._connection_bar.show_reconnecting(attempt)
    def _ws_on_reconnected(self): self._connection_bar.hide_bar()
    def _ws_on_connection_failed(self, msg): self._connection_bar.show_error(msg)

    def _ws_on_kicked(self, reason: str) -> None:  # ← НОВЫЙ МЕТОД
        """
        Обработка кика: пользователь вошёл с другого клиента.
        Показываем диалог и корректно закрываем приложение.
        """
        self._connection_bar.hide_bar()

        # Показываем немодальный диалог, чтобы не блокировать event loop
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("Сеанс завершён")
        msg.setText("Вы вошли с другого устройства")
        msg.setInformativeText(
            f"{reason}\n\n"
            "Это окно будет закрыто. Если это были не вы — "
            "смените пароль."
        )
        msg.setStandardButtons(QMessageBox.Ok)

        def on_closed(result):
            # Корректно выходим
            self._on_quit()

        msg.finished.connect(on_closed)
        msg.open()  # неблокирующий показ

    def _ws_on_new_message(self, data: dict):
        chat_id = data.get("chat_id")
        if chat_id == self._current_chat_id:
            self._chat_view.append_message(data)
        # Обновляем sidebar
        self._update_chat_in_sidebar(chat_id, data)
        # Уведомление (если включены в настройках)
        author = data.get("author", {})
        if not self._config.notifications.enabled:
            return
        if author.get("id") != (self._current_user or {}).get("id"):
            if chat_id != self._current_chat_id or not self.isActiveWindow():
                name = author.get("display_name", "")
                preview = self._message_preview_for_notification(data)
                if not self._config.notifications.show_preview:
                    preview = "Новое сообщение"
                send_system_notification(f"💬 {name}", preview[:100])

    @staticmethod
    def _message_preview_for_notification(data: dict) -> str:
        """Человекочитаемое превью сообщения для уведомления."""
        msg_type = data.get("message_type", "text")
        content = data.get("content") or ""
        if msg_type == "sticker":
            return "🎨 Стикер"
        if msg_type == "poll":
            return "📊 Опрос"
        if msg_type == "file":
            file_att = data.get("file_attachment") or {}
            return f"📎 {file_att.get('original_filename', 'Файл')}"
        return content or "Новое сообщение"

    def _ws_on_message_edited(self, data: dict):
        if data.get("chat_id") == self._current_chat_id:
            self._chat_view.mark_edited(data["message_id"], data.get("new_content", ""))

    def _ws_on_message_deleted(self, data: dict):
        if data.get("chat_id") == self._current_chat_id:
            self._chat_view.delete_message(data["message_id"], data.get("for_everyone", False))

    def _ws_on_reaction_update(self, data: dict):
        if data.get("chat_id") == self._current_chat_id:
            self._chat_view.update_reactions(data["message_id"], data.get("reactions", []))

    def _ws_on_typing(self, data: dict):
        if data.get("chat_id") != self._current_chat_id:
            return
        if not self._config.chat.show_typing_indicator:
            return

        name = data.get("display_name", "")
        if data.get("is_typing"):
            self._typing_label.setText(f"  ✏️ {name} печатает...")
            self._typing_label.setVisible(True)
        else:
            self._typing_label.setVisible(False)

    def _ws_on_status_change(self, data: dict):
        user_id = data.get("user_id")
        status = data.get("status")
        if user_id and status:
            self._sidebar.update_user_status(user_id, status)
            # Обновляем кэш пользователей (для NewChatDialog и т.п.)
            for user in self._all_users:
                if user.get("id") == user_id:
                    user["status"] = status
                    break

    def _ws_on_user_update(self, data: dict):
        """Обновление профиля пользователя (ник, аватар, статус-текст)."""
        user_id = data.get("id")
        if not user_id:
            return

        # Свой профиль
        if (self._current_user or {}).get("id") == user_id:
            self._current_user.update(data)
            self._sidebar.set_current_user(self._current_user)
            return

        # Кэш всех пользователей
        for i, user in enumerate(self._all_users):
            if user.get("id") == user_id:
                self._all_users[i].update(data)
                break

        # Чаты в сайдбаре (имя direct-чата и аватар собеседника)
        for chat in self._chats:
            for member in chat.get("members", []):
                if member.get("id") == user_id:
                    member.update(data)
        self._sidebar.set_chats(self._chats)

    def _ws_on_poll_update(self, data: dict):
        if data.get("chat_id") == self._current_chat_id:
            self._chat_view.update_poll(data.get("message_id", ""), data.get("poll", {}))

    def _ws_on_pin_update(self, data: dict):
        if data.get("chat_id") == self._current_chat_id:
            action = data.get("action")
            if action == "pin":
                msg = data.get("message", {})
                self._chat_view.mark_pinned(msg.get("id", ""), True)
            elif action == "unpin":
                self._chat_view.mark_pinned(data.get("message_id", ""), False)

    def _ws_on_error(self, data: dict):
        print(f"[WS Error] {data.get('message', '')}")

    # ========================
    # File Transfer Callbacks
    # ========================

    def _transfer_on_complete(self, transfer) -> None:
        """Завершена передача файла — показываем toast."""
        ToastNotification(
            "📤 Отправка" if transfer.is_upload else "📥 Загрузка",
            transfer.file_name,
            emoji="✅",
        ).show_animated()

    def _transfer_on_error(self, transfer) -> None:
        """Ошибка передачи файла — показываем toast."""
        ToastNotification(
            "Ошибка передачи",
            f"{transfer.file_name}: {transfer.error or 'неизвестная ошибка'}",
            emoji="❌",
        ).show_animated()

    # ========================
    # Auto Connect
    # ========================

    def _try_auto_connect(self) -> None:
        if self._config.server_host and self._config.auto_connect:
            host = self._config.server_host
            port = self._config.server_port
            self._login_widget.set_server_address(host, port)

            token = self._tokens.get_token(f"{host}:{port}")
            if token:
                asyncio.ensure_future(self._auto_login(host, port, token))

    async def _auto_login(self, host: str, port: int, token: str) -> None:
        await api_client.connect(host, port)
        api_client.set_token(token)
        result = await api_client.verify_token()
        if result.success:
            self._current_user = result.data
            await self._enter_main(host, port)
        else:
            self._tokens.remove_token(f"{host}:{port}")
            self._stack.setCurrentIndex(0)

    # ========================
    # Auth Handlers
    # ========================

    def _on_server_selected(self, host: str, port: int) -> None:
        asyncio.ensure_future(self._connect_server(host, port))

    def _on_manual_connect(self, host: str, port: int) -> None:
        asyncio.ensure_future(self._ping_server(host, port))

    async def _connect_server(self, host: str, port: int) -> None:
        await api_client.connect(host, port)

    async def _ping_server(self, host: str, port: int) -> None:
        await api_client.connect(host, port)
        result = await api_client.ping()
        self._login_widget.on_ping_result(result.success, result.error or "")

    def _on_login(self, username: str, password: str) -> None:
        asyncio.ensure_future(self._do_login(username, password))

    async def _do_login(self, username: str, password: str) -> None:
        host, port = self._login_widget.get_server_address()
        await api_client.connect(host, port)
        result = await api_client.login(username, password)
        if result.success:
            self._current_user = result.data.get("user")
            self._tokens.set_token(f"{host}:{port}", result.data.get("token", ""))
            await self._enter_main(host, port)
        else:
            self._login_widget.show_error(result.error or "Ошибка входа")

    def _on_register(self, username: str, password: str, display_name: str, nick_color: str) -> None:
        asyncio.ensure_future(self._do_register(username, password, display_name, nick_color))

    async def _do_register(self, username, password, display_name, nick_color) -> None:
        host, port = self._login_widget.get_server_address()
        await api_client.connect(host, port)
        result = await api_client.register(username, password, display_name, nick_color)
        if result.success:
            self._current_user = result.data.get("user")
            self._tokens.set_token(f"{host}:{port}", result.data.get("token", ""))
            await self._enter_main(host, port)
        else:
            self._login_widget.show_error(result.error or "Ошибка регистрации")

    async def _enter_main(self, host: str, port: int) -> None:
        self._config.server_host = host
        self._config.server_port = port
        self._config.last_username = self._current_user.get("username")
        self._config.save()

        self._login_widget.stop_discovery()

        # Устанавливаем пользователя
        user_id = self._current_user.get("id", "")
        self._chat_view.set_current_user(user_id)
        self._sidebar.set_current_user(self._current_user)

        # Загружаем данные
        chats_result = await api_client.get_chats()
        if chats_result.success:
            self._chats = chats_result.data
            self._sidebar.set_chats(self._chats)

        users_result = await api_client.get_all_users()
        if users_result.success:
            self._all_users = users_result.data

        # Подключаем WebSocket
        token = self._tokens.get_token(f"{host}:{port}")
        if token:
            await ws_client.connect(host, port, token)

        # Применяем сохранённые настройки чата
        self._message_input.set_enter_sends(self._config.chat.enter_sends_message)

        self._stack.setCurrentIndex(1)
        self._chat_stack.setCurrentIndex(0)  # Empty state

    # ========================
    # Search & Pinned
    # ========================

    def _on_toggle_search(self) -> None:
        """Кнопка 🔍 — показать/скрыть панель поиска по текущему чату."""
        if not self._current_chat_id:
            return
        if self._search_bar.isVisible():
            self._search_bar.setVisible(False)
            self._message_input.set_focus()
        else:
            self._search_bar.open_for_chat()

    def _on_search_submitted(self, query: str) -> None:
        asyncio.ensure_future(self._do_search(query))

    async def _do_search(self, query: str) -> None:
        if not self._current_chat_id:
            return
        result = await api_client.search_messages(self._current_chat_id, query)
        if result.success and isinstance(result.data, dict):
            self._search_bar.set_results(
                query,
                result.data.get("messages", []),
                result.data.get("total", 0),
            )
        else:
            self._search_bar.set_error(result.error or "Ошибка поиска")

    def _on_search_result_selected(self, msg: dict) -> None:
        """Клик по результату — скролл к сообщению в чате."""
        message_id = msg.get("id", "")
        if message_id:
            self._chat_view.scroll_to_message(message_id)
            self._message_input.set_focus()

    def _on_show_pinned(self) -> None:
        """Кнопка 📌 — список закреплённых сообщений текущего чата."""
        if self._current_chat_id:
            asyncio.ensure_future(self._show_pinned_dialog())

    async def _show_pinned_dialog(self) -> None:
        result = await api_client.get_pinned_messages(self._current_chat_id)
        if not result.success:
            ToastNotification(
                "Закреплённые",
                result.error or "Не удалось загрузить закреплённые сообщения",
                emoji="❌",
            ).show_animated()
            return

        pinned = result.data or []
        if not pinned:
            ToastNotification(
                "Закреплённые",
                "В этом чате нет закреплённых сообщений",
                emoji="📌",
            ).show_animated()
            return

        dialog = PinnedMessagesDialog(pinned, self._palette, self._accent, self)
        dialog.message_selected.connect(self._chat_view.scroll_to_message)
        dialog.exec_()

    # ========================
    # Chat Handlers
    # ========================

    def _on_chat_selected(self, chat_id: str) -> None:
        asyncio.ensure_future(self._load_chat(chat_id))

    async def _load_chat(self, chat_id: str) -> None:
        self._current_chat_id = chat_id
        self._chat_stack.setCurrentIndex(1)
        # Панель поиска от прошлого чата не нужна
        self._search_bar.setVisible(False)

        # Загружаем историю
        result = await api_client.get_messages(chat_id, limit=50)
        messages = result.data if result.success else []

        # Находим чат для заголовка
        chat_data = next((c for c in self._chats if c.get("id") == chat_id), {})
        self._chat_header_name.setText(chat_data.get("name", "Chat"))

        # Загружаем
        unread_count = chat_data.get("unread_count", 0)
        self._chat_view.load_chat(chat_id, messages, unread_count=unread_count)
        self._sidebar.set_selected_chat(chat_id)
        self._message_input.clear_input()
        self._message_input.set_focus()

        # Сбрасываем бейдж непрочитанных в сайдбаре
        if unread_count > 0:
            chat_data["unread_count"] = 0
            for chat in self._chats:
                if chat.get("id") == chat_id:
                    chat["unread_count"] = 0
                    break
            self._sidebar.update_chat(chat_data)

        # Отмечаем прочитанным (после отрисовки разделителя непрочитанных)
        await api_client.mark_chat_read(chat_id)

    def _on_load_more(self) -> None:
        asyncio.ensure_future(self._do_load_more())

    async def _do_load_more(self) -> None:
        if not self._current_chat_id:
            return
        first_id = self._chat_view.get_first_message_id()
        result = await api_client.get_messages(self._current_chat_id, before=first_id, limit=50)
        if result.success:
            self._chat_view.prepend_messages(result.data)

    # ========================
    # Message Handlers
    # ========================

    def _on_send_message(self, content: str, reply_to_id: str) -> None:
        asyncio.ensure_future(self._do_send(content, reply_to_id))

    async def _do_send(self, content: str, reply_to_id: str) -> None:
        if not self._current_chat_id:
            return
        sent = await ws_client.send_message(
            self._current_chat_id, content,
            reply_to_id if reply_to_id else None,
        )
        if not sent:
            # Сообщение не ушло — не теряем его молча:
            # возвращаем текст в поле ввода и показываем ошибку
            self._message_input.restore_text(content, reply_to_id)
            send_system_notification(
                "⚠️ Lantern",
                "Сообщение не отправлено — нет соединения с сервером",
            )

    def _on_edit_submit(self, message_id: str, new_content: str) -> None:
        asyncio.ensure_future(ws_client.edit_message(message_id, new_content))

    def _on_reply(self, msg_data: dict) -> None:
        author = msg_data.get("author", {})
        self._message_input.set_reply(
            msg_data.get("id", ""),
            author.get("display_name", ""),
            author.get("nick_color", self._accent.hex),
            msg_data.get("content", ""),
            msg_data.get("message_type", "text"),
        )

    def _on_edit(self, msg_data: dict) -> None:
        self._message_input.set_edit(msg_data.get("id", ""), msg_data.get("content", ""))

    def _on_delete_message(self, message_id: str, for_everyone: bool) -> None:
        asyncio.ensure_future(ws_client.delete_message(message_id, for_everyone))

    def _on_reaction(self, message_id: str, emoji: str) -> None:
        asyncio.ensure_future(ws_client.toggle_reaction(message_id, emoji))

    def _on_pin(self, message_id: str, pin: bool) -> None:
        if pin:
            asyncio.ensure_future(ws_client.pin_message(message_id, self._current_chat_id))
        else:
            asyncio.ensure_future(ws_client.unpin_message(message_id, self._current_chat_id))

    def _on_forward(self, messages: list[dict]) -> None:
        dialog = ForwardDialog(
            self._chats, self._palette, self._accent,
            len(messages),
            self._current_user.get("id", "") if self._current_user else "",
            self,
        )
        dialog.chat_selected.connect(
            lambda cid: asyncio.ensure_future(
                ws_client.forward_messages([m.get("id", "") for m in messages], cid)
            )
        )
        dialog.exec_()

    def _on_typing(self) -> None:
        if self._current_chat_id and self._config.chat.show_typing_indicator:
            asyncio.ensure_future(ws_client.send_typing(self._current_chat_id))

    def _on_message_visible(self, message_id: str) -> None:
        if self._current_chat_id:
            asyncio.ensure_future(ws_client.mark_read(self._current_chat_id, message_id))

    # ========================
    # File Handlers
    # ========================

    def _on_attach_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Выберите файл")
        if path:
            asyncio.ensure_future(self._upload_file(path))

    def _on_file_upload_requested(self, file_path: str, reply_to_id: str) -> None:
        """
        Обрабатывает запрос на отправку конкретного файла.
        Используется для отправки длинных сообщений как .txt.
        """
        asyncio.ensure_future(
            self._upload_file(file_path, reply_to_id or None)
        )

    async def _upload_file(self, path: str, reply_to_id: Optional[str] = None) -> None:
        """
        Загружает файл в текущий чат.

        Args:
            path: Путь к файлу.
            reply_to_id: ID сообщения для ответа (или None).
                         Если не передан — берётся из MessageInput.
        """
        if not self._current_chat_id:
            return

        # Если reply_to_id не передан явно — берём из текущего состояния
        if reply_to_id is None:
            reply_to_id = self._message_input.reply_message_id or None

        transfer = await file_transfer_manager.upload_file(
            self._current_chat_id, path, reply_to_id,
        )

        if transfer.state.value == "completed":
            self._message_input.cancel_reply()
            self._cleanup_sent_temp_file(path)

    def _on_save_file(self, file_att: dict) -> None:
        save_dir = self._config.download_path
        asyncio.ensure_future(
            file_transfer_manager.download_file(
                file_att.get("id", ""),
                file_att.get("original_filename", "file"),
                file_att.get("file_size", 0),
                save_dir,
            )
        )

    # ========================
    # Other Handlers
    # ========================

    def _on_new_chat(self) -> None:
        dialog = NewChatDialog(
            self._all_users,
            self._current_user.get("id", "") if self._current_user else "",
            self._palette, self._accent, self,
        )
        dialog.user_selected.connect(self._on_create_direct_chat)
        dialog.exec_()

    def _on_create_direct_chat(self, user_id: str) -> None:
        asyncio.ensure_future(self._do_create_direct(user_id))

    async def _do_create_direct(self, user_id: str) -> None:
        result = await api_client.create_direct_chat(user_id)
        if result.success:
            chat_data = result.data
            self._sidebar.add_chat(chat_data)
            self._chats.append(chat_data)
            await self._load_chat(chat_data.get("id", ""))

    def _on_create_poll(self) -> None:
        dialog = PollDialog(self)
        dialog.poll_created.connect(self._on_poll_created)
        dialog.exec_()

    def _on_poll_created(self, question, options, anon, multi) -> None:
        if self._current_chat_id:
            asyncio.ensure_future(
                ws_client.create_poll(self._current_chat_id, question, options, anon, multi)
            )

    def _on_settings(self) -> None:
        dialog = SettingsDialog(
            self._palette, self._accent, self._current_user, self._config, self,
        )
        dialog.theme_changed.connect(self._on_theme_changed)
        dialog.fonts_changed.connect(self._on_fonts_changed)
        dialog.profile_updated.connect(self._on_profile_updated)
        dialog.avatar_changed.connect(self._on_avatar_changed)
        dialog.download_path_changed.connect(self._on_download_path_changed)
        dialog.chat_settings_changed.connect(self._on_chat_settings_changed)
        dialog.notification_settings_changed.connect(self._on_notification_settings_changed)
        dialog.exec_()

    def _on_theme_changed(self, palette_name: str, accent_name: str) -> None:
        self._palette = get_palette(palette_name)
        self._accent = self._palette.get_accent(accent_name)
        self._config.theme.palette = palette_name
        self._config.theme.accent_color = accent_name
        self._config.save()
        self._apply_theme()
        self._chat_view.set_theme(self._palette, self._accent)
        self._sidebar.set_theme(self._palette, self._accent)
        self._message_input.set_theme(self._palette, self._accent)
        self._search_bar.set_theme(self._palette, self._accent)
        # Перекрашиваем SVG-иконки шапки
        self._apply_header_icon(self._search_btn, "search", "🔍")
        self._apply_header_icon(self._pin_btn, "pin", "📌")
        self._apply_header_icon(self._poll_btn, "poll", "📊")

    def _on_fonts_changed(self, fonts: dict) -> None:
        """Применяет настройки шрифтов и сохраняет их в конфиг."""
        ui_font = fonts.get("ui_font")
        ui_font_size = fonts.get("ui_font_size")
        code_font = fonts.get("code_font")
        code_font_size = fonts.get("code_font_size")

        if ui_font:
            self._config.theme.ui_font = ui_font
        if ui_font_size:
            self._config.theme.ui_font_size = ui_font_size
        if code_font:
            self._config.theme.code_font = code_font
        if code_font_size:
            self._config.theme.code_font_size = code_font_size

        self._config.save()
        self._apply_theme()  # Перегенерирует QSS с новыми шрифтами

    def _on_chat_settings_changed(self, settings: dict) -> None:
        """Применяет настройки чата (Enter, таймстемпы, typing)."""
        chat = self._config.chat
        chat.enter_sends_message = settings.get("enter_sends", True)
        chat.show_timestamps = settings.get("show_timestamps", True)
        chat.show_typing_indicator = settings.get("show_typing", True)
        self._config.save()

        # Enter → отправка
        self._message_input.set_enter_sends(chat.enter_sends_message)

        # Индикатор «печатает...»
        self._typing_label.setVisible(False if not chat.show_typing_indicator else self._typing_label.isVisible())

    def _on_notification_settings_changed(self, settings: dict) -> None:
        """Сохраняет настройки уведомлений (учитываются при показе)."""
        notifications = self._config.notifications
        notifications.enabled = settings.get("enabled", True)
        notifications.sound_enabled = settings.get("sound", True)
        notifications.show_preview = settings.get("preview", True)
        self._config.save()

    def _on_profile_updated(self, data: dict) -> None:
        asyncio.ensure_future(api_client.update_profile(**data))

    def _on_avatar_changed(self, path: str) -> None:
        asyncio.ensure_future(api_client.upload_avatar(path))

    def _on_download_path_changed(self, path: str) -> None:
        self._config.download_path = path
        self._config.save()

    def _on_status_change(self, status: str) -> None:
        asyncio.ensure_future(ws_client.set_status(status))

    def _on_show_emoji_picker(self, pos) -> None:
        if self._emoji_picker is None:
            self._emoji_picker = EmojiPicker()
            self._emoji_picker.emoji_selected.connect(self._message_input.insert_emoji)
        self._emoji_picker.show_at(pos)

    def _update_chat_in_sidebar(self, chat_id: str, new_message: dict) -> None:
        for chat in self._chats:
            if chat.get("id") == chat_id:
                chat["last_message"] = new_message
                if chat_id != self._current_chat_id:
                    chat["unread_count"] = chat.get("unread_count", 0) + 1
                self._sidebar.update_chat(chat)
                return
        # Новый чат — перезагружаем список
        asyncio.ensure_future(self._reload_chats())

    async def _reload_chats(self) -> None:
        result = await api_client.get_chats()
        if result.success:
            self._chats = result.data
            self._sidebar.set_chats(self._chats)

    @staticmethod
    def _get_tmp_dir() -> Path:
        """
        Возвращает путь к папке временных файлов Lantern.
        Кроссплатформенно: на Linux/macOS — системный tmp,
        на Windows — %TEMP%, на флешке — там же где система решит.
        """
        import tempfile
        tmp_dir = Path(tempfile.gettempdir()) / "lantern_v2"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        return tmp_dir

    def _cleanup_stale_temp_files(self) -> None:
        """
        Чистит папку временных файлов при старте приложения.
        Удаляет ВСЮ папку tmp/lantern_v2 — там только наши файлы,
        потому что создаём её только мы.
        """
        import shutil
        if self._tmp_dir.exists():
            try:
                shutil.rmtree(self._tmp_dir)
            except OSError as e:
                print(f"[Tmp] Не удалось очистить {self._tmp_dir}: {e}")
                return

        # Пересоздаём папку (её могут использовать)
        try:
            self._tmp_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            print(f"[Tmp] Не удалось создать {self._tmp_dir}: {e}")

    def _cleanup_sent_temp_file(self, path: str) -> None:
        """
        Удаляет временный файл, если он был создан нами
        (то есть лежит внутри tmp/lantern_v2/).

        Пользовательские файлы, прикреплённые через диалог,
        НЕ трогаем.
        """
        try:
            file_path = Path(path).resolve()

            # is_relative_to — Python 3.9+. У тебя 3.10+, значит ок.
            if file_path.is_relative_to(self._tmp_dir):
                file_path.unlink(missing_ok=True)
        except (OSError, ValueError) as e:
            # Не критично — файл останется в tmp, почистится при следующем старте
            print(f"[Tmp] Не удалось удалить {path}: {e}")

    # ========================
    # Window Events
    # ========================

    def closeEvent(self, event: QCloseEvent) -> None:
        # Сохраняем геометрию
        settings = QSettings("Lantern", "v2")
        settings.setValue("geometry", self.saveGeometry())
        settings.setValue("windowState", self.saveState())

        # Сворачиваем в трей
        if self._tray.isVisible():
            self.hide()
            event.ignore()
        else:
            self._on_quit()

    def _on_quit(self) -> None:
        """Корректный выход из приложения."""
        # Защита от повторного вызова (например, через трей + Alt+F4)
        if getattr(self, "_quitting", False):
            return
        self._quitting = True

        async def _quit_after_cleanup():
            try:
                await self._cleanup()
            except Exception as e:
                print(f"[Quit] Ошибка очистки: {e}")
            finally:
                # Останавливаем loop — qasync корректно завершит
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.stop()

        asyncio.ensure_future(_quit_after_cleanup())

    async def _cleanup(self) -> None:
        await ws_client.disconnect()
        await api_client.close()


def run_client():
    """Запуск клиента."""
    app = QApplication(sys.argv)
    app.setApplicationName("Lantern v2")
    app.setOrganizationName("Lantern")

    # Загружаем шрифты ПОСЛЕ QApplication, ДО MainWindow
    from client.themes.fonts import load_all_fonts
    load_all_fonts()

    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)

    window = MainWindow()
    window.show()

    with loop:
        loop.run_forever()


if __name__ == "__main__":
    run_client()
