"""boot.py: logging mode vs edit mode."""

import runpy
import types

import pytest

from fake_hardware import ROOT


class FakePin:
    def __init__(self, pressed):
        self.pressed = pressed
        self.pull = None
        self.deinited = False

    def switch_to_input(self, pull=None):
        self.pull = pull

    @property
    def value(self):
        return not self.pressed  # pull-up: pressed reads low

    def deinit(self):
        self.deinited = True


@pytest.fixture
def run_boot(monkeypatch):
    """Run boot.py with fake hardware; returns what it did."""

    def run(button_pressed=False, nvm0=0):
        pin = FakePin(button_pressed)
        remounts = []
        nvm = bytearray([nvm0, 0, 0, 0])

        monkeypatch.setitem(
            __import__("sys").modules, "board", types.SimpleNamespace(ENCODER_SWITCH="enc")
        )
        monkeypatch.setitem(
            __import__("sys").modules,
            "digitalio",
            types.SimpleNamespace(
                DigitalInOut=lambda board_pin: pin,
                Pull=types.SimpleNamespace(UP="up"),
            ),
        )
        monkeypatch.setitem(
            __import__("sys").modules, "microcontroller", types.SimpleNamespace(nvm=nvm)
        )
        monkeypatch.setitem(
            __import__("sys").modules,
            "storage",
            types.SimpleNamespace(remount=lambda path, readonly: remounts.append((path, readonly))),
        )
        runpy.run_path(str(ROOT / "boot.py"))
        return types.SimpleNamespace(remounts=remounts, nvm=nvm, pin=pin)

    return run


def test_normal_boot_lets_code_write(run_boot):
    result = run_boot()
    assert result.remounts == [("/", False)]


def test_encoder_held_is_edit_mode(run_boot):
    result = run_boot(button_pressed=True)
    assert result.remounts == []


def test_button_pin_uses_pull_up_and_is_released(run_boot):
    result = run_boot()
    assert result.pin.pull == "up"
    assert result.pin.deinited  # keypad/encoder code can claim it later


def test_nvm_flag_gives_edit_mode_once(run_boot):
    result = run_boot(nvm0=0x42)
    assert result.remounts == []
    assert result.nvm[0] == 0  # cleared: next boot is logging mode again


def test_other_nvm_values_ignored(run_boot):
    result = run_boot(nvm0=0x41)
    assert result.remounts == [("/", False)]
    assert result.nvm[0] == 0x41
