# Configuration macros for brightness and mode control

app = {
    "name": "Configuration",
    "macros": [
        # COLOR    LABEL    KEY SEQUENCE
        # 1st row ---------- LED Controls
        (0xFF4500, "LED+", [{"test_string": "increase_brightness"}], "bulb"),
        (0xFF4500, "LED-", [{"test_string": "decrease_brightness"}], "bulb"),
        (0x000000, "", []),
        # 2nd row ---------- Screen Controls
        (0x4169E1, "Scr+", [{"test_string": "increase_screen_brightness"}], "monitor", "Screen+"),
        (0x4169E1, "Scr-", [{"test_string": "decrease_screen_brightness"}], "monitor", "Screen-"),
        (0x000000, "", []),
        # 3rd row ---------- Mode Presets
        (0x00FF00, "Norm", [{"test_string": "normal_mode"}], "sun", "Normal Mode"),
        (0x0000FF, "Night", [{"test_string": "night_mode"}], "moon", "Night Mode"),
        (0x000000, "", []),
        # 4th row ---------- Reserved
        (0xFF0000, "Off", [{"test_string": "off_mode"}], "power", "All Off"),
        (0x000000, "", []),
        (0x000000, "", []),
        # Encoder button ---
        (0x00FF00, "Normal", [{"test_string": "normal_mode"}]),
    ],
}
