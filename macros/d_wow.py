# World of Warcraft: raid target markers.
#
# Bind these in WoW under Key Bindings > Targeting (Shift+F1..F9).
# Order matches the in-game marker menu: Skull first, None last.

from adafruit_hid.consumer_control_code import ConsumerControlCode
from adafruit_hid.keycode import Keycode

DISCORD_MUTE = [Keycode.LEFT_CONTROL, Keycode.LEFT_SHIFT, Keycode.P]
DISCORD_BLUE = 0x5865F2

app = {
    "name": "WoW",
    "macros": [
        # COLOR    LABEL   KEY SEQUENCE                       ICON
        # 1st row ----------
        (0xFFFFFF, "", [Keycode.LEFT_SHIFT, Keycode.F1], "skull"),
        (0xFF0000, "", [Keycode.LEFT_SHIFT, Keycode.F2], "cross"),
        (0x0070FF, "", [Keycode.LEFT_SHIFT, Keycode.F3], "square"),
        # 2nd row ----------
        (0x8090FF, "", [Keycode.LEFT_SHIFT, Keycode.F4], "moon"),
        (0x00FF00, "", [Keycode.LEFT_SHIFT, Keycode.F5], "triangle"),
        (0xC000FF, "", [Keycode.LEFT_SHIFT, Keycode.F6], "diamond"),
        # 3rd row ----------
        (0xFF6000, "", [Keycode.LEFT_SHIFT, Keycode.F7], "circle"),
        (0xFFD000, "", [Keycode.LEFT_SHIFT, Keycode.F8], "star"),
        (0x202020, "None", [Keycode.LEFT_SHIFT, Keycode.F9], "ring", "Clear Marker"),
        # 4th row ---------- media
        (0x680017, "", [[ConsumerControlCode.SCAN_PREVIOUS_TRACK]], "prev"),
        (0x73000B, "", [[ConsumerControlCode.PLAY_PAUSE]], "play_pause"),
        (0x7F0000, "", [[ConsumerControlCode.SCAN_NEXT_TRACK]], "next"),
    ],
    # NeoKey 1x4 overrides, left to right (ESC, Vol+, Vol-, Play).
    # None keeps the default; here Play becomes Discord mute, lit Discord blue.
    "neokeys": [None, None, None, DISCORD_MUTE],
    "neokey_colors": [None, None, None, DISCORD_BLUE],
    "neokey_legends": [None, None, None, "Discord Mute"],
}
