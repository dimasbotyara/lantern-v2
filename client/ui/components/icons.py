"""
Lantern — SVG Icon Set
Векторные иконки вместо эмодзи. Рендерятся через QSvgRenderer и
перекрашиваются в любой цвет темы (иконка = inline-SVG + цвет).

Если QtSvg недоступен (редкие сборки PyQt5), apply_icon() откатывается
на эмодзи-текст — приложение остаётся рабочим в любом случае.
"""

from PyQt5.QtCore import Qt, QByteArray, QRectF, QSize
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QFont

from client.themes.fonts import get_font_family

try:
    from PyQt5.QtSvg import QSvgRenderer
    _SVG_AVAILABLE = True
except ImportError:
    _SVG_AVAILABLE = False


# Пути в координатах 24x24 (стиль feather/lucide — только strokes)
_SVG_PATHS = {
    "search": (
        '<circle cx="11" cy="11" r="8"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/>'
    ),
    "pin": (
        '<path d="M12 17v5"/>'
        '<path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16'
        'a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9'
        'A2 2 0 0 1 15 10.76V6h1a2 2 0 0 0 0-4H8a2 2 0 0 0 0 4h1z"/>'
    ),
    "poll": (
        '<line x1="18" y1="20" x2="18" y2="10"/>'
        '<line x1="12" y1="20" x2="12" y2="4"/>'
        '<line x1="6" y1="20" x2="6" y2="14"/>'
    ),
    "attach": (
        '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57'
        'A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/>'
    ),
    "emoji": (
        '<circle cx="12" cy="12" r="10"/>'
        '<path d="M8 14s1.5 2 4 2 4-2 4-2"/>'
        '<line x1="9" y1="9" x2="9.01" y2="9"/>'
        '<line x1="15" y1="9" x2="15.01" y2="9"/>'
    ),
    "send": (
        '<path d="m22 2-7 20-4-9-9-4Z"/>'
        '<path d="M22 2 11 13"/>'
    ),
    "close": (
        '<path d="M18 6 6 18"/>'
        '<path d="m6 6 12 12"/>'
    ),
    "plus": (
        '<path d="M5 12h14"/>'
        '<path d="M12 5v14"/>'
    ),
}


def svg_available() -> bool:
    """Доступен ли рендер SVG (QtSvg)."""
    return _SVG_AVAILABLE


def make_icon(name: str, color: str, size: int = 18) -> QIcon:
    """
    Строит QIcon из inline-SVG, окрашенного в color.

    Args:
        name: Имя иконки из _SVG_PATHS.
        color: Цвет strokes (hex, например palette.subtext0).
        size: Логический размер иконки в пикселях.

    Returns:
        QIcon (пустой, если QtSvg недоступен или имя неизвестно).
    """
    if not _SVG_AVAILABLE or name not in _SVG_PATHS:
        return QIcon()

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round">{paths}</svg>'
    ).format(color=color, paths=_SVG_PATHS[name])

    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not renderer.isValid():
        return QIcon()

    # Рендерим в 4x — при уменьшении линии остаются чёткими
    pm_size = size * 4
    pixmap = QPixmap(pm_size, pm_size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter, QRectF(0, 0, pm_size, pm_size))
    painter.end()
    return QIcon(pixmap)


def apply_icon(
        button,
        name: str,
        color: str,
        size: int,
        fallback_emoji: str,
        emoji_font_size: int = 14,
) -> None:
    """
    Ставит SVG-иконку на кнопку; если QtSvg недоступен — эмодзи-текст.

    Args:
        button: QPushButton.
        name: Имя иконки.
        color: Цвет strokes.
        size: Размер иконки (px).
        fallback_emoji: Эмодзи, если SVG недоступен.
        emoji_font_size: Размер шрифта эмодзи.
    """
    icon = make_icon(name, color, size)
    if not icon.isNull():
        button.setIcon(QIcon())
        button.setIcon(icon)
        button.setIconSize(QSize(size, size))
        button.setText("")
        button.setFont(QFont())  # сброс эмодзи-шрифта
    else:
        button.setIcon(QIcon())
        button.setText(fallback_emoji)
        button.setFont(QFont(get_font_family("emoji"), emoji_font_size))
