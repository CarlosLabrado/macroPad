"""Test setup: fake CircuitPython hardware so code.py imports on a PC.

The fakes live in tools/fake_hardware.py (shared with tools/preview.py).
adafruit_hid comes from the real PyPI package (a dev dependency), so macro
files are checked against the real Keycode / ConsumerControlCode values.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import fake_hardware  # noqa: E402
from fake_hardware import (  # noqa: E402, F401  (re-exported for tests)
    FakeMacroPad,
    FakePixels,
)

fake_hardware.install()


@pytest.fixture(scope="session")
def mp():
    """The code.py module, imported without running main()."""
    return fake_hardware.load_code_module()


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


@pytest.fixture
def screen(mp, macropad):
    """A display group built by the real setup_display(), on fake widgets."""
    return mp.setup_display(macropad)
