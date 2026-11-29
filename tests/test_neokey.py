"""NeoKey 1x4: connection manager and button handling."""

import pytest
from adafruit_hid.consumer_control_code import ConsumerControlCode
from adafruit_hid.keycode import Keycode

from conftest import FakeNeoKeyManager, FakePixels


class FakeNeoKeyDevice:
    """Replaces the NeoKey1x4 driver; records how it was built."""

    fail_connect = False
    instances = []

    def __init__(self, i2c_bus, addr, brightness):
        if FakeNeoKeyDevice.fail_connect:
            raise OSError("no device")
        self.pixels = FakePixels(4, brightness=brightness)
        self.keys = [False] * 4
        self.fail_reads = False
        FakeNeoKeyDevice.instances.append(self)

    def get_keys(self):
        if self.fail_reads:
            raise OSError("read failed")
        return list(self.keys)


@pytest.fixture
def fake_device(mp, monkeypatch):
    FakeNeoKeyDevice.fail_connect = False
    FakeNeoKeyDevice.instances = []
    monkeypatch.setattr(mp, "NeoKey1x4", FakeNeoKeyDevice)
    return FakeNeoKeyDevice


class TestNeoKeyManager:
    def test_connect_scales_brightness_and_sets_color(self, mp, fake_device):
        manager = mp.NeoKeyManager(None, brightness=0.5)
        device = fake_device.instances[0]

        assert manager.is_connected
        assert device.pixels.brightness == pytest.approx(0.5 * mp.NEOKEY_BRIGHTNESS_SCALE)
        assert list(device.pixels) == [mp.NEOKEY_COLOR] * 4
        assert device.pixels.auto_write is False
        assert device.pixels.show_count == 1

    def test_set_brightness_uses_same_scale_as_boot(self, mp, fake_device):
        # Regression: boot used 10% but later updates used the full value
        manager = mp.NeoKeyManager(None, brightness=0.5)
        boot_brightness = fake_device.instances[0].pixels.brightness
        manager.set_brightness(0.5)
        assert fake_device.instances[0].pixels.brightness == pytest.approx(boot_brightness)

    def test_set_brightness_writes_once(self, mp, fake_device):
        manager = mp.NeoKeyManager(None, brightness=0.5)
        manager.set_brightness(0.2)
        assert fake_device.instances[0].pixels.show_count == 2

    def test_reading_keys_does_not_write_leds(self, mp, fake_device):
        manager = mp.NeoKeyManager(None, brightness=0.5)
        for _ in range(100):
            manager.get_keys()
        assert fake_device.instances[0].pixels.show_count == 1

    def test_failed_connect_marks_disconnected(self, mp, fake_device):
        fake_device.fail_connect = True
        manager = mp.NeoKeyManager(None)
        assert not manager.is_connected
        assert manager.get_keys() == [False] * 4

    def test_three_failed_reads_disconnect(self, mp, fake_device):
        manager = mp.NeoKeyManager(None)
        fake_device.instances[0].fail_reads = True
        manager.get_keys()
        manager.get_keys()
        assert manager.is_connected
        manager.get_keys()
        assert not manager.is_connected

    def test_good_read_resets_failure_count(self, mp, fake_device):
        manager = mp.NeoKeyManager(None)
        device = fake_device.instances[0]
        device.fail_reads = True
        manager.get_keys()
        manager.get_keys()
        device.fail_reads = False
        manager.get_keys()
        device.fail_reads = True
        manager.get_keys()
        manager.get_keys()
        assert manager.is_connected

    def test_reconnect_is_rate_limited(self, mp, fake_device, monkeypatch):
        fake_device.fail_connect = True
        now = [1000]
        monkeypatch.setattr(mp.time, "time", lambda: now[0])
        manager = mp.NeoKeyManager(None)

        manager.get_keys()  # first retry
        manager.get_keys()  # too soon
        fake_device.fail_connect = False
        manager.get_keys()  # still too soon
        assert not manager.is_connected

        now[0] += mp.NEOKEY_RECONNECT_INTERVAL
        manager.get_keys()
        assert manager.is_connected

    def test_set_colors_writes_each_key(self, mp, fake_device):
        manager = mp.NeoKeyManager(None)
        manager.set_colors([1, 2, 3, 4])
        device = fake_device.instances[0]
        assert list(device.pixels) == [1, 2, 3, 4]
        assert device.pixels.show_count == 2

    def test_set_colors_skips_write_when_unchanged(self, mp, fake_device):
        manager = mp.NeoKeyManager(None)
        manager.set_colors([mp.NEOKEY_COLOR] * 4)  # same as boot
        assert fake_device.instances[0].pixels.show_count == 1

    def test_reconnect_restores_page_colors(self, mp, fake_device):
        manager = mp.NeoKeyManager(None)
        manager.set_colors([1, 2, 3, 4])
        manager.is_connected = False
        manager._connect()
        assert list(fake_device.instances[-1].pixels) == [1, 2, 3, 4]

    def test_app_switch_sets_neokey_colors(self, mp, macropad, screen, fake_device):
        manager = mp.NeoKeyManager(None)
        app = mp.App({"name": "T", "macros": [], "neokey_colors": [None, 0xFF]})
        app.switch(macropad, screen, neokey_manager=manager)
        assert manager.colors == [mp.NEOKEY_COLOR, 0xFF, mp.NEOKEY_COLOR, mp.NEOKEY_COLOR]

    def test_reconnect_keeps_current_brightness(self, mp, fake_device):
        manager = mp.NeoKeyManager(None, brightness=0.5)
        manager.set_brightness(0.0)  # asleep
        manager.is_connected = False
        manager._connect()
        assert fake_device.instances[-1].pixels.brightness == 0.0


