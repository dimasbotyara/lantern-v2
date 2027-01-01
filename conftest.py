"""
Корень репозитория в sys.path для pytest:

- `pytest` (console script) и `python -m pytest` должны одинаково
  находить пакеты `client` и `server`;
- без этого файл импорты вида `from client.config import ...`
  падают с collection error.

Так же изолируем тесты от реальной БД/ключей/файлов пользователя:
серверные модули создают движок БД и Fernet-ключ уже при импорте,
поэтому переменные окружения выставляются ДО импорта тестовых модулей.
"""

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Один временный каталог на весь прогон, убирается при выходе.
_TEST_DIR = Path(tempfile.mkdtemp(prefix="lantern-pytest-"))
atexit.register(lambda: shutil.rmtree(_TEST_DIR, ignore_errors=True))

_TEST_ENV = {
    "LANTERN_DATABASE_URL": f"sqlite+aiosqlite:///{_TEST_DIR / 'test.db'}",
    "LANTERN_ENCRYPTION_KEY_FILE": str(_TEST_DIR / "encryption.key"),
    "LANTERN_JWT_SECRET_KEY": "lantern-pytest-secret",
    "LANTERN_STORAGE_PATH": str(_TEST_DIR / "files"),
    "LANTERN_THUMBNAILS_PATH": str(_TEST_DIR / "thumbnails"),
    "LANTERN_STICKERS_PATH": str(_TEST_DIR / "stickers"),
}
for _key, _value in _TEST_ENV.items():
    os.environ.setdefault(_key, _value)
