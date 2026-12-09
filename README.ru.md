# 🏮 Lantern

<p align="center">
  <img src="assets/banner-ru.svg" alt="Lantern — зашифрованный мессенджер для локальной сети" width="100%"/>
</p>

[English](README.md) 🌐 | **Русский**

[![Python CI](https://img.shields.io/github/actions/workflow/status/dimasbotyara/lantern-v2/python-app.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&label=Python%20CI)](https://github.com/dimasbotyara/lantern-v2/actions)
[![Release](https://img.shields.io/github/v/release/dimasbotyara/lantern-v2?style=for-the-badge&logo=github&label=Release)](https://github.com/dimasbotyara/lantern-v2/releases)
[![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PyQt5](https://img.shields.io/badge/Qt-PyQt5-41CD52?style=for-the-badge&logo=qt&logoColor=white)](https://www.qt.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://opensource.org/licenses/MIT)

**Lantern** — зашифрованный мессенджер для локальной сети на Python. Сервер на FastAPI + WebSocket, клиент на PyQt5. Приватный чат без интернета: сообщения, файлы, стикеры, опросы и реакции — всё остаётся внутри твоей сети. 🔒

---

## ✨ Возможности

- 📱 **Real-time мессенджинг** — WebSocket с автореподключением и анимацией луны 🌑🌒🌕
- 🔐 **Шифрование сообщений** — Fernet (симметричное), ключ генерируется при первом запуске и бэкапится автоматически
- 📂 **Передача файлов** — простая загрузка (< 50 MB) и чанковая (до 5 GB), превью для изображений и видео
- 💬 **Богатые сообщения** — markdown (`**жирный**`, `*курсив*`, `||спойлер||`), блоки кода, инлайн-код
- ↩️ **Ответы и пересылка** — цитаты, forward с сохранением вложений
- 😂 **Реакции** — быстрые эмодзи и расширенный пикер
- 📊 **Опросы** — анонимные, с множественным выбором, живое обновление результатов
- 🎨 **Стикеры** — паки из папки `storage/stickers/`, сканируются при старте
- 🔍 **Поиск по сообщениям** — полнотекстовый поиск в чате с переходом к результату
- 📌 **Закреплённые сообщения** — закрепляй важное, просматривай из шапки чата
- 🌗 **4 темы Catppuccin** — Mocha / Macchiato / Frappé / Latte + 14 акцентных цветов
- 🔤 **Встроенные шрифты** — Inter, IBM Plex Sans, Fira Code, JetBrains Mono, Noto Color Emoji
- 📡 **Zeroconf-обнаружение** — клиент сам находит сервер в локальной сети
- 🖼️ **Аватары, статусы, «печатает...»**, закреплённые сообщения, иконка в трее
- 🔔 **Уведомления** — системные (Windows toast / notify-send) + внутренние тосты

## 🗂️ Структура репозитория

```
lantern-v2/
├── 🖥️ server/          FastAPI-сервер: роуты, WebSocket, БД, шифрование
├── 💻 client/          PyQt5-клиент: UI, сеть, темы
├── 🎨 assets/          SVG-баннеры и графика
├── 📋 requirements-*.txt   Зависимости (all / client / hosting)
├── 📦 lantern-client.spec  Спецификация PyInstaller (сборка клиента)
├── ✅ tests/           Тесты pytest
└── ⚙️ .github/         CI: тесты (Python 3.10–3.12) + релизы по тегам
```

## 🚀 Быстрый старт

1. **Клонируй и создай виртуальное окружение**

```bash
git clone https://github.com/dimasbotyara/lantern-v2.git
cd lantern-v2
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
```

2. **Установи зависимости**

```bash
pip install -r requirements-all.txt
```

3. **Запусти сервер** (по умолчанию `0.0.0.0:8190`)

```bash
python server/main.py
# или через uvicorn:
# uvicorn server.main:app --host 0.0.0.0 --port 8190 --reload
```

4. **Запусти клиент**

```bash
python client/main.py
```

Клиент сам найдёт сервер через Zeroconf — или введи адрес вручную (`IP:порт`). 🎉

## ⚙️ Конфигурация

### Сервер (`server/config.py`)

Все параметры можно переопределить переменными окружения с префиксом `LANTERN_` или через `.env` (скопируй туда `.env.example`):

| Переменная | По умолчанию | Описание |
|---|---|---|
| `LANTERN_HOST` | `0.0.0.0` | Адрес привязки |
| `LANTERN_PORT` | `8190` | Порт |
| `LANTERN_DATABASE_URL` | `sqlite+aiosqlite:///./lantern_v2.db` | БД (относительные пути — относительно корня проекта) |
| `LANTERN_JWT_SECRET_KEY` | *автогенерация* | Секрет JWT (иначе создаётся в папке конфигов ОС) |
| `LANTERN_MAX_FILE_SIZE` | 5 GB | Лимит файла |

**Где что хранится:**

- **Папка конфигов ОС** — `.env`, `.jwt_secret`, `encryption.key` (секреты и настройки):
  - Linux: `~/.config/lantern-v2/`
  - Windows: `%APPDATA%\LanternV2\`
  - macOS: `~/Library/Application Support/LanternV2/`
- **Корень проекта** — `storage/` (файлы, стикеры, превью) и `lantern_v2.db`. Относительные пути всегда разрешаются относительно корня проекта, откуда бы ты ни запустил сервер.

> ⚠️ **Не потеряй** `encryption.key` (в папке конфигов ОС) — без него зашифрованные сообщения не читаются. Бэкап `encryption.key.backup` создаётся рядом автоматически, но лучше скопировать ключ в надёжное место. Файлы из старых версий (в корне проекта) переносятся туда автоматически при первом запуске.

### Клиент (`client/config.py`)

Настройки хранятся в папке конфигов ОС (те же пути, что выше, файл `client_config.json`): адрес сервера, токены (файл с правами `0600`), тема, путь загрузок, кастомные шрифты (`fonts/`). Меняются через интерфейс: тема, шрифты, статус-текст, аватар, поведение Enter. Старые данные из `~/.lantern_v2/` переносятся автоматически.

## 📦 Релизы

Релизы публикуются CI автоматически при пуше тега с версией:

```bash
git tag v2.0.0
git push origin v2.0.0
```

Каждый релиз содержит:

- **`Lantern-Client-<tag>-<platform>.zip`** — собранный PyQt5-клиент (Linux x86_64, Windows x86_64, macOS arm64) через PyInstaller; шрифты и все ресурсы внутри. Распакуй и запусти `Lantern` (`Lantern.exe` на Windows).
- **`Lantern-Server-<tag>.zip`** — исходники сервера, готовые к запуску (без сборки): распакуй, `pip install -r requirements-hosting.txt`, `python server/main.py`.

## 🔒 Как работает шифрование

- **Сообщения и опросы** шифруются Fernet на сервере перед записью в БД и расшифровываются при отдаче клиенту
- **Ключ** генерируется один раз при первом запуске → `encryption.key` + `.backup` в папке конфигов ОС
- Если ключ потерян, а БД существует — сервер **откажется стартовать**, чтобы не молча сломать историю
- **Файлы** на диске лежат под случайными UUID-именами (без шифрования содержимого)

## 🧪 Разработка

```bash
pip install -r requirements-all.txt
pytest                 # тесты (если есть)
python server/main.py  # запуск сервера
```

- Подключение клиента к локальному серверу: `localhost:8190`
- Логи WebSocket-подключений и очистки файлов — в stdout сервера
- CI: GitHub Actions прогоняет тесты на Python 3.10 / 3.11 / 3.12

## 🛠️ Troubleshooting

- **PyQt5 не стартует на Linux** — нужны системные пакеты (`xcb`, `libxkbcommon` и др.). Клиент сам выставляет `QT_PLUGIN_PATH` на плагины из venv, но системные библиотеки никто не отменял
- **Сервер не биндится** — проверь `LANTERN_HOST` / `LANTERN_PORT` и `.env` (в папке конфигов ОС)
- **«КЛЮЧ ШИФРОВАНИЯ ПОТЕРЯН»** — верни `encryption.key` из папки конфигов ОС или удали БД для чистого старта (сообщения восстановить нельзя)
- **Zeroconf не находит сервер** — некоторые Wi-Fi роутеры режут mDNS; подключись вручную по IP
- **ffmpeg** — нужен для превью видео; без него просто не будет миниатюр

## 🤝 Contributing

Пулл-реквесты приветствуются! Опиши, что и зачем меняешь, и приложи шаги для проверки.

## 📄 License

MIT — см. [LICENSE](LICENSE).

---

<p align="center">Made with 🏮 by <b>dimasbotyara</b></p>
