"""boot.py: USB functions, logging mode vs edit mode."""

import runpy
import sys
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
        calls = []
        nvm = bytearray([nvm0, 0, 0, 0])
        devices = types.SimpleNamespace(
            KEYBOARD="keyboard", MOUSE="mouse", CONSUMER_CONTROL="consumer"
        )

        fakes = {
            "board": types.SimpleNamespace(ENCODER_SWITCH="enc"),
            "digitalio": types.SimpleNamespace(
                DigitalInOut=lambda board_pin: pin,
                Pull=types.SimpleNamespace(UP="up"),
            ),
            "microcontroller": types.SimpleNamespace(nvm=nvm),
            "storage": types.SimpleNamespace(
                remount=lambda path, readonly: calls.append(("remount", path, readonly)),
                disable_usb_drive=lambda: calls.append(("disable_usb_drive",)),
            ),
            "usb_hid": types.SimpleNamespace(
                Device=devices,
                enable=lambda devs, boot_device=0: calls.append(
                    ("hid", tuple(devs), boot_device)
                ),
            ),
            "usb_midi": types.SimpleNamespace(
                disable=lambda: calls.append(("midi_disable",))
            ),
        }
        for name, module in fakes.items():
            monkeypatch.setitem(sys.modules, name, module)
        runpy.run_path(str(ROOT / "boot.py"))
        return types.SimpleNamespace(calls=calls, nvm=nvm, pin=pin)

    return run


def storage_calls(result):
    return [c for c in result.calls if c[0] in ("remount", "disable_usb_drive")]


def test_normal_boot_lets_code_write_and_hides_drive(run_boot):
    result = run_boot()
    assert storage_calls(result) == [("remount", "/", False), ("disable_usb_drive",)]


def test_encoder_held_is_edit_mode(run_boot):
    result = run_boot(button_pressed=True)
    assert storage_calls(result) == []  # drive visible and writable from PC


@pytest.mark.parametrize("button, nvm0", [(False, 0), (True, 0), (False, 0x42)])
def test_midi_off_and_hid_limited_in_every_mode(run_boot, button, nvm0):
    result = run_boot(button_pressed=button, nvm0=nvm0)
    assert ("midi_disable",) in result.calls
    assert ("hid", ("keyboard", "mouse", "consumer"), 0) in result.calls


def test_no_boot_keyboard_while_console_is_on(run_boot):
    # boot_device=1 needs HID at USB interface 0; the serial console holds
    # it, and CircuitPython drops into safe mode (seen on the device).
    (hid,) = [c for c in run_boot().calls if c[0] == "hid"]
    assert hid[2] == 0


def test_hid_keeps_what_code_py_uses(run_boot):
    # code.py uses keyboard, consumer control (media keys) and mouse
    (hid,) = [c for c in run_boot().calls if c[0] == "hid"]
    assert set(hid[1]) == {"keyboard", "mouse", "consumer"}


def test_button_pin_uses_pull_up_and_is_released(run_boot):
    result = run_boot()
    assert result.pin.pull == "up"
    assert result.pin.deinited  # keypad/encoder code can claim it later


def test_nvm_flag_gives_edit_mode_once(run_boot):
    result = run_boot(nvm0=0x42)
    assert storage_calls(result) == []
    assert result.nvm[0] == 0  # cleared: next boot is logging mode again


def test_other_nvm_values_ignored(run_boot):
    result = run_boot(nvm0=0x41)
    assert ("disable_usb_drive",) in result.calls
    assert result.nvm[0] == 0x41
