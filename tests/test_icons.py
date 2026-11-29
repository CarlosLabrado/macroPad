"""icons.py and the sprite sheet built from it."""

import pytest

import icons
from fake_hardware import load_macro_file, macro_files


def test_icon_size_matches_code(mp):
    assert icons.ICON_SIZE == mp.ICON_SIZE


@pytest.mark.parametrize("name", sorted(icons.ICONS))
def test_icon_is_square_and_well_formed(name):
    rows = icons.ICONS[name]
    assert len(rows) == icons.ICON_SIZE, f"{name}: {len(rows)} rows"
    for y, row in enumerate(rows):
        assert len(row) == icons.ICON_SIZE, f"{name} row {y}: {len(row)} columns"
        assert set(row) <= {"#", "."}, f"{name} row {y}: use only '#' and '.'"
    assert any("#" in row for row in rows), f"{name} is blank"


def test_every_icon_has_a_tile(mp):
    assert sorted(mp.ICON_INDEX) == sorted(icons.ICONS)
    assert sorted(mp.ICON_INDEX.values()) == list(range(1, len(icons.ICONS) + 1))


def test_sheet_matches_icon_art(mp):
    bitmap, palette = mp.build_icon_sheet()
    size = mp.ICON_SIZE
    for name, tile in mp.ICON_INDEX.items():
        for y, row in enumerate(icons.ICONS[name]):
            for x, pixel in enumerate(row):
                expected = 1 if pixel == "#" else 0
                assert bitmap[tile * size + x, y] == expected, (name, x, y)
    # Tile 0 is blank
    assert all(bitmap[x, y] == 0 for x in range(size) for y in range(size))
    assert palette[1] == 0xFFFFFF and 0 in palette.transparent


@pytest.mark.parametrize("path", macro_files(), ids=lambda p: p.name)
def test_macro_icons_exist(path):
    for i, macro in enumerate(load_macro_file(path).app["macros"]):
        if len(macro) > 3 and macro[3]:
            assert macro[3] in icons.ICONS, f"{path.name} key {i}: unknown icon {macro[3]!r}"
