from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
from collections import OrderedDict, deque
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api/telegram", tags=["telegram"])

_TELEGRAM_API = "https://api.telegram.org"
_MAX_MESSAGE_LENGTH = 3900
_MAX_QUESTION_LENGTH = 1200
_MAX_HISTORY_TURNS = 12
_MAX_TRACKED_CHATS = 500
_CHAT_TTL_SECONDS = 24 * 60 * 60
_RATE_WINDOW_SECONDS = 60
_RATE_MAX_MESSAGES = 8
_UPDATE_TTL_SECONDS = 10 * 60
_MAX_TRACKED_UPDATES = 5000

# Process-local safeguards only. These reset on restart and are not a durable
# substitute for Redis/Postgres when the service scales beyond one instance.
_CHAT_STATE: OrderedDict[int | str, dict[str, Any]] = OrderedDict()
_SEEN_UPDATES: OrderedDict[int, float] = OrderedDict()
_PENDING_UPDATES: set[int] = set()
_ACTIVE_MODES: OrderedDict[int, str] = OrderedDict()
_MAX_ACTIVE_MODES = 500
_FINZANJIR_BUTTON = "🛡 FINZANJIR"
_UNIVERSAL_BUTTON = "✨ Universal yordamchi"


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


def _active_mode(chat_id: int) -> str:
    """Return the selected bot section; existing users stay in FINZANJIR by default."""
    return _ACTIVE_MODES.get(chat_id, "finzanjir")


def _set_active_mode(chat_id: int, mode: str) -> None:
    if mode not in {"finzanjir", "universal"}:
        raise ValueError("Unsupported Telegram bot mode.")
    _ACTIVE_MODES[chat_id] = mode
    _ACTIVE_MODES.move_to_end(chat_id)
    while len(_ACTIVE_MODES) > _MAX_ACTIVE_MODES:
        _ACTIVE_MODES.popitem(last=False)


def _mode_memory_key(chat_id: int, mode: str) -> str:
    return f"{chat_id}:{mode}"

def _mode_preference_key(chat_id: int) -> str:
    # Keep the selected section separate from both conversation histories.
    return f"telegram-mode:{chat_id}"


async def _load_active_mode(client: httpx.AsyncClient, chat_id: int) -> str:
    if chat_id in _ACTIVE_MODES:
        return _active_mode(chat_id)
    try:
        stored = await _durable_memory(client, _mode_preference_key(chat_id), "GET")
        if stored and stored[-1].get("content") == "telegram-mode:universal":
            _set_active_mode(chat_id, "universal")
            return "universal"
    except (httpx.HTTPError, RuntimeError, ValueError):
        # A preference-store outage must not block normal bot use.
        pass
    _set_active_mode(chat_id, "finzanjir")
    return "finzanjir"


async def _save_active_mode(
    client: httpx.AsyncClient, chat_id: int, mode: str
) -> bool:
    _set_active_mode(chat_id, mode)
    key = _mode_preference_key(chat_id)
    if _memory_config() is None:
        _remember_turn(key, "mode", f"telegram-mode:{mode}")
        return False
    await _durable_memory(
        client,
        key,
        "PUT",
        [{"role": "assistant", "content": f"telegram-mode:{mode}"}],
    )
    return True


def _legacy_memory_key(chat_id: int, mode: str) -> int | None:
    # Before two-section mode, FINZANJIR history was stored under the raw chat ID.
    return chat_id if mode == "finzanjir" else None


