# 🏮 Lantern

<p align="center">
  <img src="assets/banner.svg" alt="Lantern — Encrypted LAN Messenger" width="100%"/>
</p>

**English** | [Русский](README.ru.md) 🌐

[![Python CI](https://img.shields.io/github/actions/workflow/status/dimasbotyara/lantern-v2/python-app.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&label=Python%20CI)](https://github.com/dimasbotyara/lantern-v2/actions)
[![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PyQt5](https://img.shields.io/badge/Qt-PyQt5-41CD52?style=for-the-badge&logo=qt&logoColor=white)](https://www.qt.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://opensource.org/licenses/MIT)

**Lantern** is an encrypted messenger for your local network, written in Python. FastAPI + WebSocket server, PyQt5 desktop client. Private chat with no internet required: messages, files, stickers, polls and reactions — everything stays inside your network. 🔒

---

## ✨ Features

- 📱 **Real-time messaging** — WebSocket with auto-reconnect and a moon-phase animation 🌑🌒🌕
- 🔐 **Encrypted messages** — Fernet (symmetric); the key is generated on first start and backed up automatically
- 📂 **File transfer** — simple upload (< 50 MB) and chunked upload (up to 5 GB), thumbnails for images and videos
- 💬 **Rich messages** — markdown (`**bold**`, `*italic*`, `||spoiler||`), code blocks, inline code
- ↩️ **Replies & forwarding** — quotes, forward with attachments preserved
- 😂 **Reactions** — quick emoji bar and an extended picker
- 📊 **Polls** — anonymous, multiple choice, live result updates
- 🎨 **Stickers** — packs from `storage/stickers/`, scanned at startup
- 🔍 **Message search** — full-text search within a chat, jump straight to the result
- 📌 **Pinned messages** — pin important messages, browse them from the header
- 🌗 **4 Catppuccin themes** — Mocha / Macchiato / Frappé / Latte + 14 accent colors
- 🔤 **Bundled fonts** — Inter, IBM Plex Sans, Fira Code, JetBrains Mono, Noto Color Emoji
- 📡 **Zeroconf discovery** — the client finds the server on the LAN automatically
- 🖼️ **Avatars, statuses, typing indicator**, pinned messages bar, tray icon
- 🔔 **Notifications** — system (Windows toast / notify-send) + in-app toasts

## 🗂️ Repository layout

```
lantern/
├── 🖥️ server/          FastAPI server: routes, WebSocket, DB, encryption
├── 💻 client/          PyQt5 client: UI, networking, themes
├── 🎨 assets/          SVG banners and graphics
├── 📋 requirements-*.txt   Dependencies (all / client / hosting)
└── ⚙️ .github/         CI (Python 3.10–3.12)
```

## 🚀 Quick start

1. **Clone and create a virtual environment**

```bash
git clone https://github.com/dimasbotyara/lantern.git
cd lantern
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
```

2. **Install dependencies**

```bash
pip install -r requirements-all.txt
```

3. **Run the server** (defaults to `0.0.0.0:8190`)

```bash
python server/main.py
# or with uvicorn:
# uvicorn server.main:app --host 0.0.0.0 --port 8190 --reload
```

4. **Run the client**

```bash
python client/main.py
```

The client discovers the server via Zeroconf automatically — or just type the address (`IP:port`) manually. 🎉

## ⚙️ Configuration

### Server (`server/config.py`)

Every setting can be overridden with `LANTERN_`-prefixed environment variables or a `.env` file:

| Variable | Default | Description |
|---|---|---|
| `LANTERN_HOST` | `0.0.0.0` | Bind address |
| `LANTERN_PORT` | `8190` | Port |
| `LANTERN_DATABASE_URL` | `sqlite+aiosqlite:///./lantern_v2.db` | Database |
| `LANTERN_JWT_SECRET_KEY` | *auto-generated* | JWT secret (otherwise stored in `.jwt_secret`) |
| `LANTERN_MAX_FILE_SIZE` | 5 GB | File size limit |

> ⚠️ **Do not lose** `encryption.key` — without it the encrypted messages are unreadable. A `encryption.key.backup` is created automatically, but keep a copy somewhere safe.

### Client (`client/config.py`)

Settings live in `~/.lantern_v2/`: server address, tokens (stored with `0600` permissions), theme, download path. Everything is editable from the UI: theme, fonts, custom status, avatar, Enter behavior.

## 🔒 How encryption works

- **Messages and polls** are encrypted with Fernet on the server before being stored in the DB and decrypted when sent to clients
- **The key** is generated once on first start → `encryption.key` + `.backup`
- If the key is lost while the DB still exists, the server **refuses to start** instead of silently breaking the history
- **Files** are stored on disk under random UUID names (contents are not encrypted)

## 🧪 Development

```bash
pip install -r requirements-all.txt
pytest                 # tests (if present)
python server/main.py  # start the server
```

- Connect the client to a local server: `localhost:8190`
- WebSocket connections and file-cleanup logs go to server stdout
- CI: GitHub Actions runs tests on Python 3.10 / 3.11 / 3.12

## 🛠️ Troubleshooting

- **PyQt5 won't start on Linux** — you need system packages (`xcb`, `libxkbcommon`, etc.). The client sets `QT_PLUGIN_PATH` to the venv plugins on its own, but system libraries are still required
- **Server fails to bind** — check `LANTERN_HOST` / `LANTERN_PORT` and your `.env`
- **"Encryption key lost"** — restore `encryption.key` or delete the DB for a clean start (messages cannot be recovered)
- **Zeroconf doesn't find the server** — some Wi-Fi routers block mDNS; connect manually by IP
- **ffmpeg** — required for video thumbnails; without it you just won't get previews

## 🤝 Contributing

Pull requests are welcome! Describe what you changed and why, and include steps to verify.

## 📄 License

MIT — see [LICENSE](LICENSE).

---

<p align="center">Made with 🏮 by <b>dimasbotyara</b></p>