def _press(mp, debouncers, neokey, macropad, index, wake_only=False):
    neokey.keys = [i == index for i in range(4)]
    return mp.handle_neokey_buttons(debouncers, neokey, macropad, wake_only=wake_only)


class TestHandleNeoKeyButtons:
    @pytest.fixture
    def debouncers(self, mp):
        return [mp.Debouncer() for _ in range(4)]

    def test_no_press_sends_nothing(self, mp, macropad, debouncers):
        assert not mp.handle_neokey_buttons(debouncers, FakeNeoKeyManager(), macropad)
        assert macropad.keyboard.calls == []
        assert macropad.consumer_control.calls == []

    def test_esc_releases_only_esc(self, mp, macropad, debouncers):
        # Regression: used release_all(), dropping held MacroPad keys
        assert _press(mp, debouncers, FakeNeoKeyManager(), macropad, 0)
        assert macropad.keyboard.calls == [
            ("press", Keycode.ESCAPE),
            ("release", Keycode.ESCAPE),
        ]

    @pytest.mark.parametrize(
        "index, code",
        [
            (1, ConsumerControlCode.VOLUME_INCREMENT),
            (2, ConsumerControlCode.VOLUME_DECREMENT),
            (3, ConsumerControlCode.PLAY_PAUSE),
        ],
    )
    def test_media_keys(self, mp, macropad, debouncers, index, code):
        _press(mp, debouncers, FakeNeoKeyManager(), macropad, index)
        assert macropad.consumer_control.calls == [("send", code)]

    def test_holding_a_key_sends_once(self, mp, macropad, debouncers):
        neokey = FakeNeoKeyManager()
        _press(mp, debouncers, neokey, macropad, 1)
        assert not _press(mp, debouncers, neokey, macropad, 1)
        assert len(macropad.consumer_control.calls) == 1

    def test_wake_only_detects_press_but_sends_nothing(self, mp, macropad, debouncers):
        assert _press(mp, debouncers, FakeNeoKeyManager(), macropad, 0, wake_only=True)
        assert macropad.keyboard.calls == []
        assert macropad.consumer_control.calls == []

    def test_page_override_replaces_one_button(self, mp, macropad, debouncers):
        mute = [Keycode.LEFT_CONTROL, Keycode.LEFT_SHIFT, Keycode.P]
        app = mp.App({"name": "T", "macros": [], "neokeys": [None, None, None, mute]})
        neokey = FakeNeoKeyManager()

        neokey.keys = [False, False, False, True]
        mp.handle_neokey_buttons(debouncers, neokey, macropad, sequences=app.neokeys)
        assert macropad.keyboard.calls == [
            ("press", Keycode.LEFT_CONTROL),
            ("press", Keycode.LEFT_SHIFT),
            ("press", Keycode.P),
            ("release", Keycode.LEFT_CONTROL),
            ("release", Keycode.LEFT_SHIFT),
            ("release", Keycode.P),
        ]
        assert macropad.consumer_control.calls == []  # no Play/Pause

        neokey.keys = [False, True, False, False]  # untouched button
        mp.handle_neokey_buttons(debouncers, neokey, macropad, sequences=app.neokeys)
        assert macropad.consumer_control.calls == [
            ("send", ConsumerControlCode.VOLUME_INCREMENT)
        ]


class TestAppNeoKeys:
    def test_defaults_without_override(self, mp):
        app = mp.App({"name": "T", "macros": []})
        assert app.neokeys == list(mp.DEFAULT_NEOKEY_SEQUENCES)

    def test_none_keeps_default(self, mp):
        app = mp.App({"name": "T", "macros": [], "neokeys": [None, [Keycode.A]]})
        assert app.neokeys[0] == mp.DEFAULT_NEOKEY_SEQUENCES[0]
        assert app.neokeys[1] == [Keycode.A]
        assert app.neokeys[2:] == list(mp.DEFAULT_NEOKEY_SEQUENCES[2:])

    def test_override_does_not_leak_into_defaults(self, mp):
        mp.App({"name": "T", "macros": [], "neokeys": [[Keycode.A]]})
        assert mp.App({"name": "U", "macros": []}).neokeys[0] == [Keycode.ESCAPE]


class TestTapSequence:
    def test_typed_text_and_delay(self, mp, macropad, monkeypatch):
        slept = []
        monkeypatch.setattr(mp.time, "sleep", slept.append)
        mp.tap_sequence(["gg", 0.1, Keycode.ENTER], macropad)
        assert macropad.keyboard_layout.written == ["gg"]
        assert slept == [0.1]
        assert macropad.keyboard.calls[-1] == ("release", Keycode.ENTER)

    def test_does_not_release_other_keys(self, mp, macropad):
        mp.tap_sequence([Keycode.ESCAPE], macropad)
        assert ("release_all",) not in macropad.keyboard.calls
