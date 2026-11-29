"""Render every macro page as the MacroPad's OLED would show it.

    uv run python tools/preview.py

Writes PNGs to preview/ (git-ignored):
    preview/all.png       every page, title bar at top and at bottom
    preview/<page>.png    one page, both title positions
    preview/icons.png     every icon in icons.py with its name

Runs the real layout code from code.py with fake hardware, and draws text
with the real terminalio glyphs, so positions match the device pixel for
pixel. (The title is drawn centered; on the device it scrolls.)
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fake_hardware  # noqa: E402
import terminalio_font  # noqa: E402

fake_hardware.install()
import icons  # noqa: E402

OUT = fake_hardware.ROOT / "preview"
WIDTH, HEIGHT = 128, 64
SCALE = 4
LIT = (235, 240, 255)
DARK = (8, 8, 12)
BACKGROUND = (40, 40, 48)


def draw_text(pixels, text, left, top, value):
    for i, char in enumerate(text):
        rows = terminalio_font.GLYPHS.get(ord(char), terminalio_font.GLYPHS[ord("?")])
        for y, bits in enumerate(rows):
            for x in range(terminalio_font.WIDTH):
                if bits & (1 << (terminalio_font.WIDTH - 1 - x)):
                    set_pixel(pixels, left + i * terminalio_font.WIDTH + x, top + y, value)


def draw_icon(pixels, name, left, top):
    for y, row in enumerate(icons.ICONS[name]):
        for x, pixel in enumerate(row):
            if pixel == "#":
                set_pixel(pixels, left + x, top + y, 1)


def set_pixel(pixels, x, y, value):
    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
        pixels[y][x] = value


def render(mp, group):
    """Draw a setup_display() group to a 128x64 grid of 0/1."""
    pixels = [[0] * WIDTH for _ in range(HEIGHT)]
    tile_names = {tile: name for name, tile in mp.ICON_INDEX.items()}

    bar = group[12]
    for y in range(bar.y, bar.y + mp.TITLE_BAR_HEIGHT):
        for x in range(WIDTH):
            set_pixel(pixels, x, y, 1)
    title = group[13]
    draw_text(pixels, title.text, title.left, title.top, 0)

    for i in range(12):
        key_label = group[i]
        draw_text(pixels, key_label.text, key_label.left, key_label.top, 1)
        icon = group[mp.ICON_GROUP_START + i]
        if icon[0]:
            draw_icon(pixels, tile_names[icon[0]], icon.x, icon.y)
    return pixels


def to_image(pixels):
    image = Image.new("RGB", (WIDTH, HEIGHT), DARK)
    for y, row in enumerate(pixels):
        for x, value in enumerate(row):
            if value:
                image.putpixel((x, y), LIT)
    return image.resize((WIDTH * SCALE, HEIGHT * SCALE), Image.NEAREST)


def page_images(mp, app_data):
    images = []
    for title_at_bottom in (False, True):
        macropad = fake_hardware.FakeMacroPad()
        group = mp.setup_display(macropad)
        mp.App(app_data).switch(macropad, group, title_at_bottom)
        images.append(to_image(render(mp, group)))
    return images


def side_by_side(images, gap=16):
    width = sum(image.width for image in images) + gap * (len(images) - 1)
    sheet = Image.new("RGB", (width, images[0].height), BACKGROUND)
    x = 0
    for image in images:
        sheet.paste(image, (x, 0))
        x += image.width + gap
    return sheet


def icon_sheet(columns=6, cell=(150, 70), scale=5):
    font = ImageFont.load_default()
    names = list(icons.ICONS)
    rows = (len(names) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * cell[0], rows * cell[1]), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    for n, name in enumerate(names):
        cx, cy = (n % columns) * cell[0], (n // columns) * cell[1]
        size = icons.ICON_SIZE * scale
        draw.rectangle([cx + 10, cy + 8, cx + 10 + size - 1, cy + 8 + size - 1], fill=DARK)
        for y, row in enumerate(icons.ICONS[name]):
            for x, pixel in enumerate(row):
                if pixel == "#":
                    px, py = cx + 10 + x * scale, cy + 8 + y * scale
                    draw.rectangle([px, py, px + scale - 1, py + scale - 1], fill=LIT)
        draw.text((cx + 20 + size, cy + 8 + size // 2 - 6), name, fill=LIT, font=font)
    return sheet


def main():
    mp = fake_hardware.load_code_module()
    OUT.mkdir(exist_ok=True)
    font = ImageFont.load_default()

    pages = []
    for path in fake_hardware.macro_files():
        app_data = fake_hardware.load_macro_file(path).app
        page = side_by_side(page_images(mp, app_data))
        page.save(OUT / f"{path.stem}.png")
        pages.append((f"{path.name}: {app_data['name']}", page))

    label_height = 22
    width = max(page.width for _, page in pages)
    height = sum(page.height + label_height + 12 for _, page in pages)
    combined = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(combined)
    y = 0
    for name, page in pages:
        draw.text((4, y + 4), name, fill=LIT, font=font)
        combined.paste(page, (0, y + label_height))
        y += page.height + label_height + 12
    combined.save(OUT / "all.png")
    icon_sheet().save(OUT / "icons.png")

    print(f"Wrote {len(pages)} pages to {OUT}")


if __name__ == "__main__":
    main()
