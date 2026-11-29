"""Test setup: stub out CircuitPython hardware modules so code.py imports on a PC.

adafruit_hid comes from the real PyPI package (a dev dependency), so macro
files are checked against the real Keycode / ConsumerControlCode values.
"""

import importlib.util
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _stub(name, **attrs):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


class _Anything:
    """Accepts any constructor args; stands in for display/IO classes."""

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs


class _Seesaw:
    INPUT_PULLUP = 2

    def __init__(self, i2c_bus, addr):
        self.i2c_bus = i2c_bus
        self.addr = addr

    def pin_mode(self, pin, mode):
        pass


# Always override: Blinka provides some of these but they fail off-device.
_stub("micropython", const=lambda value: value)
_stub("board", I2C=_Anything)
_stub("busio", I2C=_Anything)
_stub("usb_hid", Device=_Anything, devices=[])  # Blinka's reads /proc (Linux only)
_stub("displayio", Group=list)
_stub("terminalio", FONT=object())
_stub("adafruit_macropad", MacroPad=_Anything)
_stub("adafruit_display_shapes")
_stub("adafruit_display_shapes.rect", Rect=_Anything)
_stub("adafruit_display_text")
_stub("adafruit_display_text.label", Label=_Anything)
sys.modules["adafruit_display_text"].label = sys.modules["adafruit_display_text.label"]
_stub("adafruit_seesaw")
_stub("adafruit_seesaw.seesaw", Seesaw=_Seesaw)
_stub("adafruit_seesaw.neopixel", NeoPixel=_Anything, GRB="GRB")
sys.modules["adafruit_seesaw"].neopixel = sys.modules["adafruit_seesaw.neopixel"]


def _load_code_module():
    # Loaded under another name: "code" would clash with the stdlib module.
    spec = importlib.util.spec_from_file_location("macropad_code", ROOT / "code.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def mp():
    """The code.py module, imported without running main()."""
    return _load_code_module()


# FAKE HARDWARE --------------------------


class FakePixels(list):
    """NeoPixel strip that counts how often it is written out."""

    def __init__(self, count, brightness=1.0):
        super().__init__([0] * count)
        self.brightness = brightness
        self.auto_write = True
        self.show_count = 0

    def fill(self, color):
        for i in range(len(self)):
            self[i] = color

    def show(self):
        self.show_count += 1


class FakeKeyboard:
    def __init__(self):
        self.calls = []

    def press(self, *codes):
        self.calls.append(("press",) + codes)

    def release(self, *codes):
        self.calls.append(("release",) + codes)

    def release_all(self):
        self.calls.append(("release_all",))


class FakeConsumerControl:
    def __init__(self):
        self.calls = []

    def send(self, code):
        self.calls.append(("send", code))

    def press(self, code):
        self.calls.append(("press", code))

    def release(self):
        self.calls.append(("release",))


class FakeMouse:
    def __init__(self):
        self.calls = []

    def release(self, buttons):
        self.calls.append(("release", buttons))

    def release_all(self):
        self.calls.append(("release_all",))


class FakeLayout:
    def __init__(self):
        self.written = []

    def write(self, text):
        self.written.append(text)


class FakeDisplay:
    def __init__(self):
        self.brightness = 0.5
        self.refresh_count = 0
        self.width = 128
        self.height = 64

    def refresh(self):
        self.refresh_count += 1


class FakeMacroPad:
    def __init__(self):
        self.pixels = FakePixels(12)
        self.keyboard = FakeKeyboard()
        self.consumer_control = FakeConsumerControl()
        self.mouse = FakeMouse()
        self.keyboard_layout = FakeLayout()
        self.display = FakeDisplay()
        self.display_sleep = False
        self.tone_stopped = 0

    def stop_tone(self):
        self.tone_stopped += 1


class FakeNeoKeyManager:
    """Stand-in for NeoKeyManager with scripted key states."""

    def __init__(self, keys=None):
        self.keys = keys or [False] * 4
        self.is_connected = True
        self.brightness_calls = []
        self.reconnect_calls = 0

    def get_keys(self):
        return list(self.keys)

    def set_brightness(self, brightness):
        self.brightness_calls.append(brightness)

    def _try_reconnect(self):
        self.reconnect_calls += 1


@pytest.fixture
def macropad():
    return FakeMacroPad()
