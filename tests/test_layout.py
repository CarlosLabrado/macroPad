"""Display layout: title bar swap, key labels and icons."""

import pytest

from fake_hardware import FONT_HEIGHT, load_macro_file, macro_files

WIDTH, HEIGHT = 128, 64


def snapshot(group):
    return [(item.x, item.y) for item in group]


class TestLayoutMath:
    def test_default_layout_is_unchanged(self, mp):
        # Same positions as before the swap/icon features existed
        assert mp.title_bar_y(HEIGHT) == 0
        assert mp.title_label_y(HEIGHT) == -2
        rows = [mp.key_label_position(i * 3, WIDTH, HEIGHT)[1] for i in range(4)]
        assert rows == [27, 39, 51, 63]

    def test_columns_are_left_center_right(self, mp):
        xs = [mp.key_label_position(i, WIDTH, HEIGHT)[0] for i in range(3)]
        assert xs == [0, (WIDTH - 1) / 2, WIDTH - 1]

    def test_bottom_title_bar_touches_bottom_edge(self, mp):
        assert mp.title_bar_y(HEIGHT, True) + mp.TITLE_BAR_HEIGHT == HEIGHT

    def test_title_text_keeps_same_offset_in_bar(self, mp):
        top = mp.title_label_y(HEIGHT, False) - mp.title_bar_y(HEIGHT, False)
        bottom = mp.title_label_y(HEIGHT, True) - mp.title_bar_y(HEIGHT, True)
        assert top == bottom

    def test_no_icon_keeps_classic_anchor(self, mp):
        anchor, position, icon_xy = mp.key_cell_layout(2, "Vol+", False, WIDTH, HEIGHT)
        assert anchor == (1.0, 1.0)
        assert position == (WIDTH - 1, 27)
        assert icon_xy is None

    @pytest.mark.parametrize("key, left", [(0, 0), (1, 44), (2, 88)])
    def test_icon_block_alignment(self, mp, key, left):
        # 5 chars: 9 icon + 2 gap + 29 text = 40 px block
        anchor, position, icon_xy = mp.key_cell_layout(key, "Abcde", True, WIDTH, HEIGHT)
        assert icon_xy[0] == left
        assert position[0] == left + mp.ICON_SIZE + mp.ICON_GAP
        assert anchor == (0, 1.0)

    def test_right_column_block_ends_at_screen_edge(self, mp):
        _, position, _ = mp.key_cell_layout(2, "Abcde", True, WIDTH, HEIGHT)
        last_visible = position[0] + 6 * 5 - 2
        assert last_visible == WIDTH - 1

    def test_icon_only_key(self, mp):
        _, _, icon_xy = mp.key_cell_layout(2, "", True, WIDTH, HEIGHT)
        assert icon_xy[0] == WIDTH - mp.ICON_SIZE


class TestSetupDisplay:
    def test_group_layout(self, mp, screen):
        assert len(screen) == mp.ICON_GROUP_START + 12
        assert screen[12].y == 0  # title bar
        for i in range(12):
            assert screen[mp.ICON_GROUP_START + i][0] == 0  # no icon yet

    def test_icon_slots_use_sheet(self, mp, screen):
        icon = screen[mp.ICON_GROUP_START]
        assert icon.tile_width == icon.tile_height == mp.ICON_SIZE
        assert icon.bitmap.width == mp.ICON_SIZE * (len(mp.ICON_INDEX) + 1)
        assert 0 in icon.pixel_shader.transparent


class TestApplyTitlePosition:
    def test_moves_bar_and_title(self, mp, screen):
        mp.apply_title_position(screen, WIDTH, HEIGHT, True)
        assert screen[12].y == HEIGHT - mp.TITLE_BAR_HEIGHT
        assert screen[13].anchored_position[1] == mp.title_label_y(HEIGHT, True)

    def test_round_trip_restores_original(self, mp, screen):
        before = snapshot(screen)
        mp.apply_title_position(screen, WIDTH, HEIGHT, True)
        mp.apply_title_position(screen, WIDTH, HEIGHT, False)
        assert snapshot(screen) == before

    def test_applying_same_side_twice_is_stable(self, mp, screen):
        # Absolute, not relative: no drift if called again
        mp.apply_title_position(screen, WIDTH, HEIGHT, True)
        once = snapshot(screen)
        mp.apply_title_position(screen, WIDTH, HEIGHT, True)
        assert snapshot(screen) == once

    def test_keeps_title_scroll_position(self, mp, screen):
        screen[13].x = 37  # mid-scroll
        mp.apply_title_position(screen, WIDTH, HEIGHT, True)
        assert screen[13].x == 37

    def test_text_change_keeps_new_position(self, mp, screen):
        # A label re-applies its anchor when its text changes
        mp.apply_title_position(screen, WIDTH, HEIGHT, True)
        screen[13].text = "Other [!]"
        assert screen[13].top == mp.title_bar_y(HEIGHT, True)


