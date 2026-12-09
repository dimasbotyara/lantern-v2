"""
Lantern v2 — Client Configuration
Настройки клиента, сохраняемые между сессиями.
"""

import json
import os
import shutil
import sys
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional


def get_os_config_dir(app_name: str = "lantern-v2") -> Path:
    """Возвращает папку конфигов ОС для Lantern (не корень проекта).

    - Windows:  %APPDATA%\\LanternV2
    - macOS:    ~/Library/Application Support/LanternV2
    - Linux:    $XDG_CONFIG_HOME/lantern-v2 (обычно ~/.config/lantern-v2)
    """
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "LanternV2"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "LanternV2"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / app_name


CONFIG_DIR = get_os_config_dir()
CONFIG_FILE = CONFIG_DIR / "client_config.json"
TOKENS_FILE = CONFIG_DIR / "auth_tokens.json"
EMOJI_CACHE_DIR = CONFIG_DIR / "emoji_cache"
# Папка для пользовательских шрифтов (в сборке ресурсы приложения
# недоступны для записи, поэтому кастомные шрифты живут в конфигах ОС)
CUSTOM_FONTS_DIR = CONFIG_DIR / "fonts"

# Старое расположение (до переезда в папку конфигов ОС) — переносим файлы
_LEGACY_CONFIG_DIR = Path.home() / ".lantern_v2"


def _migrate_legacy_config() -> None:
    """Переносит конфиги из старой папки ~/.lantern_v2 в папку конфигов ОС."""
    try:
        if not _LEGACY_CONFIG_DIR.is_dir():
            return
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        for name in ("client_config.json", "auth_tokens.json"):
            src, dst = _LEGACY_CONFIG_DIR / name, CONFIG_DIR / name
            if src.exists() and not dst.exists():
                shutil.move(str(src), str(dst))
                print(f"[Config] 📦 Перенесено: {src} → {dst}")
        legacy_cache = _LEGACY_CONFIG_DIR / "emoji_cache"
        if legacy_cache.is_dir() and not EMOJI_CACHE_DIR.exists():
            shutil.move(str(legacy_cache), str(EMOJI_CACHE_DIR))
            print(f"[Config] 📦 Перенесено: {legacy_cache} → {EMOJI_CACHE_DIR}")
    except OSError as e:
        print(f"[Config] ⚠️  Не удалось перенести старые конфиги: {e}")


_migrate_legacy_config()


def _write_private(path: Path, data: str) -> None:
    """Пишет файл с правами 0600 — JWT-токены не должны читаться другими
    пользователями системы."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(data)


@dataclass
class ThemeConfig:
    """Настройки темы."""
    palette: str = "mocha"
    accent_color: str = "mauve"
    animations_enabled: bool = True
    animation_speed: float = 1.0

    # Шрифты
    ui_font: str = "Inter"          # Семейство шрифта для интерфейса
    ui_font_size: int = 14          # Размер UI-шрифта
    code_font: str = "FiraCode"     # Семейство для блоков кода
    code_font_size: int = 13        # Размер code-шрифта


@dataclass
class NotificationConfig:
    """Настройки уведомлений."""
    enabled: bool = True
    sound_enabled: bool = True
    show_preview: bool = True  # Показывать текст в уведомлении
    do_not_disturb: bool = False


@dataclass
class ChatConfig:
    """Настройки чата."""
    font_size: int = 14
    message_grouping_seconds: int = 300  # Группировка сообщений от одного автора
    show_timestamps: bool = True
    enter_sends_message: bool = True  # Enter = отправить, Shift+Enter = новая строка
    show_typing_indicator: bool = True


@dataclass
class ClientConfig:
    """Полная конфигурация клиента Lantern v2."""

    # --- Подключение ---
    server_host: Optional[str] = None
    server_port: int = 8190
    auto_connect: bool = True
    use_zeroconf: bool = True

    # --- Профиль (кэш, основные данные на сервере) ---
    last_username: Optional[str] = None
    display_name: Optional[str] = None

    # --- Файлы ---
    download_path: str = str(Path.home() / "Downloads" / "Lantern")

    # --- Темы ---
    theme: ThemeConfig = field(default_factory=ThemeConfig)

    # --- Уведомления ---
    notifications: NotificationConfig = field(default_factory=NotificationConfig)

    # --- Чат ---
    chat: ChatConfig = field(default_factory=ChatConfig)

    # --- Стикеры ---
    sticker_packs_path: str = ""  # Путь к папкам со стикерами

    def save(self) -> None:
        """Сохраняет конфигурацию в JSON-файл."""
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls) -> "ClientConfig":
        """Загружает конфигурацию из файла или создаёт дефолтную."""
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)

                # Восстанавливаем вложенные dataclass'ы
                if "theme" in data and isinstance(data["theme"], dict):
                    data["theme"] = ThemeConfig(**data["theme"])
                if "notifications" in data and isinstance(data["notifications"], dict):
                    data["notifications"] = NotificationConfig(**data["notifications"])
                if "chat" in data and isinstance(data["chat"], dict):
                    data["chat"] = ChatConfig(**data["chat"])

                return cls(**data)
            except (json.JSONDecodeError, TypeError, KeyError):
                # Если файл повреждён — создаём новый
                pass

        config = cls()
        config.save()
        return config


class AuthTokenStorage:
    """Хранилище JWT-токенов с привязкой к серверам."""

    def __init__(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        self._tokens: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        """Загружает токены из файла."""
        if TOKENS_FILE.exists():
            try:
                with open(TOKENS_FILE, "r", encoding="utf-8") as f:
                    self._tokens = json.load(f)
            except (json.JSONDecodeError, TypeError):
                self._tokens = {}

    def _save(self) -> None:
        """Сохраняет токены в файл (0600)."""
        try:
            _write_private(TOKENS_FILE, json.dumps(self._tokens, indent=2))
            # Если файл уже существовал со свободными правами — ужесточаем
            os.chmod(TOKENS_FILE, 0o600)
        except OSError as e:
            print(f"[Auth] Не удалось сохранить токены: {e}")

    def get_token(self, server_address: str) -> Optional[str]:
        """Получает токен для указанного сервера."""
        return self._tokens.get(server_address)

    def set_token(self, server_address: str, token: str) -> None:
        """Сохраняет токен для сервера."""
        self._tokens[server_address] = token
        self._save()

    def remove_token(self, server_address: str) -> None:
        """Удаляет токен для сервера."""
        self._tokens.pop(server_address, None)
        self._save()

    def clear(self) -> None:
        """Очищает все токены."""
        self._tokens.clear()
        self._save()
