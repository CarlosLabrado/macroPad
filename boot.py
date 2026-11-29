"""Choose who can write to the CIRCUITPY drive: the code or your computer.

Only one side may write at a time, or the filesystem can get corrupted.

- Normal boot: code.py can write (crash logging to /crash_log.txt works).
  The drive is READ-ONLY on your computer.
- Edit mode: hold the encoder button while plugging in / resetting. The
  drive is writable on your computer, like stock CircuitPython; crash
  logging is off.

Edit mode can also be requested for the next boot from the serial REPL:

    import microcontroller; microcontroller.nvm[0] = 0x42; microcontroller.reset()

If this file causes trouble, delete it in edit mode (or from safe mode) to
go back to the default (computer can write, code can't).
"""

import board
import digitalio
import microcontroller
import storage

EDIT_MODE_FLAG = 0x42  # nvm[0] value meaning "edit mode on next boot, once"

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
    # readonly=False is from code.py's point of view: code can write,
    # and the computer sees the drive as read-only.
    storage.remount("/", readonly=False)
    print("boot.py: LOGGING MODE - code can write, drive read-only on computer")
