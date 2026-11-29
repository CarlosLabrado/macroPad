"""Stand-ins for CircuitPython hardware so code.py runs on a PC.

Used by the unit tests and by tools/preview.py. Call install() before
loading code.py, then load_code_module().
"""

import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# terminalio.FONT metrics, measured on the MacroPad: every glyph is a 6x12
# cell, and a label's bounding box is (0, -6, 6 * len(text), 12).
FONT_WIDTH = 6
FONT_HEIGHT = 12
_BOX_Y = -6


class FakeLabel:
    """Positions text the way adafruit_display_text.label.Label does.

    Setting text, anchor_point or anchored_position re-applies the anchor,
    just like the real label.
    """

    def __init__(self, font=None, text="", color=0xFFFFFF, anchor_point=(0, 0),
                 anchored_position=(0, 0), **_):
        self.color = color
        self.x = 0
        self.y = 0
        self._text = text
        self._anchor_point = anchor_point
        self._anchored_position = anchored_position
        self._reanchor()

    def _reanchor(self):
        ax, ay = self._anchor_point
        px, py = self._anchored_position
        width = FONT_WIDTH * len(self._text)
        self.x = int(px - round(ax * width))
        self.y = int(py - _BOX_Y - round(ay * FONT_HEIGHT))

    @property
    def text(self):
        return self._text

    @text.setter
    def text(self, value):
        self._text = value
        self._reanchor()

    @property
    def anchor_point(self):
        return self._anchor_point

    @anchor_point.setter
    def anchor_point(self, value):
        self._anchor_point = value
        self._reanchor()

    @property
    def anchored_position(self):
        return self._anchored_position

    @anchored_position.setter
    def anchored_position(self, value):
        self._anchored_position = value
        self._reanchor()

    @property
    def top(self):
        """Screen row of the top of the glyph cells."""
        return self.y + _BOX_Y

    @property
    def left(self):
        return self.x

    @property
    def right(self):
        """Last screen column with visible pixels (glyphs end in a blank column)."""
        return self.x + FONT_WIDTH * len(self._text) - 2


class FakeRect:
    def __init__(self, x=0, y=0, width=0, height=0, fill=None, **_):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.fill = fill


class FakeBitmap:
    def __init__(self, width, height, value_count):
        self.width = width
        self.height = height
        self._pixels = {}

    def __setitem__(self, xy, value):
        x, y = xy
        assert 0 <= x < self.width and 0 <= y < self.height, xy
        self._pixels[xy] = value

    def __getitem__(self, xy):
        return self._pixels.get(xy, 0)


class FakePalette(list):
    def __init__(self, count):
        super().__init__([0] * count)
        self.transparent = set()

    def make_transparent(self, index):
        self.transparent.add(index)


class FakeTileGrid:
    """1x1 TileGrid: tg[0] is the tile shown."""

    def __init__(self, bitmap=None, pixel_shader=None, tile_width=0, tile_height=0,
                 default_tile=0, x=0, y=0, **_):
        self.bitmap = bitmap
        self.pixel_shader = pixel_shader
        self.tile_width = tile_width
        self.tile_height = tile_height
        self.x = x
        self.y = y
        self.tile = default_tile

    def __getitem__(self, index):
        return self.tile

    def __setitem__(self, index, value):
        self.tile = value


class _Anything:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs


class _Seesaw:
    INPUT_PULLUP = 2

    def __init__(self, i2c_bus, addr):
        self.i2c_bus = i2c_bus
        self.addr = addr

    def pin_mode(self, pin, mode):
        pass


def _stub(name, **attrs):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


def install():
    """Replace hardware modules in sys.modules with fakes.

    Always overrides: Blinka provides some of these but they fail off-device.
    adafruit_hid is left alone; it comes from the real PyPI package.
    """
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))  # for icons.py

    _stub("micropython", const=lambda value: value)
    _stub("board", I2C=_Anything)
    _stub("busio", I2C=_Anything)
    _stub("usb_hid", Device=_Anything, devices=[])  # Blinka's reads /proc
    _stub("displayio", Group=list, Bitmap=FakeBitmap, Palette=FakePalette,
          TileGrid=FakeTileGrid)
    _stub("terminalio", FONT=object())
    _stub("adafruit_macropad", MacroPad=_Anything)
    _stub("adafruit_display_shapes")
    _stub("adafruit_display_shapes.rect", Rect=FakeRect)
    _stub("adafruit_display_text")
    _stub("adafruit_display_text.label", Label=FakeLabel)
    sys.modules["adafruit_display_text"].label = sys.modules["adafruit_display_text.label"]
    _stub("adafruit_seesaw")
    _stub("adafruit_seesaw.seesaw", Seesaw=_Seesaw)
    _stub("adafruit_seesaw.neopixel", NeoPixel=_Anything, GRB="GRB")
    sys.modules["adafruit_seesaw"].neopixel = sys.modules["adafruit_seesaw.neopixel"]


def load_code_module():
    """Import code.py without running main()."""
    # Loaded under another name: "code" would clash with the stdlib module.
    spec = importlib.util.spec_from_file_location("macropad_code", ROOT / "code.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_macro_file(path):
    """Import one macro file and return its module."""
    spec = importlib.util.spec_from_file_location(f"macro_{Path(path).stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def macro_files():
    """Macro files in /macros, in the order the MacroPad loads them."""
    return sorted(p for p in (ROOT / "macros").glob("*.py") if not p.name.startswith("._"))


# FAKE MACROPAD --------------------------


class FakePixels(list):
    """NeoPixel strip that counts how often it is written out."""

    def __init__(self, count, brightness=1.0):
        super().__init__([0] * count)
        self.brightness = brightness
        self.auto_write = True
        self.show_count = 0

    def fill(self, color):
        for i in range(len(self)):
            self[i] = color

    def show(self):
        self.show_count += 1


class FakeKeyboard:
    def __init__(self):
        self.calls = []

    def press(self, *codes):
        self.calls.append(("press",) + codes)

    def release(self, *codes):
        self.calls.append(("release",) + codes)

    def release_all(self):
        self.calls.append(("release_all",))


class FakeConsumerControl:
    def __init__(self):
        self.calls = []

    def send(self, code):
        self.calls.append(("send", code))

    def press(self, code):
        self.calls.append(("press", code))

    def release(self):
        self.calls.append(("release",))


class FakeMouse:
    def __init__(self):
        self.calls = []

    def release(self, buttons):
        self.calls.append(("release", buttons))

    def release_all(self):
        self.calls.append(("release_all",))


class FakeLayout:
    def __init__(self):
        self.written = []

    def write(self, text):
        self.written.append(text)


class FakeDisplay:
    def __init__(self):
        self.brightness = 0.5
        self.refresh_count = 0
        self.width = 128
        self.height = 64

    def refresh(self):
        self.refresh_count += 1


class FakeMacroPad:
    def __init__(self):
        self.pixels = FakePixels(12)
        self.keyboard = FakeKeyboard()
        self.consumer_control = FakeConsumerControl()
        self.mouse = FakeMouse()
        self.keyboard_layout = FakeLayout()
        self.display = FakeDisplay()
        self.display_sleep = False
        self.tone_stopped = 0

    def stop_tone(self):
        self.tone_stopped += 1
