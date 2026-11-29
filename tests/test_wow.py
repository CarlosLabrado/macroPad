"""The World of Warcraft raid marker page."""

import pytest
from adafruit_hid.keycode import Keycode

from fake_hardware import ROOT, load_macro_file

MARKERS = ["skull", "cross", "square", "moon", "triangle", "diamond", "circle", "star"]


@pytest.fixture(scope="module")
def wow():
    return load_macro_file(ROOT / "macros" / "d_wow.py").app


def test_markers_in_game_menu_order_on_shift_f_keys(wow):
    f_keys = [getattr(Keycode, f"F{n}") for n in range(1, 10)]
    for i, (marker, f_key) in enumerate(zip(MARKERS + ["ring"], f_keys)):
        _, _, sequence, icon = wow["macros"][i][:4]
        assert icon == marker, f"key {i}"
        assert sequence == [Keycode.LEFT_SHIFT, f_key], f"key {i} ({marker})"


def test_play_neokey_is_discord_mute(mp, wow):
    discord = load_macro_file(ROOT / "macros" / "c_discord.py").app
    discord_mute = discord["macros"][0][2]  # the Discord page's mic key

    neokeys = mp.App(wow).neokeys
    assert neokeys[3] == discord_mute
    assert neokeys[:3] == list(mp.DEFAULT_NEOKEY_SEQUENCES[:3])


def test_other_pages_keep_default_neokeys(mp):
    discord = load_macro_file(ROOT / "macros" / "c_discord.py").app
    assert mp.App(discord).neokeys == list(mp.DEFAULT_NEOKEY_SEQUENCES)
    assert mp.App(discord).neokey_colors == [mp.NEOKEY_COLOR] * 4


def test_play_neokey_legend_is_discord_mute(mp, wow):
    legends = mp.App(wow).neokey_legends
    assert legends == list(mp.DEFAULT_NEOKEY_LEGENDS[:3]) + ["Discord Mute"]


def test_marker_legends(mp, wow):
    legends = mp.App(wow).legends
    assert legends[:9] == [
        "Skull", "Cross", "Square", "Moon", "Triangle",
        "Diamond", "Circle", "Star", "Clear Marker",
    ]


def test_play_neokey_is_discord_blue(mp, wow):
    colors = mp.App(wow).neokey_colors
    assert colors == [mp.NEOKEY_COLOR] * 3 + [0x5865F2]


def test_bottom_row_is_media(wow):
    from adafruit_hid.consumer_control_code import ConsumerControlCode as CC

    bottom = wow["macros"][9:12]
    assert [m[2] for m in bottom] == [
        [[CC.SCAN_PREVIOUS_TRACK]],
        [[CC.PLAY_PAUSE]],
        [[CC.SCAN_NEXT_TRACK]],
    ]
    assert [m[3] for m in bottom] == ["prev", "play_pause", "next"]
