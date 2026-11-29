"""Macro execution, special commands, and the macro files in /macros."""

import importlib.util
from pathlib import Path

import pytest
from adafruit_hid.keycode import Keycode

from conftest import FakeNeoKeyManager

MACRO_DIR = Path(__file__).resolve().parent.parent / "macros"
MACRO_FILES = sorted(p for p in MACRO_DIR.glob("*.py") if not p.name.startswith("._"))
SPECIAL_COMMANDS = {
    "increase_brightness",
    "decrease_brightness",
    "increase_screen_brightness",
    "decrease_screen_brightness",
    "normal_mode",
    "night_mode",
    "off_mode",
}


def make_apps(mp, macros):
    return [mp.App({"name": "Test", "macros": macros})]


def run(mp, macropad, sequence, pressed, key_number=0, color=0x123456):
    macros = [(color, "K", sequence)] * 13
    return mp.execute_macro_sequence(
        sequence,
        pressed,
        key_number,
        macropad,
        mp.DisplayManager(0.5, 0.5),
        make_apps(mp, macros),
        0,
    )


class TestExecuteMacroSequence:
    def test_press_highlights_key(self, mp, macropad):
        run(mp, macropad, [Keycode.A], pressed=True, key_number=4)
        assert macropad.pixels[4] == mp.KEY_PRESS_COLOR
        assert macropad.pixels.show_count >= 1

    def test_release_restores_key_color(self, mp, macropad):
        run(mp, macropad, [Keycode.A], pressed=True, key_number=4)
        run(mp, macropad, [Keycode.A], pressed=False, key_number=4, color=0x00FF00)
        assert macropad.pixels[4] == 0x00FF00

    def test_encoder_button_does_not_touch_pixels(self, mp, macropad):
        # key 12 has no LED; must not raise or write a pixel
        run(mp, macropad, [Keycode.A], pressed=True, key_number=12)
        assert list(macropad.pixels) == [0] * 12

    def test_keycodes_pressed_then_released(self, mp, macropad):
        seq = [Keycode.CONTROL, Keycode.C]
        run(mp, macropad, seq, pressed=True)
        assert macropad.keyboard.calls == [
            ("press", Keycode.CONTROL),
            ("press", Keycode.C),
        ]
        macropad.keyboard.calls.clear()
        run(mp, macropad, seq, pressed=False)
        assert macropad.keyboard.calls == [
            ("release", Keycode.CONTROL),
            ("release", Keycode.C),
        ]

    def test_negative_keycode_releases_mid_sequence(self, mp, macropad):
        run(mp, macropad, [Keycode.SHIFT, Keycode.A, -Keycode.SHIFT], pressed=True)
        assert ("release", Keycode.SHIFT) in macropad.keyboard.calls

    def test_string_is_typed(self, mp, macropad):
        run(mp, macropad, ["hello"], pressed=True)
        assert macropad.keyboard_layout.written == ["hello"]

    def test_delay_is_slept(self, mp, macropad, monkeypatch):
        slept = []
        monkeypatch.setattr(mp.time, "sleep", slept.append)
        run(mp, macropad, [Keycode.A, 0.25, Keycode.B], pressed=True)
        assert slept == [0.25]

    def test_consumer_codes_in_nested_list(self, mp, macropad):
        run(mp, macropad, [[0xE9]], pressed=True)
        assert macropad.consumer_control.calls == [("release",), ("press", 0xE9)]

    def test_release_always_releases_consumer_control(self, mp, macropad):
        run(mp, macropad, [[0xE9]], pressed=False)
        assert macropad.consumer_control.calls[-1] == ("release",)


class TestHandleSpecialMacro:
    @pytest.fixture
    def dm(self, mp):
        return mp.DisplayManager(0.5, 0.5)

    def test_led_brightness_up_and_down(self, mp, macropad, dm):
        mp.handle_special_macro({"test_string": "increase_brightness"}, macropad, dm)
        assert dm.led_brightness == pytest.approx(0.6)
        mp.handle_special_macro({"test_string": "decrease_brightness"}, macropad, dm)
        assert dm.led_brightness == pytest.approx(0.5)

    def test_screen_brightness_is_not_led_brightness(self, mp, macropad, dm):
        # Commands are matched with "in"; make sure the screen command
        # doesn't also trigger the LED one.
        mp.handle_special_macro(
            {"test_string": "increase_screen_brightness"}, macropad, dm
        )
        assert dm.screen_brightness == pytest.approx(0.6)
        assert dm.led_brightness == pytest.approx(0.5)

    @pytest.mark.parametrize(
        "command, led",
        [
            ("normal_mode", "NORMAL_LED_BRIGHTNESS"),
            ("night_mode", "NIGHT_LED_BRIGHTNESS"),
            ("off_mode", "OFF_LED_BRIGHTNESS"),
        ],
    )
    def test_preset_modes(self, mp, macropad, dm, command, led):
        neokey = FakeNeoKeyManager()
        mp.handle_special_macro({"test_string": command}, macropad, dm, neokey)
        assert dm.led_brightness == getattr(mp, led)
        assert neokey.brightness_calls == [getattr(mp, led)]

    def test_off_mode_turns_display_off(self, mp, macropad, dm):
        mp.handle_special_macro({"test_string": "off_mode"}, macropad, dm)
        assert macropad.display_sleep is True

    def test_dict_without_test_string_is_ignored(self, mp, macropad, dm):
        mp.handle_special_macro({"buttons": 1}, macropad, dm)
        assert dm.led_brightness == 0.5


def load_macro_file(path):
    spec = importlib.util.spec_from_file_location(f"macro_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_macro_folder_is_not_empty():
    assert MACRO_FILES


@pytest.mark.parametrize("path", MACRO_FILES, ids=lambda p: p.name)
class TestMacroFiles:
    def test_defines_valid_app(self, path):
        app = load_macro_file(path).app
        assert isinstance(app["name"], str) and app["name"]
        assert 1 <= len(app["macros"]) <= 13, "12 keys + optional encoder button"

    def test_each_macro_is_well_formed(self, path):
        for i, macro in enumerate(load_macro_file(path).app["macros"]):
            where = f"{path.name} key {i}"
            assert len(macro) in (3, 4, 5), (
                f"{where}: (color, label, sequence[, icon[, legend]])"
            )
            color, label, sequence = macro[:3]
            for extra in macro[3:]:
                assert extra is None or isinstance(extra, str), where
            assert isinstance(color, int) and 0 <= color <= 0xFFFFFF, where
            assert isinstance(label, str), where
            assert isinstance(sequence, list), where
            for item in sequence:
                assert isinstance(item, (int, float, str, list, dict)), where
                if isinstance(item, list):
                    assert all(isinstance(c, (int, float)) for c in item), where
                if isinstance(item, dict) and "test_string" in item:
                    assert item["test_string"] in SPECIAL_COMMANDS, where

    def test_loads_into_app(self, mp, path):
        app = mp.App(load_macro_file(path).app)
        assert app.name
