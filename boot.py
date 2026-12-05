"""USB setup at power-up: which USB functions the PC sees, and who can write.

Some PCs hang at power-on (no BIOS logo, no video) when a CircuitPython
board shows up as a USB drive + MIDI + keyboard all at once. So:

- MIDI is always off (nothing here uses it).
- HID offers only keyboard, mouse and media keys (no gamepad).
- Normal boot: NO USB drive at all, and code.py can write to the flash
  (crash logging to /crash_log.txt works).
- Edit mode: hold the encoder button while plugging in / resetting. The
  CIRCUITPY drive appears and is writable from your computer, like stock
  CircuitPython; crash logging is off.

The serial console (REPL) stays on in both modes. Edit mode can also be
requested for the next boot from it:

    import microcontroller; microcontroller.nvm[0] = 0x42; microcontroller.reset()

If this file causes trouble, delete it in edit mode (or from safe mode) to
go back to CircuitPython's defaults.
"""

import board
import digitalio
import microcontroller
import storage
import usb_hid
import usb_midi

EDIT_MODE_FLAG = 0x42  # nvm[0] value meaning "edit mode on next boot, once"

# Fewer USB functions = fewer things for the PC's firmware to trip over.
# (A BIOS "boot keyboard" isn't possible while the serial console is on:
# CircuitPython requires the boot device to be USB interface 0, and the
# console takes that slot. Setting boot_device=1 here enters safe mode.)
usb_midi.disable()
usb_hid.enable(
    (usb_hid.Device.KEYBOARD, usb_hid.Device.MOUSE, usb_hid.Device.CONSUMER_CONTROL)
)

encoder_button = digitalio.DigitalInOut(board.ENCODER_SWITCH)
encoder_button.switch_to_input(pull=digitalio.Pull.UP)
button_held = not encoder_button.value  # pressed pulls the pin low
encoder_button.deinit()

flag_set = microcontroller.nvm[0] == EDIT_MODE_FLAG
if flag_set:
    microcontroller.nvm[0] = 0  # one boot only

if button_held or flag_set:
    print("boot.py: EDIT MODE - drive writable from computer, no crash logging")
else:
    # readonly=False is from code.py's point of view: code can write.
    storage.remount("/", readonly=False)
    # Hide the drive from the PC entirely (it would be read-only anyway)
    storage.disable_usb_drive()
    print("boot.py: LOGGING MODE - no USB drive, code can write")