class TestTitleBarSwapper:
    def test_no_swap_before_interval(self, mp, screen):
        swapper = mp.TitleBarSwapper(3600, now=1000)
        assert not swapper.update(1000 + 3599, screen, WIDTH, HEIGHT)
        assert not swapper.at_bottom
        assert screen[12].y == 0

    def test_swaps_to_bottom_after_interval(self, mp, screen):
        swapper = mp.TitleBarSwapper(3600, now=1000)
        assert swapper.update(1000 + 3600, screen, WIDTH, HEIGHT)
        assert swapper.at_bottom
        assert screen[12].y == HEIGHT - mp.TITLE_BAR_HEIGHT

    def test_alternates_each_interval(self, mp, screen):
        swapper = mp.TitleBarSwapper(3600, now=0)
        sides = []
        for hour in range(1, 5):
            swapper.update(hour * 3600, screen, WIDTH, HEIGHT)
            sides.append(swapper.at_bottom)
        assert sides == [True, False, True, False]

    def test_interval_restarts_from_last_swap(self, mp, screen):
        swapper = mp.TitleBarSwapper(3600, now=0)
        swapper.update(5000, screen, WIDTH, HEIGHT)  # late check
        assert not swapper.update(5000 + 3599, screen, WIDTH, HEIGHT)
        assert swapper.update(5000 + 3600, screen, WIDTH, HEIGHT)


class TestAppSwitch:
    def test_switch_sets_icons(self, mp, macropad, screen):
        tile = mp.ICON_INDEX["mute"]
        app = mp.App({"name": "T", "macros": [(0, "Mute", [], "mute"), (0, "X", [])]})
        app.switch(macropad, screen)
        assert screen[mp.ICON_GROUP_START][0] == tile
        assert screen[mp.ICON_GROUP_START + 1][0] == 0

    def test_switch_clears_icons_from_previous_app(self, mp, macropad, screen):
        mp.App({"name": "A", "macros": [(0, "Mute", [], "mute")]}).switch(macropad, screen)
        mp.App({"name": "B", "macros": [(0, "X", [])]}).switch(macropad, screen)
        assert screen[mp.ICON_GROUP_START][0] == 0
        assert screen[0].anchor_point == (0, 1.0)  # back to classic layout

    def test_switch_respects_title_position(self, mp, macropad, screen):
        app = mp.App({"name": "T", "macros": [(0, "Mute", [], "mute")]})
        app.switch(macropad, screen, title_at_bottom=True)
        expected = mp.key_cell_layout(0, "Mute", True, WIDTH, HEIGHT, True)
        assert screen[0].anchored_position == expected[1]

    def test_unknown_icon_is_ignored(self, mp, macropad, screen, capsys):
        app = mp.App({"name": "T", "macros": [(0, "X", [], "no_such_icon")]})
        assert app.icons[0] == 0
        assert "no_such_icon" in capsys.readouterr().out
        app.switch(macropad, screen)  # doesn't crash

    def test_encoder_macro_icon_is_ignored(self, mp):
        macros = [(0, "", [])] * 12 + [(0, "Enc", [], "mute")]
        assert mp.App({"name": "T", "macros": macros}).icons == [0] * 12


def key_extents(mp, group):
    """(left, right, top, bottom) of every visible element of each key."""
    keys = []
    for i in range(12):
        boxes = []
        text = group[i]
        if text.text:
            boxes.append((text.left, text.right, text.top, text.top + FONT_HEIGHT - 1))
        icon = group[mp.ICON_GROUP_START + i]
        if icon[0]:
            boxes.append((icon.x, icon.x + mp.ICON_SIZE - 1,
                          icon.y, icon.y + mp.ICON_SIZE - 1))
        keys.append(boxes)
    return keys


@pytest.mark.parametrize("title_at_bottom", [False, True], ids=["title-top", "title-bottom"])
@pytest.mark.parametrize("path", macro_files(), ids=lambda p: p.name)
class TestEveryMacroPage:
    @pytest.fixture
    def page(self, mp, macropad, screen, path, title_at_bottom):
        mp.App(load_macro_file(path).app).switch(macropad, screen, title_at_bottom)
        return screen

    def test_everything_on_screen(self, mp, page):
        for i, boxes in enumerate(key_extents(mp, page)):
            for left, right, top, bottom in boxes:
                assert left >= 0 and right <= WIDTH - 1, f"key {i} off screen"
                assert top >= 0 and bottom <= HEIGHT - 1, f"key {i} off screen"

    def test_keys_in_a_row_dont_touch(self, mp, page):
        keys = key_extents(mp, page)
        for row in range(4):
            cells = [keys[row * 3 + col] for col in range(3)]
            for a, b in ((0, 1), (1, 2)):
                if cells[a] and cells[b]:
                    right_of_a = max(box[1] for box in cells[a])
                    left_of_b = min(box[0] for box in cells[b])
                    assert right_of_a < left_of_b, (
                        f"row {row}: key {row * 3 + a} runs into key {row * 3 + b}; "
                        "shorten the label (max 5 characters with an icon)"
                    )

    def test_keys_clear_title_bar(self, mp, page, title_at_bottom):
        bar_top = mp.title_bar_y(HEIGHT, title_at_bottom)
        bar_bottom = bar_top + mp.TITLE_BAR_HEIGHT - 1
        for i, boxes in enumerate(key_extents(mp, page)):
            for _, _, top, bottom in boxes:
                assert bottom < bar_top or top > bar_bottom, f"key {i} overlaps title"

    def test_icons_sit_on_text_baseline(self, mp, page):
        for i in range(12):
            icon = page[mp.ICON_GROUP_START + i]
            if icon[0] and page[i].text:
                # Capitals are rows 2-9 of the glyph cell; icon bottom = row 9
                assert icon.y + mp.ICON_SIZE - 1 == page[i].top + 9, f"key {i}"
