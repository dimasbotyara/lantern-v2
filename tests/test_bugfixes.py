"""Регрессионные тесты на найденные баги.

Тесты не требуют PyQt5, httpx или pytest-asyncio (в CI ставятся только
requirements-all.txt + pytest): асинхронные сценарии запускаются через
asyncio.run(), а эндпоинты вызываются напрямую с сессией БД.
Изоляция от реальных данных обеспечивается conftest.py.
"""

import asyncio
import json
from io import BytesIO

import pytest
from sqlalchemy import select

from client.network.api_client import ApiClient
from client.network.discovery import DiscoveredServer
from client.utils.helpers import format_host_for_url
from server.config import config
from server.database import (
    Chat, ChatMember, FileAttachment, Message, Poll, PollOption,
    ReadState, User, async_session_factory, generate_uuid, init_database,
)
from server.encryption import encryption_manager
from server.file_manager import FileManager
from server.models import FileUploadInitRequest
from server.routes.chat_routes import (
    _get_unread_count, _is_deleted_for_user, get_chats, search_messages,
)
from server.routes.file_routes import (
    _valid_reply_to_id, init_chunked_upload, upload_chunk,
)
from server.websocket.handler import WebSocketHandler
from server.websocket.manager import ConnectedUser


# Создаём схему БД один раз до всех сценариев (сервер обычно делает это
# в lifespan, но эндпоинты здесь вызываются напрямую).
asyncio.run(init_database())


class _RecordingManager:
    """Заглушка ConnectionManager: запоминает все исходящие события."""

    def __init__(self):
        self.events = []

    async def send_to_chat(self, chat_id, event, data, exclude_user_id=None):
        self.events.append((chat_id, event, data))

    async def send_to_user(self, user_id, event, data):
        self.events.append((user_id, event, data))

    async def set_typing(self, **kwargs):
        self.events.append((kwargs["chat_id"], "typing", kwargs))

    async def stop_typing(self, chat_id, user_id):
        pass

    async def broadcast_status_change(self, *args):
        pass

    async def broadcast_to_all(self, **kwargs):
        pass


class _FakeUpload:
    """Минимальная замена fastapi.UploadFile для прямого вызова эндпоинта."""

    filename = "chunk"
    content_type = "application/octet-stream"

    def __init__(self, data: bytes):
        self._data = data

    async def read(self, size: int = -1) -> bytes:
        return self._data


async def _seed():
    """Создаёт изолированный набор: 3 пользователя, 2 чата, сообщения, опрос."""
    suffix = generate_uuid()[:8]

    async with async_session_factory() as session:
        users = [
            User(id=generate_uuid(), username=f"a{suffix}", display_name="Alice",
                 password_hash="x", status="online"),
            User(id=generate_uuid(), username=f"b{suffix}", display_name="Bob",
                 password_hash="x", status="online"),
            User(id=generate_uuid(), username=f"e{suffix}", display_name="Eve",
                 password_hash="x", status="online"),
        ]
        chat = Chat(id=generate_uuid(), chat_type="direct", name=None)
        other = Chat(id=generate_uuid(), chat_type="direct", name=None)
        session.add_all([*users, chat, other])
        await session.flush()

        alice, bob, eve = users
        session.add_all([
            ChatMember(id=generate_uuid(), chat_id=chat.id, user_id=alice.id),
            ChatMember(id=generate_uuid(), chat_id=chat.id, user_id=bob.id),
            ChatMember(id=generate_uuid(), chat_id=other.id, user_id=eve.id),
        ])
        await session.flush()

        hidden = Message(
            id=generate_uuid(), chat_id=chat.id, author_id=alice.id,
            message_type="text",
            content_encrypted=encryption_manager.encrypt("секретная иголка"),
            deleted_for_users=json.dumps([bob.id]),
        )
        visible = Message(
            id=generate_uuid(), chat_id=chat.id, author_id=alice.id,
            message_type="text",
            content_encrypted=encryption_manager.encrypt("обычное сообщение"),
        )
        foreign = Message(
            id=generate_uuid(), chat_id=other.id, author_id=eve.id,
            message_type="text", content_encrypted=encryption_manager.encrypt("чужой чат"),
        )
        poll_msg = Message(
            id=generate_uuid(), chat_id=chat.id, author_id=alice.id,
            message_type="poll",
        )
        session.add_all([hidden, visible, foreign, poll_msg])
        await session.flush()

        poll = Poll(
            id=generate_uuid(), message_id=poll_msg.id,
            question_encrypted=encryption_manager.encrypt("Вопрос?"),
            is_multiple_choice=False,
        )
        session.add(poll)
        await session.flush()
        options = [
            PollOption(id=generate_uuid(), poll_id=poll.id,
                       text_encrypted=encryption_manager.encrypt("A"), position=0),
            PollOption(id=generate_uuid(), poll_id=poll.id,
                       text_encrypted=encryption_manager.encrypt("B"), position=1),
        ]
        session.add_all(options)
        await session.commit()

        return {
            "alice": alice.id, "bob": bob.id, "eve": eve.id,
            "chat": chat.id, "other": other.id,
            "hidden": hidden.id, "visible": visible.id, "foreign": foreign.id,
            "poll": poll.id, "option_a": options[0].id, "option_b": options[1].id,
        }


