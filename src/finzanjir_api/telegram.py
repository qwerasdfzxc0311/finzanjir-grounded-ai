from __future__ import annotations

import hmac
import os
import re
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api/telegram", tags=["telegram"])

_TELEGRAM_API = "https://api.telegram.org"
_MAX_MESSAGE_LENGTH = 3900


def _credentials() -> tuple[str, str, str]:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    webhook_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    setup_secret = os.getenv("TELEGRAM_SETUP_SECRET", "").strip()
    if not token or not webhook_secret or not setup_secret:
        raise HTTPException(
            status_code=503,
            detail="Telegram integration is not configured.",
        )
    for name, value in (
        ("TELEGRAM_WEBHOOK_SECRET", webhook_secret),
        ("TELEGRAM_SETUP_SECRET", setup_secret),
    ):
        if len(value) > 256 or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise HTTPException(
                status_code=503,
                detail=f"{name} has an invalid format.",
            )
    if hmac.compare_digest(webhook_secret, setup_secret):
        raise HTTPException(
            status_code=503,
            detail="Webhook and setup secrets must be different.",
        )
    return token, webhook_secret, setup_secret


def _check_secret(provided: str | None, expected: str) -> None:
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=403, detail="Invalid webhook secret.")


def _command_reply(text: str) -> str | None:
    command = text.strip().split(maxsplit=1)[0].split("@", 1)[0].lower()
    replies = {
        "/start": (
            "Assalomu alaykum! Men FINZANJIR AI yordamchisiman.\n\n"
            "Loyiha, moliyaviy xavfsizlik, xavf signallari va shubhali holatlarni "
            "tushunishga yordam beraman. Savolingizni oddiy matnda yuboring.\n\n"
            "Eslatma: FINZANJIR hozircha tajriba prototipi. U banklar yoki "
            "moliyaviy hisobvaraqlarga ulanmagan va bank qarorini qabul qilmaydi."
        ),
        "/help": (
            "Savolingizni yozing — FINZANJIR AI mavjud bilimlar asosida javob beradi.\n"
            "/about — loyiha haqida\n/project — imkoniyatlar va cheklovlar\n"
            "/signals — xavf signallari tamoyili\n/status — xizmat holati"
        ),
        "/about": (
            "FINZANJIR — moliyaviy xavfsizlik va xatarlarni tahlil qilishga "
            "yordam beruvchi AI prototipi. U bank o‘rnini bosmaydi."
        ),
        "/project": (
            "FINZANJIR banklar o‘rnini bosish uchun emas, balki qonuniy asosda "
            "xavf signallarini birgalikda tahlil qilish, holatlarni tekshirish "
            "va noto‘g‘ri ijobiy signallarni kamaytirishga yordam berish g‘oyasidir.\n\n"
            "Hozirgi versiya prototip: real bank integratsiyasi yo‘q."
        ),
        "/signals": (
            "Xavf signali — tekshirishga sabab bo‘lishi mumkin, ammo ayb yoki "
            "firibgarlik isboti emas. Bitta signal asosida fuqaroni aybdor deb "
            "bo‘lmaydi; qarorlar vakolatli inson va tashkilotlar tomonidan "
            "qonuniy tartibda ko‘rib chiqilishi kerak."
        ),
        "/status": (
            "Telegram bilan aloqa qatlami sozlangan bo‘lsa, bot ishlaydi. "
            "FINZANJIR AI va uning bilim manbalari mavjud konfiguratsiyaga bog‘liq. "
            "Bu javob bank tizimlariga ulanish borligini anglatmaydi."
        ),
    }
    return replies.get(command)


async def _send_message(client: httpx.AsyncClient, token: str, chat_id: int, text: str) -> None:
    url = f"{_TELEGRAM_API}/bot{token}/sendMessage"
    response = await client.post(
        url,
        json={"chat_id": chat_id, "text": text[:_MAX_MESSAGE_LENGTH]},
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise httpx.HTTPError("Telegram sendMessage returned an unsuccessful response.")


async def _ask_finzanjir(client: httpx.AsyncClient, question: str) -> str:
    base_url = (
        os.getenv("FINZANJIR_PUBLIC_URL")
        or os.getenv("RENDER_EXTERNAL_URL")
        or ""
    ).strip().rstrip("/")
    if not base_url:
        raise RuntimeError("FINZANJIR_PUBLIC_URL is not configured.")
    response = await client.post(
        f"{base_url}/api/ai/answer",
        json={
            "question": question[:1200],
            "runtime_refs": [],
            "conversation_history": [],
            "model_policy": "auto",
        },
    )
    response.raise_for_status()
    payload: dict[str, Any] = response.json()
    answer = payload.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        return (
            "Hozircha ishonchli javob tayyorlay olmadim. Savolni boshqacha "
            "ifodalab, birozdan keyin qayta urinib ko‘ring."
        )
    return answer.strip()


@router.post("/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> JSONResponse:
    token, webhook_secret, _ = _credentials()
    _check_secret(x_telegram_bot_api_secret_token, webhook_secret)

    try:
        update = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid Telegram update.") from exc

    message = update.get("message") if isinstance(update, dict) else None
    if not isinstance(message, dict):
        return JSONResponse({"ok": True, "ignored": True})

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = message.get("text")
    if not isinstance(chat_id, int) or not isinstance(text, str) or not text.strip():
        return JSONResponse({"ok": True, "ignored": True})

    reply = _command_reply(text)
    try:
        timeout = httpx.Timeout(25.0, connect=8.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            if reply is None:
                try:
                    reply = await _ask_finzanjir(client, text)
                except (httpx.HTTPError, RuntimeError, ValueError):
                    reply = (
                        "FINZANJIR AI xizmatiga hozir ulanib bo‘lmadi. "
                        "Iltimos, birozdan keyin qayta urinib ko‘ring."
                    )
            await _send_message(client, token, chat_id, reply)
    except httpx.HTTPError as exc:
        # Do not return credentials, request URLs, or provider payloads to Telegram.
        raise HTTPException(status_code=502, detail="Telegram message delivery failed.") from exc

    return JSONResponse({"ok": True})


@router.post("/register")
async def register_telegram_webhook(
    x_finzanjir_setup_secret: str | None = Header(default=None),
) -> JSONResponse:
    token, webhook_secret, setup_secret = _credentials()
    _check_secret(x_finzanjir_setup_secret, setup_secret)

    base_url = (
        os.getenv("FINZANJIR_PUBLIC_URL")
        or os.getenv("RENDER_EXTERNAL_URL")
        or ""
    ).strip().rstrip("/")
    if not base_url.startswith("https://"):
        raise HTTPException(
            status_code=503,
            detail="Set FINZANJIR_PUBLIC_URL to the public HTTPS API URL.",
        )

    timeout = httpx.Timeout(20.0, connect=8.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            f"{_TELEGRAM_API}/bot{token}/setWebhook",
            json={
                "url": f"{base_url}/api/telegram/webhook",
                "secret_token": webhook_secret,
                "allowed_updates": ["message"],
                "drop_pending_updates": False,
            },
        )
        response.raise_for_status()
        payload = response.json()

    if not payload.get("ok"):
        raise HTTPException(status_code=502, detail="Telegram rejected webhook registration.")
    return JSONResponse({"ok": True, "webhook_url": f"{base_url}/api/telegram/webhook"})
