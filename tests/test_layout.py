"""Display layout and the burn-in title bar swap."""

import pytest

WIDTH, HEIGHT = 128, 64
FONT_HEIGHT = 12  # terminalio.FONT glyph cell height


class FakeLabel:
    """Like a display_text Label: setting anchored_position moves x and y."""

    def __init__(self, anchored_position=(0, 0)):
        self.x = 0
        self.y = 0
        self.anchored_position = anchored_position

    @property
    def anchored_position(self):
        return self._anchored_position

    @anchored_position.setter
    def anchored_position(self, position):
        self._anchored_position = position
        self.x, self.y = position


class FakeRect:
    def __init__(self, y=0):
        self.x = 0
        self.y = y


@pytest.fixture
def group(mp):
    keys = [FakeLabel(mp.key_label_position(i, WIDTH, HEIGHT)) for i in range(12)]
    title = FakeLabel((WIDTH // 2, mp.title_label_y(HEIGHT)))
    return keys + [FakeRect(mp.title_bar_y(HEIGHT)), title]


def key_rows(mp, title_at_bottom):
    """(top, bottom) pixel span of each key row."""
    rows = []
    for row in range(4):
        _, bottom = mp.key_label_position(row * 3, WIDTH, HEIGHT, title_at_bottom)
        rows.append((bottom - FONT_HEIGHT + 1, bottom))
    return rows


class TestLayout:
    def test_default_layout_is_unchanged(self, mp):
        # Same positions as before the swap feature existed
        assert mp.title_bar_y(HEIGHT) == 0
        assert mp.title_label_y(HEIGHT) == -2
        assert [mp.key_label_position(i * 3, WIDTH, HEIGHT)[1] for i in range(4)] == [
            27,
            39,
            51,
            63,
        ]

    def test_columns_are_left_center_right(self, mp):
        xs = [mp.key_label_position(i, WIDTH, HEIGHT)[0] for i in range(3)]
        assert xs == [0, (WIDTH - 1) / 2, WIDTH - 1]

    def test_columns_stay_put_when_swapped(self, mp):
        for i in range(12):
            top = mp.key_label_position(i, WIDTH, HEIGHT, False)
            bottom = mp.key_label_position(i, WIDTH, HEIGHT, True)
            assert top[0] == bottom[0]

    def test_bottom_title_bar_touches_bottom_edge(self, mp):
        assert mp.title_bar_y(HEIGHT, True) + mp.TITLE_BAR_HEIGHT == HEIGHT

    @pytest.mark.parametrize("title_at_bottom", [False, True])
    def test_keys_fit_on_screen_and_clear_title_bar(self, mp, title_at_bottom):
        bar_top = mp.title_bar_y(HEIGHT, title_at_bottom)
        bar_bottom = bar_top + mp.TITLE_BAR_HEIGHT - 1
        for top, bottom in key_rows(mp, title_at_bottom):
            assert 0 <= top and bottom <= HEIGHT - 1
            assert bottom < bar_top or top > bar_bottom, "key row overlaps title bar"

    def test_title_text_keeps_same_offset_in_bar(self, mp):
        top = mp.title_label_y(HEIGHT, False) - mp.title_bar_y(HEIGHT, False)
        bottom = mp.title_label_y(HEIGHT, True) - mp.title_bar_y(HEIGHT, True)
        assert top == bottom


class TestApplyTitlePosition:
    def test_moves_bar_title_and_keys(self, mp, group):
        mp.apply_title_position(group, WIDTH, HEIGHT, True)
        assert group[12].y == HEIGHT - mp.TITLE_BAR_HEIGHT
        assert group[13].y == mp.title_label_y(HEIGHT, True)
        for i in range(12):
            assert group[i].anchored_position == mp.key_label_position(
                i, WIDTH, HEIGHT, True
            )

    def test_round_trip_restores_original(self, mp, group):
        before = [(item.x, item.y) for item in group]
        mp.apply_title_position(group, WIDTH, HEIGHT, True)
        mp.apply_title_position(group, WIDTH, HEIGHT, False)
        assert [(item.x, item.y) for item in group] == before

    def test_applying_same_side_twice_is_stable(self, mp, group):
        # Absolute, not relative: no drift if called again
        mp.apply_title_position(group, WIDTH, HEIGHT, True)
        once = [(item.x, item.y) for item in group]
        mp.apply_title_position(group, WIDTH, HEIGHT, True)
        assert [(item.x, item.y) for item in group] == once

    def test_keeps_title_scroll_position(self, mp, group):
        group[13].x = 37  # mid-scroll
        mp.apply_title_position(group, WIDTH, HEIGHT, True)
        assert group[13].x == 37

    def test_anchor_is_updated_so_text_changes_keep_position(self, mp, group):
        # A label re-applies anchored_position when its text changes
        mp.apply_title_position(group, WIDTH, HEIGHT, True)
        title = group[13]
        title.anchored_position = title.anchored_position  # simulate text change
        assert title.y == mp.title_label_y(HEIGHT, True)


class TestTitleBarSwapper:
    def test_no_swap_before_interval(self, mp, group):
        swapper = mp.TitleBarSwapper(3600, now=1000)
        assert not swapper.update(1000 + 3599, group, WIDTH, HEIGHT)
        assert not swapper.at_bottom
        assert group[12].y == 0

    def test_swaps_to_bottom_after_interval(self, mp, group):
        swapper = mp.TitleBarSwapper(3600, now=1000)
        assert swapper.update(1000 + 3600, group, WIDTH, HEIGHT)
        assert swapper.at_bottom
        assert group[12].y == HEIGHT - mp.TITLE_BAR_HEIGHT

    def test_alternates_each_interval(self, mp, group):
        swapper = mp.TitleBarSwapper(3600, now=0)
        sides = []
        for hour in range(1, 5):
            swapper.update(hour * 3600, group, WIDTH, HEIGHT)
            sides.append(swapper.at_bottom)
        assert sides == [True, False, True, False]

    def test_interval_restarts_from_last_swap(self, mp, group):
        swapper = mp.TitleBarSwapper(3600, now=0)
        swapper.update(5000, group, WIDTH, HEIGHT)  # late check
        assert not swapper.update(5000 + 3599, group, WIDTH, HEIGHT)
        assert swapper.update(5000 + 3600, group, WIDTH, HEIGHT)
