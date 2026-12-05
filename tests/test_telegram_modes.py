import asyncio

import finzanjir_api.telegram as telegram


def test_mode_defaults_to_finzanjir_and_can_switch():
    telegram._ACTIVE_MODES.clear()

    assert telegram._active_mode(101) == "finzanjir"

    telegram._set_active_mode(101, "universal")
    assert telegram._active_mode(101) == "universal"

    telegram._set_active_mode(101, "finzanjir")
    assert telegram._active_mode(101) == "finzanjir"


def test_modes_keep_conversation_histories_separate():
    telegram._CHAT_STATE.clear()

    finzanjir_key = telegram._mode_memory_key(202, "finzanjir")
    universal_key = telegram._mode_memory_key(202, "universal")

    telegram._remember_turn(finzanjir_key, "FINZANJIR savoli", "FINZANJIR javobi")
    telegram._remember_turn(universal_key, "Umumiy savol", "Umumiy javob")

    assert telegram._conversation_history(finzanjir_key)[0]["content"] == "FINZANJIR savoli"
    assert telegram._conversation_history(universal_key)[0]["content"] == "Umumiy savol"
    assert finzanjir_key != universal_key


def test_main_menu_has_two_separate_sections():
    markup = telegram._main_menu_markup()

    labels = [button["text"] for row in markup["keyboard"] for button in row]
    assert telegram._FINZANJIR_BUTTON in labels
    assert telegram._UNIVERSAL_BUTTON in labels
    assert markup["resize_keyboard"] is True


def test_active_mode_rejects_unknown_values():
    try:
        telegram._set_active_mode(303, "unknown")
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:
        raise AssertionError("Unknown mode must be rejected.")


def test_finzanjir_mode_can_fall_back_to_legacy_history_key():
    assert telegram._legacy_memory_key(404, "finzanjir") == 404
    assert telegram._legacy_memory_key(404, "universal") is None



def test_selected_mode_is_restored_from_encrypted_memory(monkeypatch):
    telegram._ACTIVE_MODES.clear()
    stored = {}

    async def fake_memory(_client, key, method, history=None):
        if method == "GET":
            return stored.get(key, [])
        if method == "PUT":
            stored[key] = history or []
            return stored[key]
        raise AssertionError("Unexpected memory operation")

    monkeypatch.setattr(telegram, "_memory_config", lambda: ("https://memory.example", "token", object(), "h" * 32))
    monkeypatch.setattr(telegram, "_durable_memory", fake_memory)

    async def scenario():
        await telegram._save_active_mode(object(), 505, "universal")
        telegram._ACTIVE_MODES.clear()
        return await telegram._load_active_mode(object(), 505)

    assert asyncio.run(scenario()) == "universal"
    assert stored[telegram._mode_preference_key(505)][0]["content"] == "telegram-mode:universal"


def test_mode_preference_key_is_separate_from_chat_histories():
    assert telegram._mode_preference_key(606) != telegram._mode_memory_key(606, "finzanjir")
    assert telegram._mode_preference_key(606) != telegram._mode_memory_key(606, "universal")
