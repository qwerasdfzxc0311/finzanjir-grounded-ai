import pytest
from fastapi.testclient import TestClient

from finzanjir_api.app import app
import finzanjir_api.telegram as telegram


client = TestClient(app)


def _configure(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token-not-real")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "test_webhook_secret_123")
    monkeypatch.setenv("TELEGRAM_SETUP_SECRET", "test_setup_secret_456")


@pytest.fixture(autouse=True)
def _clear_telegram_memory():
    telegram._CHAT_STATE.clear()
    telegram._SEEN_UPDATES.clear()
    telegram._PENDING_UPDATES.clear()
    yield
    telegram._CHAT_STATE.clear()
    telegram._SEEN_UPDATES.clear()
    telegram._PENDING_UPDATES.clear()


def test_telegram_webhook_requires_configuration(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)
    monkeypatch.delenv("TELEGRAM_SETUP_SECRET", raising=False)

    response = client.post("/api/telegram/webhook", json={})

    assert response.status_code == 503


def test_telegram_webhook_rejects_invalid_secret(monkeypatch):
    _configure(monkeypatch)

    response = client.post(
        "/api/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
        json={},
    )

    assert response.status_code == 403


def test_telegram_webhook_acknowledges_non_message_updates(monkeypatch):
    _configure(monkeypatch)

    response = client.post(
        "/api/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "test_webhook_secret_123"},
        json={"update_id": 1, "callback_query": {"id": "example"}},
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True, "ignored": True}


def test_group_chat_messages_are_ignored_for_privacy(monkeypatch):
    _configure(monkeypatch)

    response = client.post(
        "/api/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "test_webhook_secret_123"},
        json={
            "update_id": 23,
            "message": {
                "chat": {"id": -1001234567890, "type": "supergroup"},
                "text": "Maxfiy savol",
            },
        },
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True, "ignored": True}
    assert -1001234567890 not in telegram._CHAT_STATE


def test_duplicate_telegram_update_is_ignored(monkeypatch):
    _configure(monkeypatch)
    headers = {"X-Telegram-Bot-Api-Secret-Token": "test_webhook_secret_123"}
    payload = {"update_id": 22, "callback_query": {"id": "example"}}

    first = client.post("/api/telegram/webhook", headers=headers, json=payload)
    second = client.post("/api/telegram/webhook", headers=headers, json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json() == {"ok": True, "duplicate": True}


def test_conversation_history_is_bounded_and_reset():
    telegram._remember_turn(7, "savol", "javob")
    history = telegram._conversation_history(7)

    assert history == [
        {"role": "user", "content": "savol"},
        {"role": "assistant", "content": "javob"},
    ]

    for index in range(16):
        telegram._remember_turn(7, f"q{index}", f"a{index}")

    assert len(telegram._conversation_history(7)) == telegram._MAX_HISTORY_TURNS * 2
    telegram._clear_conversation(7)
    assert telegram._conversation_history(7) == []


def test_rate_limit_allows_eight_messages_then_blocks():
    for _ in range(telegram._RATE_MAX_MESSAGES):
        assert telegram._rate_limited(10) is False
    assert telegram._rate_limited(10) is True


def test_long_telegram_answer_is_split_without_losing_text():
    source = ("a" * 3800) + " " + ("b" * 500)
    chunks = telegram._split_message(source)

    assert len(chunks) == 2
    assert all(len(chunk) <= telegram._MAX_MESSAGE_LENGTH for chunk in chunks)
    assert "".join(chunks).replace(" ", "") == source.replace(" ", "")


def test_telegram_registration_fails_closed_without_public_https_url(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.delenv("FINZANJIR_PUBLIC_URL", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)

    response = client.post(
        "/api/telegram/register",
        headers={"X-Finzanjir-Setup-Secret": "test_setup_secret_456"},
    )

    assert response.status_code == 503


def test_telegram_registration_uses_webhook_secret(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setenv("FINZANJIR_PUBLIC_URL", "https://finzanjir.example")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True, "result": True}

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout
            self.calls = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, url, json):
            self.calls.append((url, json))
            if url.endswith("/setWebhook"):
                assert json["secret_token"] == "test_webhook_secret_123"
                assert json["url"] == "https://finzanjir.example/api/telegram/webhook"
            elif url.endswith("/setMyCommands"):
                commands = {item["command"] for item in json["commands"]}
                assert {"start", "help", "about", "project", "signals", "status", "privacy", "reset", "kanal"} <= commands
                assert all(len(item["description"]) <= 256 for item in json["commands"])
            else:
                raise AssertionError(f"Unexpected Telegram API endpoint: {url}")
            return FakeResponse()

    monkeypatch.setattr(telegram.httpx, "AsyncClient", FakeAsyncClient)

    response = client.post(
        "/api/telegram/register",
        headers={"X-Finzanjir-Setup-Secret": "test_setup_secret_456"},
    )

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["commands_configured"] is True


def test_telegram_memory_chat_key_is_hashed_and_history_is_bounded():
    key = telegram._memory_chat_key(123456789, "x" * 40)
    assert len(key) == 64
    assert key != "123456789"
    history = [{"role": "user", "content": str(i)} for i in range(30)]
    assert len(telegram._validate_history(history)) == telegram._MAX_HISTORY_TURNS * 2


def test_telegram_memory_configuration_is_all_or_nothing(monkeypatch):
    for name in (
        "FINZANJIR_MEMORY_URL",
        "FINZANJIR_MEMORY_SERVICE_TOKEN",
        "TELEGRAM_MEMORY_ENCRYPTION_KEY",
        "TELEGRAM_MEMORY_HASH_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    assert telegram._memory_config() is None
    monkeypatch.setenv("FINZANJIR_MEMORY_URL", "https://runtime.example")
    with pytest.raises(RuntimeError):
        telegram._memory_config()


def test_durable_telegram_memory_encrypts_before_sending(monkeypatch):
    import asyncio
    from cryptography.fernet import Fernet
    encryption_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("FINZANJIR_MEMORY_URL", "https://runtime.example")
    monkeypatch.setenv("FINZANJIR_MEMORY_SERVICE_TOKEN", "service-test-token")
    monkeypatch.setenv("TELEGRAM_MEMORY_ENCRYPTION_KEY", encryption_key)
    monkeypatch.setenv("TELEGRAM_MEMORY_HASH_KEY", "h" * 40)

    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    class FakeClient:
        async def put(self, url, headers, json):
            assert url.startswith("https://runtime.example/v1/telegram/chats/")
            assert headers["Authorization"] == "Bearer service-test-token"
            assert len(url.rsplit("/", 1)[-1]) == 64
            assert "savol" not in json["ciphertext"]
            return FakeResponse({"saved": True})

        async def get(self, url, headers):
            cipher = Fernet(encryption_key.encode("ascii"))
            encrypted = cipher.encrypt(
                '[{"role":"user","content":"savol"}]'.encode("utf-8")
            ).decode("ascii")
            return FakeResponse({"found": True, "ciphertext": encrypted})

        async def delete(self, url, headers):
            return FakeResponse({"deleted": True})

    client = FakeClient()
    saved = asyncio.run(telegram._durable_memory(
        client, 99, "PUT", [{"role": "user", "content": "savol"}]
    ))
    assert saved == [{"role": "user", "content": "savol"}]
    loaded = asyncio.run(telegram._durable_memory(client, 99, "GET"))
    assert loaded == [{"role": "user", "content": "savol"}]
    assert asyncio.run(telegram._durable_memory(client, 99, "DELETE")) == []


def test_durable_telegram_guard_uses_hashed_chat_key_and_shared_store(monkeypatch):
    import asyncio
    from cryptography.fernet import Fernet

    monkeypatch.setenv("FINZANJIR_MEMORY_URL", "https://runtime.example")
    monkeypatch.setenv("FINZANJIR_MEMORY_SERVICE_TOKEN", "service-test-token")
    monkeypatch.setenv("TELEGRAM_MEMORY_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    monkeypatch.setenv("TELEGRAM_MEMORY_HASH_KEY", "g" * 40)

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"acquired": True, "limited": False}

    class FakeClient:
        async def post(self, url, headers, json):
            assert url.startswith("https://runtime.example/v1/telegram/guard/")
            assert len(url.rsplit("/", 1)[-1]) == 64
            assert "123456789" not in url
            assert headers["Authorization"] == "Bearer service-test-token"
            assert json == {"action": "reserve", "update_id": 314, "count_rate": True}
            return FakeResponse()

    result = asyncio.run(telegram._durable_guard(
        FakeClient(), 123456789, 314, "reserve", count_rate=True
    ))
    assert result == {"acquired": True, "limited": False}


def test_private_channel_invite_is_single_use_and_expires(monkeypatch):
    import asyncio
    import time

    monkeypatch.setenv("TELEGRAM_FILE_CHANNEL_ID", "-1001234567890")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True, "result": {"invite_link": "https://t.me/+singleUseExample"}}

    class FakeClient:
        async def post(self, url, json):
            assert url.endswith("/createChatInviteLink")
            assert json["chat_id"] == -1001234567890
            assert json["member_limit"] == 1
            assert int(time.time()) < json["expire_date"] <= int(time.time()) + 601
            return FakeResponse()

    link = asyncio.run(telegram._create_private_channel_invite(FakeClient(), "test-token"))
    assert link == "https://t.me/+singleUseExample"


def test_kanal_command_sends_one_time_invite_to_requesting_chat(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setenv("TELEGRAM_FILE_CHANNEL_ID", "-1001234567890")
    monkeypatch.setenv("TELEGRAM_FILE_ACCESS_CODE", "test-file-access-code-123")
    sent = []

    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, url, json):
            if url.endswith("/createChatInviteLink"):
                assert json["chat_id"] == -1001234567890
                assert json["member_limit"] == 1
                return FakeResponse({"ok": True, "result": {"invite_link": "https://t.me/+oneUse"}})
            if url.endswith("/sendMessage"):
                sent.append(json)
                return FakeResponse({"ok": True, "result": {}})
            raise AssertionError(f"Unexpected Telegram API endpoint: {url}")

    monkeypatch.setattr(telegram.httpx, "AsyncClient", FakeAsyncClient)
    response = client.post(
        "/api/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "test_webhook_secret_123"},
        json={
            "update_id": 701,
            "message": {
                "chat": {"id": 456, "type": "private"},
                "text": "/kanal test-file-access-code-123",
            },
        },
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert len(sent) == 1
    assert sent[0]["chat_id"] == 456
    assert "https://t.me/+oneUse" in sent[0]["text"]
    assert "faqat bitta akkaunt" in sent[0]["text"]


def test_kanal_command_rejects_wrong_access_code(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setenv("TELEGRAM_FILE_CHANNEL_ID", "-1001234567890")
    monkeypatch.setenv("TELEGRAM_FILE_ACCESS_CODE", "correct-file-access-code-123")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            raise AssertionError("Invite must not be created for a wrong code.")

    class FakeAsyncClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, url, json):
            if url.endswith("/sendMessage"):
                return type("Response", (), {
                    "raise_for_status": lambda self: None,
                    "json": lambda self: {"ok": True, "result": {}},
                })()
            raise AssertionError("Wrong access code must not call createChatInviteLink.")

    import asyncio
    monkeypatch.setattr(telegram.httpx, "AsyncClient", FakeAsyncClient)
    response = client.post(
        "/api/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "test_webhook_secret_123"},
        json={
            "update_id": 702,
            "message": {"chat": {"id": 457, "type": "private"}, "text": "/kanal wrong-code"},
        },
    )

    assert response.status_code == 200


def test_private_channel_invite_fails_closed_without_channel_id(monkeypatch):
    monkeypatch.delenv("TELEGRAM_FILE_CHANNEL_ID", raising=False)

    with pytest.raises(RuntimeError):
        import asyncio
        asyncio.run(telegram._create_private_channel_invite(object(), "test-token"))


def test_telegram_ai_request_uses_grounded_policy(monkeypatch):
    import asyncio

    monkeypatch.setenv("FINZANJIR_PUBLIC_URL", "https://finzanjir.example")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"answer": "Dalilga tayangan javob."}

    class FakeClient:
        async def post(self, url, json):
            assert url == "https://finzanjir.example/api/ai/answer"
            assert json["model_policy"] == "grounded"
            assert json["question"] == "FINZANJIR qanday ishlaydi?"
            return FakeResponse()

    answer = asyncio.run(telegram._ask_finzanjir(
        FakeClient(), "FINZANJIR qanday ishlaydi?", []
    ))
    assert answer == "Dalilga tayangan javob."



def test_durable_memory_read_failure_falls_back_to_bounded_local_history(monkeypatch):
    import asyncio

    _configure(monkeypatch)
    from cryptography.fernet import Fernet
    monkeypatch.setenv("FINZANJIR_MEMORY_URL", "https://runtime.example")
    monkeypatch.setenv("FINZANJIR_MEMORY_SERVICE_TOKEN", "service-test-token")
    monkeypatch.setenv("TELEGRAM_MEMORY_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    monkeypatch.setenv("TELEGRAM_MEMORY_HASH_KEY", "h" * 40)
    telegram._remember_turn(55, "old question", "old answer")

    class OfflineMemoryClient:
        async def get(self, url, headers):
            raise telegram.httpx.ConnectError("memory store offline")

    history, available = asyncio.run(telegram._load_history_or_local(OfflineMemoryClient(), 55))

    assert available is False
    assert history == telegram._conversation_history(55)


def test_durable_memory_write_failure_does_not_discard_local_history(monkeypatch):
    import asyncio

    _configure(monkeypatch)
    from cryptography.fernet import Fernet
    monkeypatch.setenv("FINZANJIR_MEMORY_URL", "https://runtime.example")
    monkeypatch.setenv("FINZANJIR_MEMORY_SERVICE_TOKEN", "service-test-token")
    monkeypatch.setenv("TELEGRAM_MEMORY_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    monkeypatch.setenv("TELEGRAM_MEMORY_HASH_KEY", "h" * 40)
    expected = [
        {"role": "user", "content": "new question"},
        {"role": "assistant", "content": "grounded answer"},
    ]
    telegram._set_conversation_history(56, expected)

    class OfflineMemoryClient:
        async def put(self, url, headers, json):
            raise telegram.httpx.ConnectError("memory store offline")

    saved = asyncio.run(telegram._save_history_if_available(OfflineMemoryClient(), 56, expected))

    assert saved is False
    assert telegram._conversation_history(56) == expected
