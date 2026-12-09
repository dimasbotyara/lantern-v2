"""
Базовые тесты: папка конфигов ОС, разрешение путей данных,
и защита от абсолютных путей чужой машины в исходниках.
"""

import sys
from pathlib import Path

from client.config import get_os_config_dir


# ========================
# Папка конфигов ОС
# ========================

def test_config_dir_linux_uses_xdg(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert get_os_config_dir() == tmp_path / "lantern-v2"


def test_config_dir_linux_default(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    assert get_os_config_dir() == Path.home() / ".config" / "lantern-v2"


def test_config_dir_windows_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert get_os_config_dir() == tmp_path / "LanternV2"


def test_config_dir_macos(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    assert get_os_config_dir() == (
        Path.home() / "Library" / "Application Support" / "LanternV2"
    )


# ========================
# Пути данных сервера
# ========================

def test_database_url_relative_resolves_to_project_root():
    from server.config import PROJECT_ROOT, _resolve_database_url

    url = _resolve_database_url("sqlite+aiosqlite:///./lantern_v2.db")
    assert url == "sqlite+aiosqlite:///" + str(PROJECT_ROOT / "lantern_v2.db")


def test_database_url_absolute_untouched():
    from server.config import _resolve_database_url

    url = "sqlite+aiosqlite:////tmp/lantern_test.db"
    assert _resolve_database_url(url) == url


def test_database_url_memory_untouched():
    from server.config import _resolve_database_url

    url = "sqlite+aiosqlite:///:memory:"
    assert _resolve_database_url(url) == url


def test_data_path_relative_resolves_to_project_root():
    from server.config import PROJECT_ROOT, _resolve_data_path

    path = _resolve_data_path(Path("./storage/files"))
    assert path == (PROJECT_ROOT / "storage" / "files").resolve()


def test_data_path_absolute_untouched(tmp_path):
    from server.config import _resolve_data_path

    assert _resolve_data_path(tmp_path / "x") == tmp_path / "x"


# ========================
# Гигиена репозитория
# ========================

def test_no_absolute_machine_paths_in_sources():
    """В исходниках не должно быть абсолютных путей чужой машины."""
    repo = Path(__file__).resolve().parent.parent
    this_file = Path(__file__).resolve()
    skip_dirs = {".git", ".venv", "venv", "build", "dist", "__pycache__",
                 "node_modules", ".pytest_cache", "release-files"}
    needles = ("/home/user/", "C:\\Users\\", "/Users/")

    offenders = []
    for pattern in ("*.py", "*.yml", "*.yaml", "*.toml", "*.cfg", "*.spec"):
        for path in repo.rglob(pattern):
            if path == this_file:
                continue
            if skip_dirs.intersection(path.parts):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if any(needle in line for needle in needles):
                    offenders.append(f"{path.relative_to(repo)}:{lineno}")

    assert not offenders, f"Найдены абсолютные пути: {offenders}"


def test_bundled_fonts_are_tracked_and_present():
    """Встроенные шрифты лежат в репозитории (не зависят от машины разработчика)."""
    repo = Path(__file__).resolve().parent.parent
    fonts_root = repo / "client" / "themes" / "fonts"
    required = [
        "Inter/Inter-Regular.ttf",
        "FiraCode/FiraCode-Regular.ttf",
        "JetBrainsMono/JetBrainsMono-Regular.ttf",
        "NotoColorEmoji/NotoColorEmoji-Regular.ttf",
    ]
    for rel in required:
        assert (fonts_root / rel).is_file(), f"Нет шрифта: {rel}"
