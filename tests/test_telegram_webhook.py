import pytest
from fastapi.testclient import TestClient

from finzanjir_api.app import app


client = TestClient(app)


def _configure(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token-not-real")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "test_webhook_secret_123")
    monkeypatch.setenv("TELEGRAM_SETUP_SECRET", "test_setup_secret_456")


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
            self.request_url = None
            self.request_json = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, url, json):
            self.request_url = url
            self.request_json = json
            assert json["secret_token"] == "test_webhook_secret_123"
            assert json["url"] == "https://finzanjir.example/api/telegram/webhook"
            return FakeResponse()

    import finzanjir_api.telegram as telegram

    monkeypatch.setattr(telegram.httpx, "AsyncClient", FakeAsyncClient)

    response = client.post(
        "/api/telegram/register",
        headers={"X-Finzanjir-Setup-Secret": "test_setup_secret_456"},
    )

    assert response.status_code == 200
    assert response.json()["ok"] is True