def _main_menu_markup() -> dict[str, Any]:
    return {
        "keyboard": [
            [{"text": _FINZANJIR_BUTTON}, {"text": _UNIVERSAL_BUTTON}],
            [{"text": "ℹ️ Yordam"}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def _command_name(text: str) -> str:
    first = text.strip().split(maxsplit=1)
    return first[0].split("@", 1)[0].lower() if first else ""


def _command_reply(text: str) -> str | None:
    command = _command_name(text)
    replies = {
        "/start": (
            "Assalomu alaykum! Men FINZANJIR AI yordamchisiman.\n\n"
            "Loyiha, moliyaviy xavfsizlik, xavf signallari va shubhali holatlarni "
            "tushunishga yordam beraman. Savolingizni oddiy matnda yuboring.\n\n"
            "Quyidagi menyudan FINZANJIR yoki Universal yordamchi bo‘limini tanlang.\n\n"
            "Eslatma: FINZANJIR hozircha tajriba prototipi. U banklar yoki "
            "moliyaviy hisobvaraqlarga ulanmagan va bank qarorini qabul qilmaydi."
        ),
        "/menu": "Kerakli bo‘limni tanlang: FINZANJIR yoki Universal yordamchi.",
        "/help": (
            "Savolingizni yozing — FINZANJIR AI mavjud bilimlar asosida javob beradi.\n"
            "/about — loyiha haqida\n/project — imkoniyatlar va cheklovlar\n"
            "/signals — xavf signallari tamoyili\n/status — xizmat holati\n"
            "/reset — joriy bo‘lim suhbat xotirasini tozalash\n/privacy — ma’lumotlar haqida\n"
            "/menu — bo‘limlar menyusi\n/finzanjir — FINZANJIR bo‘limi\n"
            "/yordamchi — Universal yordamchi bo‘limi\n"
            "/kanal <kod> — shaxsiy fayl kanaliga bir martalik kirish havolasi"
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
            "Telegram webhook va javob yuborish qatlami ishlayotgan bo‘lsa, bot "
            "xabarlarni qabul qila oladi. AI javoblari FINZANJIR API va mavjud "
            "bilim manbalariga bog‘liq. Bu bank tizimlariga ulanish borligini "
            "anglatmaydi."
        ),
        "/privacy": (
            "Maxfiylik eslatmasi: bot yuborgan savolingizni FINZANJIR AI API "
            "ga javob tayyorlash uchun uzatadi. Suhbat konteksti hozircha "
            "xavfsiz sozlangan bo‘lsa shifrlangan holda 24 soatgacha saqlanadi; "
            "aks holda faqat server xotirasida turadi. Karta raqami, parol, SMS-kod yoki boshqa maxfiy "
            "ma’lumotlarni yubormang."
        ),
    }
    return replies.get(command)


def _chat_state(chat_id: int | str) -> dict[str, Any]:
    now = time.monotonic()
    state = _CHAT_STATE.get(chat_id)
    if state is None or now - state["touched"] > _CHAT_TTL_SECONDS:
        state = {"history": [], "requests": deque(), "touched": now}
        _CHAT_STATE[chat_id] = state
    state["touched"] = now
    _CHAT_STATE.move_to_end(chat_id)
    while len(_CHAT_STATE) > _MAX_TRACKED_CHATS:
        _CHAT_STATE.popitem(last=False)
    return state


def _memory_config() -> tuple[str, str, Fernet, str] | None:
    base_url = os.getenv("FINZANJIR_MEMORY_URL", "").strip().rstrip("/")
    service_token = os.getenv("FINZANJIR_MEMORY_SERVICE_TOKEN", "").strip()
    encryption_key = os.getenv("TELEGRAM_MEMORY_ENCRYPTION_KEY", "").strip()
    hash_key = os.getenv("TELEGRAM_MEMORY_HASH_KEY", "").strip()
    configured = (base_url, service_token, encryption_key, hash_key)
    if not any(configured):
        return None
    if not all(configured) or not base_url.startswith("https://") or len(hash_key) < 32:
        raise RuntimeError("Telegram durable memory configuration is incomplete.")
    try:
        cipher = Fernet(encryption_key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("Telegram memory encryption key is invalid.") from exc
    return base_url, service_token, cipher, hash_key


def _memory_chat_key(chat_id: int | str, hash_key: str) -> str:
    return hmac.new(hash_key.encode(), str(chat_id).encode(), hashlib.sha256).hexdigest()


def _validate_history(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        raise ValueError("Invalid Telegram memory payload.")
    cleaned: list[dict[str, str]] = []
    for item in value[-(_MAX_HISTORY_TURNS * 2):]:
        if not isinstance(item, dict) or item.get("role") not in {"user", "assistant"}:
            raise ValueError("Invalid Telegram memory item.")
        content = item.get("content")
        if not isinstance(content, str):
            raise ValueError("Invalid Telegram memory content.")
        cleaned.append({"role": item["role"], "content": content[:_MAX_QUESTION_LENGTH]})
    return cleaned


async def _durable_memory(
    client: httpx.AsyncClient, chat_id: int | str, method: str, history: list[dict[str, str]] | None = None
) -> list[dict[str, str]]:
    config = _memory_config()
    if config is None:
        return _conversation_history(chat_id)
    base_url, service_token, cipher, hash_key = config
    key = _memory_chat_key(chat_id, hash_key)
    headers = {"Authorization": "Bearer " + service_token}
    url = base_url + "/v1/telegram/chats/" + key
    if method == "GET":
        response = await client.get(url, headers=headers)
        response.raise_for_status()
        payload = response.json()
        if not payload.get("found"):
            return []
        try:
            plaintext = cipher.decrypt(payload["ciphertext"].encode("ascii"))
            return _validate_history(json.loads(plaintext.decode("utf-8")))
        except (KeyError, TypeError, ValueError, UnicodeEncodeError, InvalidToken) as exc:
            raise RuntimeError("Stored Telegram memory could not be authenticated.") from exc
    if method == "PUT":
        safe_history = _validate_history(history or [])
        encrypted = cipher.encrypt(json.dumps(safe_history, ensure_ascii=False).encode("utf-8")).decode("ascii")
        response = await client.put(url, headers=headers, json={"ciphertext": encrypted})
        response.raise_for_status()
        return safe_history
    if method == "DELETE":
        response = await client.delete(url, headers=headers)
        response.raise_for_status()
        return []
    raise ValueError("Unsupported Telegram memory operation.")

async def _durable_guard(
    client: httpx.AsyncClient,
    chat_id: int,
    update_id: int,
    action: str,
    *,
    count_rate: bool = False,
) -> dict[str, Any] | None:
    config = _memory_config()
    if config is None:
        return None
    base_url, service_token, _cipher, hash_key = config
    key = _memory_chat_key(chat_id, hash_key)
    response = await client.post(
        f"{base_url}/v1/telegram/guard/{key}",
        headers={"Authorization": "Bearer " + service_token},
        json={"action": action, "update_id": update_id, "count_rate": count_rate},
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError("Invalid Telegram guard response.")
    return payload


def _conversation_history(chat_id: int | str) -> list[dict[str, str]]:
    return list(_chat_state(chat_id)["history"])


def _remember_turn(chat_id: int | str, question: str, answer: str) -> None:
    state = _chat_state(chat_id)
    history = state["history"]
    history.extend(
        [
            {"role": "user", "content": question[:_MAX_QUESTION_LENGTH]},
            {"role": "assistant", "content": answer[:_MAX_QUESTION_LENGTH]},
        ]
    )
    del history[:-(_MAX_HISTORY_TURNS * 2)]


def _clear_conversation(chat_id: int | str) -> None:
    _chat_state(chat_id)["history"] = []


def _rate_limited(chat_id: int) -> bool:
    state = _chat_state(chat_id)
    now = time.monotonic()
    requests = state["requests"]
    while requests and now - requests[0] >= _RATE_WINDOW_SECONDS:
        requests.popleft()
    if len(requests) >= _RATE_MAX_MESSAGES:
        return True
    requests.append(now)
    return False


def _reserve_update(update_id: Any) -> bool:
    if not isinstance(update_id, int):
        return True
    now = time.monotonic()
    while _SEEN_UPDATES:
        first_id, first_seen = next(iter(_SEEN_UPDATES.items()))
        if now - first_seen <= _UPDATE_TTL_SECONDS:
            break
        _SEEN_UPDATES.pop(first_id, None)
    if update_id in _SEEN_UPDATES or update_id in _PENDING_UPDATES:
        return False
    _PENDING_UPDATES.add(update_id)
    return True


def _finish_update(update_id: Any, *, success: bool) -> None:
    if not isinstance(update_id, int):
        return
    _PENDING_UPDATES.discard(update_id)
    if success:
        _SEEN_UPDATES[update_id] = time.monotonic()
        _SEEN_UPDATES.move_to_end(update_id)
        while len(_SEEN_UPDATES) > _MAX_TRACKED_UPDATES:
            _SEEN_UPDATES.popitem(last=False)


def _split_message(text: str) -> list[str]:
    remaining = text.strip()
    chunks: list[str] = []
    while len(remaining) > _MAX_MESSAGE_LENGTH:
        cut = remaining.rfind("\n", 0, _MAX_MESSAGE_LENGTH + 1)
        if cut < _MAX_MESSAGE_LENGTH // 2:
            cut = remaining.rfind(" ", 0, _MAX_MESSAGE_LENGTH + 1)
        if cut < 1:
            cut = _MAX_MESSAGE_LENGTH
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks or [""]


async def _send_message(
    client: httpx.AsyncClient,
    token: str,
    chat_id: int,
    text: str,
    *,
    reply_markup: dict[str, Any] | None = None,
) -> None:
    url = f"{_TELEGRAM_API}/bot{token}/sendMessage"
    for index, chunk in enumerate(_split_message(text)):
        payload: dict[str, Any] = {"chat_id": chat_id, "text": chunk}
        if index == 0 and reply_markup is not None:
            payload["reply_markup"] = reply_markup
        response = await client.post(url, json=payload)
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise httpx.HTTPError("Telegram sendMessage returned an unsuccessful response.")


async def _create_private_channel_invite(client: httpx.AsyncClient, token: str) -> str:
    raw_channel_id = os.getenv("TELEGRAM_FILE_CHANNEL_ID", "").strip()
    if not raw_channel_id:
        raise RuntimeError("TELEGRAM_FILE_CHANNEL_ID is not configured.")
    try:
        channel_id = int(raw_channel_id)
    except ValueError as exc:
        raise RuntimeError("TELEGRAM_FILE_CHANNEL_ID must be a numeric Telegram chat ID.") from exc
    if channel_id >= 0:
        raise RuntimeError("TELEGRAM_FILE_CHANNEL_ID must be a private channel chat ID (negative number).")

    response = await client.post(
        f"{_TELEGRAM_API}/bot{token}/createChatInviteLink",
        json={
            "chat_id": channel_id,
            "expire_date": int(time.time()) + 600,
            "member_limit": 1,
        },
    )
    response.raise_for_status()
    payload = response.json()
    result = payload.get("result") if isinstance(payload, dict) else None
    invite_link = result.get("invite_link") if isinstance(result, dict) else None
    if not payload.get("ok") or not isinstance(invite_link, str) or not invite_link.startswith("https://t.me/"):
        description = payload.get("description", "Telegram did not return an invite link.")
        raise httpx.HTTPError(str(description))
    return invite_link


async def _ask_finzanjir(
    client: httpx.AsyncClient,
    question: str,
    conversation_history: list[dict[str, str]],
    *,
    model_policy: str = "grounded",
) -> str:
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
            "question": question[:_MAX_QUESTION_LENGTH],
            "runtime_refs": [],
            "conversation_history": conversation_history[-(_MAX_HISTORY_TURNS * 2):],
            "model_policy": model_policy,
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

    if not isinstance(update, dict):
        return JSONResponse({"ok": True, "ignored": True})
    update_id = update.get("update_id")
    if not _reserve_update(update_id):
        return JSONResponse({"ok": True, "duplicate": True})

    success = False
    try:
        message = update.get("message")
        if not isinstance(message, dict):
            success = True
            return JSONResponse({"ok": True, "ignored": True})

        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        text = message.get("text")
        if not isinstance(chat_id, int) or not isinstance(text, str) or not text.strip():
            success = True
            return JSONResponse({"ok": True, "ignored": True})
        # Do not collect or expose conversational context in group chats.
        if chat.get("type") != "private":
            success = True
            return JSONResponse({"ok": True, "ignored": True})

        question = text.strip()[:_MAX_QUESTION_LENGTH]
        command = _command_name(question)
        reply = _command_reply(question)
        durable_guard_reserved = False
        selected_mode = _active_mode(chat_id)
        menu_requested = command in {"/start", "/menu"}

        try:
            timeout = httpx.Timeout(25.0, connect=8.0)
            async with httpx.AsyncClient(timeout=timeout) as client:
                selected_mode = await _load_active_mode(client, chat_id)
                try:
                    guard_result = (
                        await _durable_guard(
                            client, chat_id, update_id, "reserve", count_rate=(reply is None and command not in {"/reset", "/finzanjir", "/yordamchi"} and question not in {_FINZANJIR_BUTTON, _UNIVERSAL_BUTTON, "ℹ️ Yordam"})
                        )
                        if isinstance(update_id, int)
                        else None
                    )
                    if guard_result and guard_result.get("duplicate"):
                        success = True
                        return JSONResponse({"ok": True, "duplicate": True})
                    if guard_result and guard_result.get("pending"):
                        raise HTTPException(
                            status_code=503,
                            detail="Telegram update is already being processed; retry later.",
                        )
                    durable_guard_reserved = bool(guard_result and guard_result.get("acquired"))
                    rate_limited = (
                        bool(guard_result.get("limited"))
                        if guard_result is not None
                        else (reply is None and command not in {"/reset", "/finzanjir", "/yordamchi"} and question not in {_FINZANJIR_BUTTON, _UNIVERSAL_BUTTON, "ℹ️ Yordam"} and _rate_limited(chat_id))
                    )

                    if question == _FINZANJIR_BUTTON or command == "/finzanjir":
                        try:
                            await _save_active_mode(client, chat_id, "finzanjir")
                        except (httpx.HTTPError, RuntimeError, ValueError):
                            _set_active_mode(chat_id, "finzanjir")
                        selected_mode = "finzanjir"
                        reply = (
                            "🛡 FINZANJIR bo‘limi tanlandi.\n\n"
                            "Loyiha, moliyaviy xavfsizlik, xavf signallari va FINZANJIR hujjatlari haqida savol bering."
                        )
                    elif question == _UNIVERSAL_BUTTON or command == "/yordamchi":
                        try:
                            await _save_active_mode(client, chat_id, "universal")
                        except (httpx.HTTPError, RuntimeError, ValueError):
                            _set_active_mode(chat_id, "universal")
                        selected_mode = "universal"
                        reply = (
                            "✨ Universal yordamchi bo‘limi tanlandi.\n\n"
                            "Umumiy savollar, tarjima, matn yozish, tushuntirish va bilim izlash uchun savolingizni yuboring.\n"
                            "Hozircha fayl tahlili, eslatmalar va boshqa tashqi xizmatlar keyingi bosqichlarda qo‘shiladi."
                        )
                    elif question == "ℹ️ Yordam":
                        reply = _command_reply("/help")
                        menu_requested = True
                    elif command == "/kanal":
                        expected_code = os.getenv("TELEGRAM_FILE_ACCESS_CODE", "").strip()
                        command_parts = question.split(maxsplit=1)
                        provided_code = command_parts[1].strip() if len(command_parts) == 2 else ""
                        if len(expected_code) < 16:
                            reply = (
                                "Fayl ombori hali xavfsiz sozlanmagan. Render’da "
                                "TELEGRAM_FILE_ACCESS_CODE uchun kamida 16 belgili maxfiy kod o‘rnating."
                            )
                        elif not provided_code or not hmac.compare_digest(provided_code, expected_code):
                            reply = "Kirish kodi noto‘g‘ri. Havola olish uchun /kanal <maxfiy_kod> yuboring."
                        else:
                            try:
                                invite_link = await _create_private_channel_invite(client, token)
                                reply = (
                                    "Yopiq fayl kanalingizga kirish havolasi:\n"
                                    f"{invite_link}\n\n"
                                    "Havola 10 daqiqadan keyin tugaydi va faqat bitta akkaunt uchun ishlaydi. "
                                    "Uni boshqa telefoningizda oching. Havolani boshqalarga yubormang."
                                )
                            except (httpx.HTTPError, RuntimeError, ValueError):
                                reply = (
                                    "Kanal havolasini yaratib bo‘lmadi. Render sozlamalarida TELEGRAM_FILE_CHANNEL_ID "
                                    "qiymatini tekshiring va botni yopiq kanalga administrator qilib, "
                                    "taklif havolalarini boshqarish huquqini bering."
                                )
                    elif command == "/reset":
                        mode_memory_key = _mode_memory_key(chat_id, selected_mode)
                        _clear_conversation(mode_memory_key)
                        try:
                            await _durable_memory(client, mode_memory_key, "DELETE")
                            legacy_key = _legacy_memory_key(chat_id, selected_mode)
                            if legacy_key is not None:
                                _clear_conversation(legacy_key)
                                await _durable_memory(client, legacy_key, "DELETE")
                        except (httpx.HTTPError, RuntimeError, ValueError):
                            reply = "Xotirani tozalashning serverdagi qismi bajarilmadi. Iltimos, qayta urinib ko‘ring."
                        else:
                            reply = "Suhbat xotirasi tozalandi. Yangi savolingizni yuborishingiz mumkin."
                    elif reply is None and rate_limited:
                        reply = "Xabarlar juda tez yuborildi. Iltimos, bir daqiqa kutib, qayta urinib ko‘ring."
                    elif reply is None:
                        try:
                            mode_memory_key = _mode_memory_key(chat_id, selected_mode)
                            history = await _durable_memory(client, mode_memory_key, "GET")
                            if not history:
                                legacy_key = _legacy_memory_key(chat_id, selected_mode)
                                if legacy_key is not None:
                                    history = await _durable_memory(client, legacy_key, "GET")
                            reply = await _ask_finzanjir(
                                client,
                                question,
                                history,
                                model_policy="auto" if selected_mode == "universal" else "grounded",
                            )
                        except (httpx.HTTPError, RuntimeError, ValueError):
                            service_name = "Universal yordamchi" if selected_mode == "universal" else "FINZANJIR AI"
                            reply = (
                                f"{service_name} xizmatiga hozir ulanib bo‘lmadi. "
                                "Iltimos, birozdan keyin qayta urinib ko‘ring."
                            )
                        else:
                            updated_history = history + [
                                {"role": "user", "content": question[:_MAX_QUESTION_LENGTH]},
                                {"role": "assistant", "content": reply[:_MAX_QUESTION_LENGTH]},
                            ]
                            _remember_turn(mode_memory_key, question, reply)
                            try:
                                await _durable_memory(client, mode_memory_key, "PUT", updated_history)
                            except (httpx.HTTPError, RuntimeError, ValueError):
                                reply = "Javob tayyorlandi, ammo suhbat xotirasini xavfsiz saqlashda muammo yuz berdi. Maxfiy ma’lumot yubormang."
                    await _send_message(
                        client,
                        token,
                        chat_id,
                        reply,
                        reply_markup=_main_menu_markup() if menu_requested else None,
                    )
                    if durable_guard_reserved:
                        await _durable_guard(client, chat_id, update_id, "complete")
                finally:
                    if durable_guard_reserved and not success:
                        try:
                            await _durable_guard(client, chat_id, update_id, "release")
                        except (httpx.HTTPError, RuntimeError, ValueError):
                            pass
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail="Telegram message delivery failed.") from exc

        success = True
        return JSONResponse({"ok": True})
    finally:
        _finish_update(update_id, success=success)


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

        # Keep the Telegram command picker aligned with the commands the webhook handles.
        commands_response = await client.post(
            f"{_TELEGRAM_API}/bot{token}/setMyCommands",
            json={
                "commands": [
                    {"command": "start", "description": "Botni ishga tushirish"},
                    {"command": "menu", "description": "Bo‘limlar menyusi"},
                    {"command": "finzanjir", "description": "FINZANJIR bo‘limi"},
                    {"command": "yordamchi", "description": "Universal yordamchi"},
                    {"command": "help", "description": "Yordam va qo‘llanma"},
                    {"command": "about", "description": "FINZANJIR haqida"},
                    {"command": "project", "description": "Loyiha imkoniyatlari"},
                    {"command": "signals", "description": "Xavf signallari haqida"},
                    {"command": "status", "description": "Tizim holati"},
                    {"command": "privacy", "description": "Maxfiylik haqida"},
                    {"command": "kanal", "description": "Yopiq fayl kanaliga bir martalik havola"},
                    {"command": "reset", "description": "Suhbat xotirasini tozalash"},
                ]
            },
        )
        commands_response.raise_for_status()
        commands_payload = commands_response.json()

    return JSONResponse({
        "ok": True,
        "webhook_url": f"{base_url}/api/telegram/webhook",
        "commands_configured": bool(commands_payload.get("ok")),
    })
