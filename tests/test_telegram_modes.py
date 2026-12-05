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
