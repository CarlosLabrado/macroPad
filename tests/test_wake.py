"""Waking from sleep: WakeGate, encoder handling and DisplayManager."""

import pytest

from conftest import FakeNeoKeyManager


class TestWakeGate:
    def test_press_and_release_act_while_awake(self, mp):
        gate = mp.WakeGate()
        assert gate.should_act(3, pressed=True, is_asleep=False)
        assert gate.should_act(3, pressed=False, is_asleep=False)

    def test_press_while_asleep_only_wakes(self, mp):
        gate = mp.WakeGate()
        assert not gate.should_act(3, pressed=True, is_asleep=True)

    def test_release_of_waking_press_is_ignored(self, mp):
        gate = mp.WakeGate()
        gate.should_act(3, pressed=True, is_asleep=True)
        # Display is awake by the time the key comes back up
        assert not gate.should_act(3, pressed=False, is_asleep=False)

    def test_next_press_after_waking_acts(self, mp):
        gate = mp.WakeGate()
        gate.should_act(3, pressed=True, is_asleep=True)
        gate.should_act(3, pressed=False, is_asleep=False)
        assert gate.should_act(3, pressed=True, is_asleep=False)
        assert gate.should_act(3, pressed=False, is_asleep=False)

    def test_other_keys_are_unaffected(self, mp):
        gate = mp.WakeGate()
        gate.should_act(3, pressed=True, is_asleep=True)
        assert gate.should_act(5, pressed=True, is_asleep=False)
        assert gate.should_act(5, pressed=False, is_asleep=False)

    def test_encoder_button_is_gated_like_keys(self, mp):
        gate = mp.WakeGate()
        assert not gate.should_act(12, pressed=True, is_asleep=True)
        assert not gate.should_act(12, pressed=False, is_asleep=False)

    def test_release_of_key_held_before_sleep_still_acts(self, mp):
        # Key pressed while awake, display slept while held: its release must
        # still run so held keycodes are let go.
        gate = mp.WakeGate()
        gate.should_act(3, pressed=True, is_asleep=False)
        assert gate.should_act(3, pressed=False, is_asleep=True)


class TestEncoderAppIndex:
    @pytest.mark.parametrize(
        "index, delta, expected",
        [(0, 1, 1), (2, 3, 0), (0, -1, 4), (1, -7, 4), (3, 0, 3)],
    )
    def test_steps_and_wraps(self, mp, index, delta, expected):
        assert mp.encoder_app_index(index, delta, 5, is_asleep=False) == expected

    def test_turning_while_asleep_keeps_app(self, mp):
        assert mp.encoder_app_index(2, 3, 5, is_asleep=True) == 2


class TestDisplayManager:
    def test_sleep_turns_everything_off(self, mp, macropad):
        dm = mp.DisplayManager(0.3, 0.6)
        neokey = FakeNeoKeyManager()
        dm.sleep_display(macropad, neokey)

        assert dm.is_asleep
        assert macropad.display_sleep is True
        assert macropad.pixels.brightness == 0.0
        assert neokey.brightness_calls == [0.0]

    def test_wake_restores_brightness(self, mp, macropad):
        dm = mp.DisplayManager(0.3, 0.6)
        neokey = FakeNeoKeyManager()
        dm.sleep_display(macropad, neokey)
        dm.wake_display(macropad, neokey)

        assert not dm.is_asleep
        assert macropad.display_sleep is False
        assert macropad.display.brightness == 0.6
        assert macropad.pixels.brightness == 0.3
        assert neokey.brightness_calls == [0.0, 0.3]

    def test_wake_reconnects_missing_neokey(self, mp, macropad):
        dm = mp.DisplayManager(0.3, 0.6)
        neokey = FakeNeoKeyManager()
        dm.sleep_display(macropad, neokey)
        neokey.is_connected = False
        dm.wake_display(macropad, neokey)
        assert neokey.reconnect_calls == 1

    def test_wake_while_awake_touches_nothing(self, mp, macropad):
        dm = mp.DisplayManager(0.3, 0.6)
        neokey = FakeNeoKeyManager()
        dm.wake_display(macropad, neokey)
        assert neokey.brightness_calls == []
        assert macropad.pixels.show_count == 0

    def test_wake_returns_activity_time(self, mp, macropad, monkeypatch):
        monkeypatch.setattr(mp.time, "time", lambda: 1234)
        dm = mp.DisplayManager(0.3, 0.6)
        assert dm.wake_display(macropad) == 1234

    def test_manage_sleep_waits_for_timeout(self, mp, macropad, monkeypatch):
        dm = mp.DisplayManager(0.3, 0.6)
        monkeypatch.setattr(mp.time, "time", lambda: 1000 + 59)
        dm.manage_sleep(1000, 60, macropad)
        assert not dm.is_asleep

        monkeypatch.setattr(mp.time, "time", lambda: 1000 + 60)
        dm.manage_sleep(1000, 60, macropad)
        assert dm.is_asleep

    @pytest.mark.parametrize("start, delta, expected", [(0.95, 0.1, 1.0), (0.05, -0.1, 0.0)])
    def test_led_brightness_is_clamped(self, mp, macropad, start, delta, expected):
        dm = mp.DisplayManager(start, 0.5)
        assert dm.adjust_led_brightness(delta, macropad) == expected

    @pytest.mark.parametrize("start, delta, expected", [(0.95, 0.1, 1.0), (0.05, -0.1, 0.0)])
    def test_screen_brightness_is_clamped(self, mp, macropad, start, delta, expected):
        dm = mp.DisplayManager(0.5, start)
        assert dm.adjust_screen_brightness(delta, macropad) == expected
