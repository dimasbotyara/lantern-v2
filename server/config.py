"""
Lantern v2 — Server Configuration
Централизованная конфигурация сервера.

Где что хранится:
- Папка конфигов ОС (Linux: ~/.config/lantern-v2, Windows: %APPDATA%\\LanternV2,
  macOS: ~/Library/Application Support/LanternV2):
      .env, .jwt_secret, encryption.key — настройки и секреты.
- Корень проекта (каталог, в котором лежит server/):
      storage/ (файлы, стикеры, превью), lantern_v2.db — данные.
      Относительные пути разрешаются относительно корня проекта,
      а не текущего рабочего каталога.
"""

import os
import secrets
import shutil
import sys
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


# Корень проекта: каталог, в котором лежит папка server/
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_os_config_dir(app_name: str = "lantern-v2") -> Path:
    """Папка конфигов ОС (логика совпадает с client/config.py)."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "LanternV2"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "LanternV2"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / app_name


SERVER_CONFIG_DIR = get_os_config_dir()
ENV_FILE = SERVER_CONFIG_DIR / ".env"
JWT_SECRET_FILE = SERVER_CONFIG_DIR / ".jwt_secret"


def _migrate_legacy_files() -> None:
    """Переносит конфиги и секреты из корня проекта в папку конфигов ОС.

    Вызывается ДО создания ServerConfig(), чтобы подхватился перенесённый .env.
    """
    try:
        SERVER_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        for name in (".env", ".jwt_secret", "encryption.key", "encryption.key.backup"):
            src, dst = PROJECT_ROOT / name, SERVER_CONFIG_DIR / name
            if src.exists() and not dst.exists():
                shutil.move(str(src), str(dst))
                print(f"[Config] 📦 Перенесено: {src} → {dst}")
    except OSError as e:
        print(f"[Config] ⚠️  Не удалось перенести файлы конфигурации: {e}")


_migrate_legacy_files()


def _resolve_data_path(path: Path) -> Path:
    """Относительные пути данных разрешаем относительно корня проекта."""
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


_SQLITE_PREFIX = "sqlite+aiosqlite:///"


def _resolve_database_url(url: str) -> str:
    """Привязывает относительный путь SQLite в database_url к корню проекта.

    Абсолютные пути и :memory: не трогает.
    """
    if not url.startswith(_SQLITE_PREFIX):
        return url
    raw = url[len(_SQLITE_PREFIX):]
    if not raw or raw == ":memory:" or raw.startswith("file:") or Path(raw).is_absolute():
        return url
    return _SQLITE_PREFIX + str((PROJECT_ROOT / raw).resolve())


class ServerConfig(BaseSettings):
    """Основные настройки сервера Lantern v2."""

    # --- Сеть ---
    host: str = Field(default="0.0.0.0", description="Адрес привязки сервера")
    port: int = Field(default=8190, description="Порт сервера")
    service_name: str = Field(default="Lantern v2 Chat", description="Имя сервиса для Zeroconf")

    # --- База данных ---
    database_url: str = Field(
        default="sqlite+aiosqlite:///./lantern_v2.db",
        description="URL подключения к БД (относительный путь — относительно корня проекта)"
    )

    # --- JWT ---
    jwt_secret_key: str = Field(
        default="lantern-v2-super-secret-key-change-me",
        description="Секретный ключ для подписи JWT-токенов"
    )
    jwt_algorithm: str = Field(default="HS256", description="Алгоритм JWT")
    jwt_expire_hours: int = Field(default=720, description="Время жизни токена в часах (30 дней)")

    # --- Файлы ---
    storage_path: Path = Field(default=Path("./storage/files"), description="Путь хранения файлов")
    thumbnails_path: Path = Field(default=Path("./storage/thumbnails"), description="Путь хранения превью")
    stickers_path: Path = Field(default=Path("./storage/stickers"), description="Путь хранения стикеров")
    max_file_size: int = Field(default=5 * 1024 * 1024 * 1024, description="Макс. размер файла (5 GB)")
    chunk_size: int = Field(default=1024 * 1024, description="Размер чанка при загрузке (1 MB)")
    thumbnail_max_size: tuple = (300, 300)
    image_preview_max_size: tuple = (800, 800)

    # --- Шифрование ---
    # Секрет хранится в папке конфигов ОС; относительные пути (например,
    # заданные через LANTERN_ENCRYPTION_KEY_FILE) тоже разрешаются от неё.
    encryption_key_file: Path = Field(
        default=SERVER_CONFIG_DIR / "encryption.key",
        description="Путь к файлу с ключом шифрования Fernet (в папке конфигов ОС)"
    )

    # --- Сообщения ---
    max_message_length: int = Field(default=4096, description="Макс. длина сообщения")
    messages_per_page: int = Field(default=50, description="Количество сообщений на странице")

    # --- Опросы ---
    max_poll_options: int = Field(default=10, description="Макс. вариантов ответа в опросе")

    # --- Zeroconf ---
    zeroconf_type: str = Field(default="_lantern-chat._tcp.local.", description="Тип сервиса Zeroconf")

    model_config = SettingsConfigDict(
        env_prefix="LANTERN_",
        env_file=ENV_FILE,
    )

    def ensure_directories(self) -> None:
        """Создаёт необходимые директории если они не существуют."""
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.thumbnails_path.mkdir(parents=True, exist_ok=True)
        self.stickers_path.mkdir(parents=True, exist_ok=True)


# Глобальный экземпляр конфигурации
config = ServerConfig()

# Относительные пути данных привязываем к корню проекта (не к CWD)
config.storage_path = _resolve_data_path(config.storage_path)
config.thumbnails_path = _resolve_data_path(config.thumbnails_path)
config.stickers_path = _resolve_data_path(config.stickers_path)
config.database_url = _resolve_database_url(config.database_url)

# Ключ шифрования — секрет: относительные пути разрешаем от папки конфигов ОС
if not config.encryption_key_file.is_absolute():
    config.encryption_key_file = (SERVER_CONFIG_DIR / config.encryption_key_file).resolve()

# === JWT-секрет ===
# Дефолтный секрет известен всем, кто видел репозиторий — с ним можно
# подделать токен любого пользователя. Поэтому при первом запуске
# генерируем случайный секрет и сохраняем в папке конфигов ОС рядом с ключом
# шифрования. Явно заданный LANTERN_JWT_SECRET_KEY не трогаем.
_INSECURE_DEFAULT_SECRET = "lantern-v2-super-secret-key-change-me"

if config.jwt_secret_key == _INSECURE_DEFAULT_SECRET:
    try:
        SERVER_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        if JWT_SECRET_FILE.exists():
            _stored = JWT_SECRET_FILE.read_text().strip()
            if _stored:
                config.jwt_secret_key = _stored
        else:
            _generated = secrets.token_urlsafe(48)
            JWT_SECRET_FILE.write_text(_generated)
            config.jwt_secret_key = _generated
            print(f"[Config] 🔑 Сгенерирован JWT-секрет: {JWT_SECRET_FILE} (не теряйте его!)")
    except OSError as e:
        print(f"[Config] ⚠️  Не удалось сохранить JWT-секрет ({e}), "
              f"используется ДЕФОЛТНЫЙ — задайте LANTERN_JWT_SECRET_KEY!")
