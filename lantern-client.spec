# -*- mode: python ; coding: utf-8 -*-
"""
Спецификация PyInstaller для клиента Lantern.

Сборка:
    pyinstaller --noconfirm lantern-client.spec

Результат:
    dist/Lantern/          (Linux / Windows — папка с приложением)
    Литералы-ресурсы (шрифты) кладутся в бандл с той же структурой
    каталогов, что и в репозитории, чтобы client/themes/fonts.py
    находил их через Path(__file__).parent / "fonts" в обычном
    и в frozen-режиме.
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)

# --- Ресурсы: шрифты (только .ttf/.otf — они реально используются в рантайме) ---
datas = []
fonts_root = ROOT / "client" / "themes" / "fonts"
for pattern in ("*.ttf", "*.otf"):
    for font_file in sorted(fonts_root.rglob(pattern)):
        rel_parent = font_file.parent.relative_to(fonts_root)
        if str(rel_parent) == ".":
            dest = "client/themes/fonts"
        else:
            dest = f"client/themes/fonts/{rel_parent.as_posix()}"
        datas.append((str(font_file), dest))

# plyer грузит платформенные модули лениво — собираем все подмодули явно
hiddenimports = collect_submodules("plyer")

a = Analysis(
    ["client/main.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Lantern",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    # На Windows без консоли: приложение GUI, логи не нужны.
    # На Linux/macOS консоль оставляем — удобно запускать из терминала.
    console=sys.platform != "win32",
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Lantern",
)
