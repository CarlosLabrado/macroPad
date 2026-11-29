"""Title bar legend shown after a key press."""

import pytest

from fake_hardware import load_macro_file, macro_files

TITLE_CHARS = 128 // 6  # characters that fit without scrolling off-screen


class TestMacroLegend:
    def test_explicit_legend_wins(self, mp):
        assert mp.macro_legend((0, "Ovrly", [], "overlay", "Discord Overlay")) == "Discord Overlay"

    def test_label_when_no_legend(self, mp):
        assert mp.macro_legend((0, "Vol+", [], "volume_up")) == "Vol+"

    def test_label_whitespace_is_trimmed(self, mp):
        assert mp.macro_legend((0, "  []", [])) == "[]"

    def test_icon_name_for_icon_only_keys(self, mp):
        assert mp.macro_legend((0, "", [], "volume_up")) == "Volume Up"
        assert mp.macro_legend((0, "", [], "play_pause")) == "Play Pause"
        assert mp.macro_legend((0, "", [], "skull")) == "Skull"

    def test_empty_key_has_no_legend(self, mp):
        assert mp.macro_legend((0, "", [])) == ""
        assert mp.macro_legend((0, "", [], None, None)) == ""

    def test_app_has_13_legends(self, mp):
        app = mp.App({"name": "T", "macros": [(0, "A", [])]})
        assert app.legends == ["A"] + [""] * 12

    def test_encoder_legend(self, mp):
        macros = [(0, "", [])] * 12 + [(0, "Caps", [])]
        assert mp.App({"name": "T", "macros": macros}).legends[12] == "Caps"

    def test_neokey_legend_override(self, mp):
        app = mp.App({"name": "T", "macros": [], "neokey_legends": [None, "Louder"]})
        assert app.neokey_legends == ["Esc", "Louder", "Vol-", "Play/Pause"]


class TestTitleText:
    def test_shows_app_name_by_default(self, mp):
        assert mp.TitleText().text("Discord", True, now=0) == "Discord"

    def test_disconnected_neokey_marker(self, mp):
        assert mp.TitleText().text("Discord", False, now=0) == "Discord [!]"

    def test_legend_then_back_to_app_name(self, mp):
        title = mp.TitleText(duration=2.0)
        title.show_legend("Discord Mute", now=100.0)
        assert title.text("Discord", True, now=100.0) == "Discord Mute"
        assert title.text("Discord", True, now=101.9) == "Discord Mute"
        assert title.text("Discord", True, now=102.0) == "Discord"

    def test_legend_hides_disconnect_marker_until_it_expires(self, mp):
        title = mp.TitleText(duration=2.0)
        title.show_legend("Skull", now=0)
        assert title.text("WoW", False, now=1) == "Skull"
        assert title.text("WoW", False, now=3) == "WoW [!]"

    def test_new_press_restarts_timer(self, mp):
        title = mp.TitleText(duration=2.0)
        title.show_legend("Vol+", now=0)
        title.show_legend("Vol-", now=1.5)
        assert title.text("A", True, now=3.0) == "Vol-"
        assert title.text("A", True, now=3.5) == "A"

    def test_empty_legend_keeps_current_text(self, mp):
        title = mp.TitleText(duration=2.0)
        title.show_legend("Skull", now=0)
        title.show_legend("", now=1)  # key with nothing to say
        assert title.text("WoW", True, now=1.5) == "Skull"
        assert title.text("WoW", True, now=2.5) == "WoW"

    def test_clear(self, mp):
        title = mp.TitleText(duration=2.0)
        title.show_legend("Skull", now=0)
        title.clear()
        assert title.text("Discord", True, now=0.5) == "Discord"


class TestNeoKeyPressReporting:
    def test_returns_pressed_buttons(self, mp, macropad):
        from conftest import FakeNeoKeyManager

        debouncers = [mp.Debouncer() for _ in range(4)]
        neokey = FakeNeoKeyManager([False, True, False, True])
        assert mp.handle_neokey_buttons(debouncers, neokey, macropad) == [1, 3]
        assert mp.handle_neokey_buttons(debouncers, neokey, macropad) == []  # held


@pytest.mark.parametrize("path", macro_files(), ids=lambda p: p.name)
def test_every_legend_fits_title_bar(mp, path):
    app = mp.App(load_macro_file(path).app)
    for i, legend in enumerate(app.legends + app.neokey_legends):
        assert len(legend) <= TITLE_CHARS, f"{path.name} #{i}: {legend!r} too long"
