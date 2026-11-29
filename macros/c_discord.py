# SPDX-FileCopyrightText: 2021 Phillip Burgess for Adafruit Industries
#
# SPDX-License-Identifier: MIT

# MACROPAD Hotkeys example: Consumer Control codes (media keys)

# The syntax for Consumer Control macros is a little peculiar, in order to
# maintain backward compatibility with the original keycode-only macro files.
# The third item for each macro is a list in brackets, and each value within
# is normally an integer (Keycode), float (delay) or string (typed literally).
# Consumer Control codes are distinguished by enclosing them in a list within
# the list, which is why you'll see double brackets [[ ]] below.
# Like Keycodes, Consumer Control codes can be positive (press) or negative
# (release), and float values can be inserted for pauses.

# To reference Consumer Control codes, import ConsumerControlCode like so...
from adafruit_hid.consumer_control_code import ConsumerControlCode
from adafruit_hid.keycode import Keycode  # REQUIRED if using Keycode.* values

app = {  # REQUIRED dict, must be named 'app'
    "name": "Discord",  # Application name
    "macros": [  # List of button macros...
        # COLOR    LABEL    KEY SEQUENCE
        # 1st row ---------- Discord
        (0x5865F2, "", [Keycode.LEFT_CONTROL, Keycode.LEFT_SHIFT, Keycode.P], "mic", "Discord Mute"),
        (
            0x5865F2,
            "",
            [Keycode.LEFT_CONTROL, Keycode.LEFT_SHIFT, Keycode.SEMICOLON],
            "deafen",
            "Discord Deafen",
        ),
        (0x5865F2, "", [Keycode.LEFT_CONTROL, Keycode.LEFT_SHIFT, Keycode.L], "record", "Discord Clip"),
        # 2nd row ----------
        (0x5865F2, "Ovrly", [Keycode.LEFT_CONTROL, Keycode.LEFT_SHIFT, Keycode.O], "overlay", "Discord Overlay"),
        (0x003366, "Snip", [Keycode.GUI, Keycode.LEFT_SHIFT, Keycode.S], "snip", "Screenshot"),
        (0x0066FF, "Audio", [Keycode.GUI, Keycode.LEFT_CONTROL, Keycode.V], "headphones"),
        # 3rd row ---------- Media
        (0x51002E, "", [[ConsumerControlCode.MUTE]], "mute"),
        (0x5C0022, "", [[ConsumerControlCode.VOLUME_DECREMENT]], "volume_down"),
        (0x390045, "", [[ConsumerControlCode.VOLUME_INCREMENT]], "volume_up"),
        # 4th row ----------
        (0x680017, "", [[ConsumerControlCode.SCAN_PREVIOUS_TRACK]], "prev"),
        (0x73000B, "", [[ConsumerControlCode.PLAY_PAUSE]], "play_pause"),
        (0x7F0000, "", [[ConsumerControlCode.SCAN_NEXT_TRACK]], "next"),
        # Encoder button ---
        (0x000000, "", [Keycode.CAPS_LOCK]),
    ],
}