def _connected(user_id, username="alice"):
    return ConnectedUser(
        user_id=user_id, username=username,
        display_name=username.title(), websocket=None,
    )


# ========================
# Чанковая загрузка
# ========================

def test_chunked_upload_is_order_independent_and_idempotent():
    """Чанки могут приходить в любом порядке и повторяться (ретраи)."""
    async def scenario():
        fm = FileManager()
        upload_id = f"upload-{generate_uuid()}"
        await fm.init_upload(upload_id, "archive.tar.gz", 3)

        results = []
        for index, data in [(2, b"CCC"), (0, b"AAA"), (2, b"CCC"), (1, b"BBB")]:
            results.append(await fm.save_chunk(upload_id, index, data))

        file_path = config.storage_path / results[-1][1]
        content = file_path.read_bytes()
        file_path.unlink(missing_ok=True)
        return results, content

    results, content = asyncio.run(scenario())

    assert content == b"AAABBBCCC"
    assert [r[0] for r in results] == [False, False, False, True]
    assert [r[2] for r in results] == [1, 2, 2, 3]
    assert not list(config.storage_path.glob(".parts-*"))


def test_chunked_upload_rejects_invalid_chunk_index():
    """Индекс вне [0, total) не должен «засчитываться» как принятый чанк."""
    async def scenario():
        fm = FileManager()
        upload_id = f"upload-{generate_uuid()}"
        await fm.init_upload(upload_id, "x.bin", 2)
        await fm.save_chunk(upload_id, 0, b"AA")

        errors = []
        for index in (-1, 2, 99):
            try:
                await fm.save_chunk(upload_id, index, b"ZZ")
                errors.append(None)
            except ValueError as exc:
                errors.append(str(exc))

        # Загрузка всё ещё ждёт второй чанк
        first, second, _ = await fm.save_chunk(upload_id, 1, b"BB")
        path = config.storage_path / second
        content = path.read_bytes()
        path.unlink(missing_ok=True)
        return errors, first, content

    errors, is_complete, content = asyncio.run(scenario())

    assert all(e is not None for e in errors)
    assert is_complete is True
    assert content == b"AABB"
    assert not list(config.storage_path.glob(".parts-*"))


def test_chunked_upload_handles_concurrent_chunks():
    """Одновременно пришедшие чанки не гоняются за сборкой файла."""
    async def scenario():
        fm = FileManager()
        upload_id = f"upload-{generate_uuid()}"
        await fm.init_upload(upload_id, "parallel.bin", 4)
        payloads = [(3, b"DDD"), (1, b"BBB"), (0, b"AAA"), (2, b"CCC")]
        results = await asyncio.gather(*[
            fm.save_chunk(upload_id, index, data)
            for index, data in payloads
        ])
        stored = results[0][1]
        path = config.storage_path / stored
        content = path.read_bytes()
        path.unlink(missing_ok=True)
        return results, content

    results, content = asyncio.run(scenario())
    assert content == b"AAABBBCCCDDD"
    assert sum(1 for r in results if r[0]) == 1  # ровно одна сборка
    assert not list(config.storage_path.glob(".parts-*"))


def test_chunked_upload_endpoint_counts_unique_chunks_only():
    """upload_chunks в БД = число УНИКАЛЬНЫХ чанков, файл не испорчен."""
    async def scenario():
        ids = await _seed()
        alice = (await _user(ids["alice"]))
        async with async_session_factory() as session:
            init = await init_chunked_upload(
                FileUploadInitRequest(
                    chat_id=ids["chat"], filename="big.bin", file_size=3,
                    mime_type="application/octet-stream", total_chunks=2,
                ),
                current_user=alice, session=session,
            )
        upload_id = init.upload_id

        responses = []
        for index, data in [(0, b"AA"), (0, b"AA"), (1, b"B")]:
            async with async_session_factory() as session:
                responses.append(await upload_chunk(
                    upload_id, chunk_index=index, chunk=_FakeUpload(data),
                    current_user=alice, session=session,
                ))

        async with async_session_factory() as session:
            att = (await session.execute(
                select(FileAttachment).where(FileAttachment.message_id == upload_id)
            )).scalar_one_or_none()
            file_path = config.storage_path / att.stored_filename
            content = file_path.read_bytes()
            file_path.unlink(missing_ok=True)
            return responses, att, content

    responses, attachment, content = asyncio.run(scenario())

    assert content == b"AAB"
    assert attachment.uploaded_chunks == 2
    assert attachment.upload_complete is True
    assert [r["uploaded_chunks"] for r in responses] == [1, 1, 2]
    assert [r["is_complete"] for r in responses] == [False, False, True]


async def _user(user_id):
    async with async_session_factory() as session:
        return (await session.execute(
            select(User).where(User.id == user_id)
        )).scalar_one()


def test_upload_init_request_rejects_bad_sizes():
    with pytest.raises(Exception):
        FileUploadInitRequest(chat_id="c", filename="x", file_size=0, total_chunks=1)
    with pytest.raises(Exception):
        FileUploadInitRequest(chat_id="c", filename="x", file_size=10, total_chunks=0)


def test_safe_extension_and_active_upload_flag():
    fm = FileManager()
    assert fm._safe_extension("photo.PNG") == ".PNG"
    assert fm._safe_extension("Makefile") == ""
    assert fm._safe_extension("evil.name/with.slash") != ".name/with.slash"
    assert not fm.has_active_upload("missing")


# ========================
# WebSocket: членство и валидация
# ========================

def test_typing_requires_chat_membership():
    """Не участник чата не может «печатать» в нём."""
    async def scenario():
        ids = await _seed()
        manager = _RecordingManager()
        handler = WebSocketHandler(manager=manager)

        await handler.handle_event(_connected(ids["eve"], "eve"), json.dumps(
            {"event": "typing", "data": {"chat_id": ids["chat"]}}
        ))
        outsider_events = list(manager.events)

        manager.events.clear()
        await handler.handle_event(_connected(ids["alice"]), json.dumps(
            {"event": "typing", "data": {"chat_id": ids["chat"]}}
        ))
        return outsider_events, list(manager.events)

    outsider, member = asyncio.run(scenario())
    assert outsider == []
    assert len(member) == 1 and member[0][1] == "typing"


def test_ws_handlers_ignore_wrong_payload_types():
    """Невалидный JSON-пейлоад не должен ронять обработчик событий."""
    async def scenario():
        ids = await _seed()
        manager = _RecordingManager()
        handler = WebSocketHandler(manager=manager)
        conn = _connected(ids["alice"])
        payloads = [
            {"event": "send_message", "data": {"chat_id": ids["chat"], "content": 42}},
            {"event": "edit_message", "data": {"message_id": ids["visible"], "new_content": []}},
            {"event": "create_poll", "data": {"chat_id": ids["chat"], "question": None,
                                              "options": ["a", "b"]}},
            {"event": "set_status", "data": {"status": {"bad": "type"}}},
            {"event": "vote_poll", "data": {"poll_id": ids["poll"], "option_ids": "oops"}},
            {"event": "forward_messages", "data": {"message_ids": "oops",
                                                   "target_chat_id": ids["chat"]}},
        ]
        for payload in payloads:
            await handler.handle_event(conn, json.dumps(payload))
        return list(manager.events)

    events = asyncio.run(scenario())
    assert events == []


def test_single_choice_poll_revote_does_not_fail():
    """Повторный голос за тот же вариант не ловит UNIQUE(option_id, user_id)."""
    async def scenario():
        ids = await _seed()
        manager = _RecordingManager()
        handler = WebSocketHandler(manager=manager)
        conn = _connected(ids["bob"], "bob")
        payload = {"event": "vote_poll", "data": {
            "poll_id": ids["poll"], "option_ids": [ids["option_a"]],
        }}

        await handler.handle_event(conn, json.dumps(payload))
        first = [e[1] for e in manager.events]
        manager.events.clear()
        await handler.handle_event(conn, json.dumps(payload))
        second = [e[1] for e in manager.events]

        async with async_session_factory() as session:
            from server.database import PollVote
            votes = (await session.execute(select(PollVote))).scalars().all()
            own = [v for v in votes if v.user_id == ids["bob"]]
            return first, second, len(own), own[0].option_id if own else None

    first, second, count, option_id = asyncio.run(scenario())
    assert first == ["poll_update"]
    assert second == ["poll_update"]
    assert count == 1


def test_mark_read_rejects_message_from_another_chat():
    async def scenario():
        ids = await _seed()
        manager = _RecordingManager()
        handler = WebSocketHandler(manager=manager)
        await handler.handle_event(_connected(ids["bob"], "bob"), json.dumps({
            "event": "mark_read",
            "data": {"chat_id": ids["chat"], "last_message_id": ids["foreign"]},
        }))
        async with async_session_factory() as session:
            state = (await session.execute(
                select(ReadState).where(ReadState.user_id == ids["bob"])
            )).scalar_one_or_none()
            return state

    assert asyncio.run(scenario()) is None


# ========================
# REST: поиск, непрочитанные, reply
# ========================

def test_deleted_for_me_messages_are_hidden_everywhere():
    async def scenario():
        ids = await _seed()
        bob = await _user(ids["bob"])
        async with async_session_factory() as session:
            found = await search_messages(ids["chat"], "иголка", 1, 20, bob, session)
            unread = await _get_unread_count(session, ids["chat"], ids["bob"])
            chats = await get_chats(bob, session)
            own_chat = next(c for c in chats if c.id == ids["chat"])

            all_msgs = (await session.execute(
                select(Message).where(Message.chat_id == ids["chat"])
            )).scalars().all()
            expected_unread = sum(
                1 for m in all_msgs
                if m.author_id != ids["bob"] and not m.is_deleted
                and not _is_deleted_for_user(m, ids["bob"])
            )
            return found["total"], unread, expected_unread, own_chat.last_message, ids

    total, unread, expected, last_message, ids = asyncio.run(scenario())
    assert total == 0
    assert unread == expected  # удалённое «для себя» не считается непрочитанным
    assert expected < 3  # ...а всего чужих сообщений в чате было 3
    assert last_message is not None
    assert last_message.id != ids["hidden"]  # превью чата не пропало


def test_reply_to_id_must_belong_to_the_chat():
    async def scenario():
        ids = await _seed()
        async with async_session_factory() as session:
            good = await _valid_reply_to_id(session, ids["chat"], ids["visible"])
            foreign = await _valid_reply_to_id(session, ids["chat"], ids["foreign"])
            missing = await _valid_reply_to_id(session, ids["chat"], "no-such-message")
            nullish = await _valid_reply_to_id(session, ids["chat"], "null")
            return good, foreign, missing, nullish

    good, foreign, missing, nullish = asyncio.run(scenario())
    assert good is not None
    assert foreign is None
    assert missing is None
    assert nullish is None


def test_disconnect_keeps_invisible_status():
    """«Невидимка» не должна сбрасываться при отключении/переподключении."""
    async def scenario():
        ids = await _seed()
        from server.websocket.manager import ConnectionManager

        async with async_session_factory() as session:
            user = (await session.execute(
                select(User).where(User.id == ids["bob"])
            )).scalar_one()
            user.status = "invisible"
            await session.commit()

        manager = ConnectionManager()
        conn = ConnectedUser(
            user_id=ids["bob"], username="bob", display_name="Bob", websocket=None,
        )
        manager._connections[ids["bob"]] = {conn}
        await manager.disconnect(ids["bob"])

        async with async_session_factory() as session:
            return (await session.execute(
                select(User.status).where(User.id == ids["bob"])
            )).scalar_one()

    assert asyncio.run(scenario()) == "invisible"


def test_init_database_survives_duplicate_general_chats():
    """Несколько #general в БД не должны валить старт сервера."""
    async def scenario():
        async with async_session_factory() as session:
            session.add_all([
                Chat(id=generate_uuid(), chat_type="general", name="general"),
                Chat(id=generate_uuid(), chat_type="general", name="general"),
            ])
            await session.commit()
        await init_database()
        async with async_session_factory() as session:
            return len((await session.execute(
                select(Chat).where(Chat.chat_type == "general")
            )).scalars().all())

    assert asyncio.run(scenario()) >= 2


# ========================
# Клиент: URL
# ========================

def test_ipv6_hosts_are_bracketed_in_urls():
    assert format_host_for_url("192.168.0.2") == "192.168.0.2"
    assert format_host_for_url("fe80::1") == "[fe80::1]"
    assert format_host_for_url("[::1]") == "[::1]"

    server = DiscoveredServer(name="Lantern", host="fe80::1", port=8190)
    assert server.http_url == "http://[fe80::1]:8190"
    assert server.ws_url == "ws://[fe80::1]:8190/ws"


def test_url_builders_are_plain_strings():
    """get_avatar_url() должен возвращать str, а не корутину."""
    async def scenario():
        client = ApiClient()
        await client.connect("fe80::1", 8190)
        urls = (
            client.get_avatar_url("u1"),
            client.get_thumbnail_url("f1"),
            client.get_sticker_url("s1"),
        )
        await client.close()
        return client, urls

    client, urls = asyncio.run(scenario())
    assert all(isinstance(u, str) for u in urls)
    assert urls[0] == "http://[fe80::1]:8190/api/files/avatar/u1"
    assert urls[1].endswith("/thumbnail/f1")
    assert urls[2].endswith("/sticker/s1")
