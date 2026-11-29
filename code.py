# SPDX-FileCopyrightText: 2021 Phillip Burgess for Adafruit Industries
# SPDX-License-Identifier: MIT

"""
A macro/hotkey program for Adafruit MACROPAD with NeoKey1x4 extension.

Macro setups are stored in the /macros folder. Use the dial to select an
application macro set, press MACROPAD keys to send key sequences.

Features:
- Automatic sleep/wake for display and LEDs
- Brightness control via macros
- Resilient NeoKey1x4 connection with auto-reconnection
- Scrolling application name display
"""

# pylint: disable=import-error, unused-import, too-few-public-methods

import os
import time
import displayio
import terminalio
from adafruit_display_shapes.rect import Rect
from adafruit_display_text import label
from adafruit_macropad import MacroPad
import board
from adafruit_hid.keycode import Keycode
from adafruit_hid.consumer_control_code import ConsumerControlCode
from micropython import const
from adafruit_seesaw import neopixel
from adafruit_seesaw.seesaw import Seesaw

try:
    import icons
except ImportError:
    icons = None  # icons.py not copied to CIRCUITPY; run without icons

try:
    import typing
    from busio import I2C
except ImportError:
    pass

# CONFIGURABLES ------------------------
MACRO_FOLDER = "/macros"
INITIAL_LED_BRIGHTNESS = 0.1
INITIAL_SCREEN_BRIGHTNESS = 0.0  # OLED brightness (0.0 = dim, 1.0 = bright)
SLEEP_TIME = 60 * 60  # 1 hour in seconds
TITLE_SWAP_INTERVAL = 60 * 60  # Move title bar top<->bottom this often (burn-in)
NEOKEY_ADDR = 0x30
NEOKEY_RECONNECT_INTERVAL = 5.0
NEOKEY_COLOR = 0x800080  # Purple
# NeoKey LEDs are much brighter than the MacroPad's, so they run at this
# fraction of the shared LED brightness setting.
NEOKEY_BRIGHTNESS_SCALE = 0.1
KEY_PRESS_COLOR = 0xFFFFFF  # MacroPad key color while held

# NeoKey 1x4 buttons, left to right. A page can override any of them with
# "neokeys": [seq_or_None, ...] in its macro file.
DEFAULT_NEOKEY_SEQUENCES = (
    [Keycode.ESCAPE],
    [[ConsumerControlCode.VOLUME_INCREMENT]],
    [[ConsumerControlCode.VOLUME_DECREMENT]],
    [[ConsumerControlCode.PLAY_PAUSE]],
)
# What the title bar shows when each NeoKey is pressed ("neokey_legends")
DEFAULT_NEOKEY_LEGENDS = ("Esc", "Vol+", "Vol-", "Play/Pause")

# Seconds the title bar shows a pressed key's legend before the app name
LEGEND_TIME = 2.0

# Display layout
TITLE_BAR_HEIGHT = 12
KEY_ROW_HEIGHT = 12
# How far the key grid moves up when the title bar is at the bottom
KEY_GRID_SHIFT = 14
FONT_WIDTH = 6  # terminalio.FONT glyph advance
ICON_SIZE = 9  # Icons are ICON_SIZE x ICON_SIZE pixels (see icons.py)
ICON_GAP = 2  # Pixels between an icon and its text
# Group layout: 0-11 key labels, 12 title bar, 13 title text, 14-25 key icons
ICON_GROUP_START = 14

# Icon name -> sprite sheet tile. Tile 0 is blank (no icon).
ICON_INDEX = {}
if icons:
    for _number, _name in enumerate(icons.ICONS):
        ICON_INDEX[_name] = _number + 1
CRASH_LOG_FILE = "/crash_log.txt"
MAX_LOG_SIZE = 10000  # Bytes - rotate log if larger

# Preset brightness modes
NORMAL_LED_BRIGHTNESS = 0.1
NORMAL_SCREEN_BRIGHTNESS = 0.0
NIGHT_LED_BRIGHTNESS = 0.01
NIGHT_SCREEN_BRIGHTNESS = 0.0
OFF_LED_BRIGHTNESS = 0.0
OFF_SCREEN_BRIGHTNESS = 0.0

# NeoKey1x4 Constants
_NEOKEY1X4_NEOPIX_PIN = const(3)
_NEOKEY1X4_NUM_KEYS = const(4)


class CrashLogger:
    """Logs crashes and errors to a file for post-mortem analysis.

    Attributes:
        log_file: Path to the log file.
        max_size: Maximum log file size before rotation.
    """

    def __init__(self, log_file=CRASH_LOG_FILE, max_size=MAX_LOG_SIZE):
        """Initialize crash logger.

        Args:
            log_file: Path to log file. Default is /crash_log.txt.
            max_size: Max file size in bytes. Default is 10000.
        """
        self.log_file = log_file
        self.max_size = max_size
        self._check_and_rotate()

    def _check_and_rotate(self):
        """Check log file size and rotate if needed."""
        try:
            stat = os.stat(self.log_file)
            if stat[6] > self.max_size:  # stat[6] is file size
                # Rotate: delete old, create new
                os.remove(self.log_file)
                self._write_header()
        except OSError:
            # File doesn't exist, create it
            self._write_header()

    def _write_header(self):
        """Write log file header."""
        try:
            with open(self.log_file, "w") as f:
                f.write("=== MacroPad Crash Log ===\n")
                f.write(f"Initialized at boot\n")
                f.write("=" * 40 + "\n\n")
        except OSError as e:
            print(f"Could not create log file: {e}")

    def log_crash(self, exception, context=""):
        """Log a crash with full traceback.

        Args:
            exception: The exception object.
            context: Optional context string describing what was happening.
        """
        try:
            import traceback

            with open(self.log_file, "a") as f:
                f.write("\n" + "=" * 40 + "\n")
                f.write(f"CRASH DETECTED\n")
                if context:
                    f.write(f"Context: {context}\n")
                f.write(f"Exception: {type(exception).__name__}\n")
                f.write(f"Message: {str(exception)}\n")
                f.write("-" * 40 + "\n")
                f.write("Traceback:\n")
                traceback.print_exception(exception, file=f)
                f.write("=" * 40 + "\n")

            print(f"Crash logged to {self.log_file}")
        except Exception as e:
            print(f"Failed to log crash: {e}")

    def log_event(self, message):
        """Log a non-crash event for debugging.

        Args:
            message: Event message to log.
        """
        try:
            with open(self.log_file, "a") as f:
                f.write(f"[EVENT] {message}\n")
        except OSError:
            pass  # Silently fail for events

    def log_power_event(self, event_type):
        """Log power-related events (USB disconnect, reconnect, etc).

        Args:
            event_type: Type of power event (e.g., "USB_DISCONNECT", "USB_RECONNECT").
        """
        try:
            with open(self.log_file, "a") as f:
                f.write(f"\n[POWER EVENT] {event_type}\n")
        except OSError:
            pass


class NeoKey1x4(Seesaw):
    """Driver for the Adafruit NeoKey 1x4.

    Args:
        i2c_bus: I2C bus instance.
        interrupt: Enable interrupt mode. Default is False.
        addr: I2C address. Default is 0x30.
        brightness: NeoPixel brightness (0.0-1.0). Default is 0.01.
    """

    def __init__(
        self,
        i2c_bus: I2C,
        interrupt: bool = False,
        addr: int = NEOKEY_ADDR,
        brightness: float = 0.01,
    ) -> None:
        super().__init__(i2c_bus, addr)
        self.interrupt_enabled = interrupt
        self.pixels = neopixel.NeoPixel(
            self,
            _NEOKEY1X4_NEOPIX_PIN,
            _NEOKEY1X4_NUM_KEYS,
            brightness=brightness,
            pixel_order=neopixel.GRB,
        )
        # Set pins 4-7 to inputs with pullups
        for b in range(4, 8):
            self.pin_mode(b, self.INPUT_PULLUP)

    def __getitem__(self, index: int) -> bool:
        """Read a single key state.

        Args:
            index: Key index (0-3).

        Returns:
            True if key is pressed, False otherwise.

        Raises:
            RuntimeError: If index is out of range.
        """
        if not isinstance(index, int) or (index < 0) or (index > 3):
            raise RuntimeError("Index must be 0 thru 3")
        return not self.digital_read(index + 4)

    def get_keys(self) -> typing.List[bool]:
        """Read all 4 keys at once.

        Returns:
            List of 4 boolean values, one per key.
        """
        bulk_read = self.digital_read_bulk(0xF0)
        keys = [bulk_read & (1 << i) == 0 for i in range(4, 8)]
        return keys


class NeoKeyManager:
    """Manages NeoKey1x4 connection with automatic reconnection.

    Attributes:
        i2c_bus: I2C bus instance.
        addr: I2C address of the NeoKey.
        brightness: Current brightness level.
        is_connected: Connection status.
    """

    def __init__(self, i2c_bus, addr=NEOKEY_ADDR, brightness=0.1, color=NEOKEY_COLOR):
        """Initialize NeoKey manager.

        Args:
            i2c_bus: I2C bus instance from board.I2C().
            addr: I2C address. Default is 0x30.
            brightness: Shared LED brightness (0.0-1.0), scaled down by
                NEOKEY_BRIGHTNESS_SCALE before being applied.
            color: Starting color for all 4 key LEDs (see set_colors()).
        """
        self.i2c_bus = i2c_bus
        self.addr = addr
        self.brightness = brightness
        self.colors = [color] * 4
        self.device = None
        self.is_connected = False
        self._last_reconnect = 0
        self._failed_reads = 0

        self._connect()

    def _connect(self):
        """Attempt to connect to the NeoKey device.

        Returns:
            True if connection successful, False otherwise.
        """
        try:
            self.device = NeoKey1x4(
                self.i2c_bus,
                addr=self.addr,
                brightness=self.brightness * NEOKEY_BRIGHTNESS_SCALE,
            )
            # Write LEDs only when something changes, not every loop
            self.device.pixels.auto_write = False
            for i, color in enumerate(self.colors):
                self.device.pixels[i] = color
            self.device.pixels.show()
            self.is_connected = True
            self._failed_reads = 0
            print(f"NeoKey connected at {hex(self.addr)}")
            return True
        except (OSError, RuntimeError, ValueError) as e:
            self.is_connected = False
            self.device = None
            print(f"NeoKey connection failed: {e}")
            return False

    def _try_reconnect(self):
        """Attempt reconnection with rate limiting."""
        current_time = time.time()
        if current_time - self._last_reconnect >= NEOKEY_RECONNECT_INTERVAL:
            self._last_reconnect = current_time
            print("Attempting NeoKey reconnection...")
            self._connect()

    def get_keys(self):
        """Safely read all key states.

        Returns:
            List of 4 boolean values, or all False if disconnected.
        """
        if not self.is_connected:
            self._try_reconnect()
            return [False, False, False, False]

        try:
            keys = self.device.get_keys()
            self._failed_reads = 0
            return keys
        except (OSError, RuntimeError, ValueError) as e:
            self._failed_reads += 1
            if self._failed_reads >= 3:
                print(f"NeoKey read failed, marking disconnected: {e}")
                self.is_connected = False
            return [False, False, False, False]

    def set_colors(self, colors):
        """Safely set each key's LED color; writes only if something changed.

        Args:
            colors: 4 colors, left to right (0xRRGGBB).
        """
        colors = list(colors)
        if colors == self.colors:
            return
        self.colors = colors
        if self.is_connected and self.device:
            try:
                for i, color in enumerate(colors):
                    self.device.pixels[i] = color
                self.device.pixels.show()
            except (OSError, RuntimeError, ValueError):
                pass

    def set_brightness(self, brightness):
        """Safely set brightness.

        Args:
            brightness: Shared LED brightness (0.0-1.0), scaled down by
                NEOKEY_BRIGHTNESS_SCALE before being applied.
        """
        self.brightness = brightness
        if self.is_connected and self.device:
            try:
                self.device.pixels.brightness = brightness * NEOKEY_BRIGHTNESS_SCALE
                self.device.pixels.show()
            except (OSError, RuntimeError, ValueError):
                pass


class Debouncer:
    """Simple button debouncer.

    Attributes:
        state: Current button state.
        last_state: Previous button state.
    """

    def __init__(self):
        """Initialize debouncer with False state."""
        self.state = False
        self.last_state = False

    def update(self, new_state):
        """Update debouncer state.

        Args:
            new_state: New button state.
        """
        self.last_state = self.state
        self.state = new_state

    def is_pressed(self):
        """Check if button was just pressed.

        Returns:
            True if button transitioned from not pressed to pressed.
        """
        return self.state and not self.last_state


class DisplayManager:
    """Manages display sleep/wake and brightness.

    Attributes:
        led_brightness: Current LED brightness level (0.0-1.0).
        screen_brightness: Current OLED brightness level (0.0-1.0).
        is_asleep: Whether display is currently asleep.
    """

    def __init__(self, initial_led_brightness, initial_screen_brightness):
        """Initialize display manager.

        Args:
            initial_led_brightness: Starting LED brightness (0.0-1.0).
            initial_screen_brightness: Starting screen brightness (0.0-1.0).
        """
        self.led_brightness = initial_led_brightness
        self.screen_brightness = initial_screen_brightness
        self.is_asleep = False

    def wake_display(self, macropad, neokey_manager=None):
        """Wake the display and restore brightness.

        Args:
            macropad: MacroPad instance.
            neokey_manager: Optional NeoKeyManager instance.

        Returns:
            Current time as float.
        """
        if self.is_asleep:
            print("Waking display")
            macropad.display_sleep = False
            macropad.display.brightness = self.screen_brightness
            macropad.pixels.brightness = self.led_brightness
            macropad.pixels.show()
            macropad.display.refresh()
            self.is_asleep = False

            if neokey_manager:
                neokey_manager.set_brightness(self.led_brightness)
                if not neokey_manager.is_connected:
                    neokey_manager._try_reconnect()

        return time.time()

    def sleep_display(self, macropad, neokey_manager=None):
        """Put display to sleep and turn off LEDs.

        Args:
            macropad: MacroPad instance.
            neokey_manager: Optional NeoKeyManager instance.
        """
        if not self.is_asleep:
            print("Sleeping display")
            macropad.display_sleep = True
            macropad.pixels.brightness = 0.0
            macropad.pixels.show()
            macropad.display.refresh()
            self.is_asleep = True

            if neokey_manager:
                neokey_manager.set_brightness(0.0)

    def manage_sleep(self, start_time, sleep_timeout, macropad, neokey_manager=None):
        """Check and manage sleep state based on inactivity.

        Args:
            start_time: Timestamp of last activity.
            sleep_timeout: Seconds of inactivity before sleep.
            macropad: MacroPad instance.
            neokey_manager: Optional NeoKeyManager instance.
        """
        elapsed = time.time() - start_time
        if elapsed >= sleep_timeout and not self.is_asleep:
            self.sleep_display(macropad, neokey_manager)

    def adjust_led_brightness(self, delta, macropad, neokey_manager=None):
        """Adjust LED brightness up or down.

        Args:
            delta: Amount to change brightness (can be negative).
            macropad: MacroPad instance.
            neokey_manager: Optional NeoKeyManager instance.

        Returns:
            New brightness value.
        """
        self.led_brightness = max(0.0, min(1.0, self.led_brightness + delta))
        print(f"LED Brightness: {self.led_brightness:.2f}")

        macropad.pixels.brightness = self.led_brightness
        macropad.pixels.show()

        if neokey_manager:
            neokey_manager.set_brightness(self.led_brightness)

        return self.led_brightness

    def adjust_screen_brightness(self, delta, macropad):
        """Adjust OLED screen brightness up or down.

        Args:
            delta: Amount to change brightness (can be negative).
            macropad: MacroPad instance.

        Returns:
            New brightness value.
        """
        self.screen_brightness = max(0.0, min(1.0, self.screen_brightness + delta))
        print(f"Screen Brightness: {self.screen_brightness:.2f}")

        # Ensure display is on when adjusting brightness
        macropad.display_sleep = False
        macropad.display.brightness = self.screen_brightness
        macropad.display.refresh()

        return self.screen_brightness

    def set_normal_mode(self, macropad, neokey_manager=None):
        """Set normal brightness mode.

        Args:
            macropad: MacroPad instance.
            neokey_manager: Optional NeoKeyManager instance.
        """
        print("Setting NORMAL mode")
        self.led_brightness = NORMAL_LED_BRIGHTNESS
        self.screen_brightness = NORMAL_SCREEN_BRIGHTNESS

        # Ensure display is on
        macropad.display_sleep = False

        macropad.pixels.brightness = self.led_brightness
        macropad.pixels.show()
        macropad.display.brightness = self.screen_brightness
        macropad.display.refresh()

        if neokey_manager:
            neokey_manager.set_brightness(self.led_brightness)

    def set_night_mode(self, macropad, neokey_manager=None):
        """Set night brightness mode (very dim).

        Args:
            macropad: MacroPad instance.
            neokey_manager: Optional NeoKeyManager instance.
        """
        print("Setting NIGHT mode")
        self.led_brightness = NIGHT_LED_BRIGHTNESS
        self.screen_brightness = NIGHT_SCREEN_BRIGHTNESS

        # Ensure display is on
        macropad.display_sleep = False

        macropad.pixels.brightness = self.led_brightness
        macropad.pixels.show()
        macropad.display.brightness = self.screen_brightness
        macropad.display.refresh()

        if neokey_manager:
            neokey_manager.set_brightness(self.led_brightness)

    def set_off_mode(self, macropad, neokey_manager=None):
        """Turn off all LEDs and screen.

        Args:
            macropad: MacroPad instance.
            neokey_manager: Optional NeoKeyManager instance.
        """
        print("Setting OFF mode")
        self.led_brightness = OFF_LED_BRIGHTNESS
        self.screen_brightness = OFF_SCREEN_BRIGHTNESS

        # Turn off LEDs
        macropad.pixels.brightness = self.led_brightness
        macropad.pixels.show()

        # Actually turn off the display (not just dim it)
        macropad.display_sleep = True

        if neokey_manager:
            neokey_manager.set_brightness(self.led_brightness)

    def turn_display_on(self, macropad):
        """Turn the display back on (wake from display_sleep).

        Args:
            macropad: MacroPad instance.
        """
        macropad.display_sleep = False
        macropad.display.brightness = self.screen_brightness
        macropad.display.refresh()


def icon_legend(icon_name):
    """Readable name for an icon: "volume_up" -> "Volume Up"."""
    return " ".join(word[:1].upper() + word[1:] for word in icon_name.split("_"))


def macro_legend(macro):
    """Title bar text for a macro: its legend, else label, else icon name.

    Args:
        macro: (color, label, sequence[, icon[, legend]]) tuple.

    Returns:
        Legend text, or "" for a key with nothing to show.
    """
    if len(macro) > 4 and macro[4]:
        return macro[4]
    if macro[1].strip():
        return macro[1].strip()
    if len(macro) > 3 and macro[3]:
        return icon_legend(macro[3])
    return ""


class TitleText:
    """Decides what the title bar says: a recent key's legend or the app name.

    A legend shows for `duration` seconds after a press, then the title goes
    back to the app name (with " [!]" while the NeoKey is disconnected).
    """

    def __init__(self, duration=LEGEND_TIME):
        self.duration = duration
        self._legend = ""
        self._until = 0

    def show_legend(self, legend, now):
        """Show a legend for `duration` seconds; empty legends are ignored."""
        if legend:
            self._legend = legend
            self._until = now + self.duration

    def clear(self):
        """Drop any legend (e.g. after switching apps)."""
        self._legend = ""

    def text(self, app_name, neokey_ok, now):
        """The text the title bar should show right now."""
        if self._legend and now < self._until:
            return self._legend
        self._legend = ""
        return app_name if neokey_ok else app_name + " [!]"


class App:
    """Represents a macro application with key bindings.

    Attributes:
        name: Application name displayed on screen.
        macros: List of macro definitions for each key. Each is
            (color, label, sequence) with optional 4th and 5th items: an
            icon name from icons.py, and a legend for the title bar.
        icons: Sprite sheet tile for each of the 12 keys (0 = no icon).
        legends: Title bar text shown when each key (0-11, 12 = encoder
            button) is pressed; "" shows nothing.
        neokeys: Macro sequence for each of the 4 NeoKey buttons while this
            app is active (defaults unless the file sets "neokeys").
        neokey_colors: LED color for each NeoKey button while this app is
            active (NEOKEY_COLOR unless the file sets "neokey_colors").
        neokey_legends: Title bar text for each NeoKey button
            (DEFAULT_NEOKEY_LEGENDS unless the file sets "neokey_legends").
    """

    def __init__(self, appdata):
        """Initialize App from macro file data.

        Args:
            appdata: Dictionary with 'name' and 'macros' keys, and optionally
                'neokeys' (up to 4 sequences), 'neokey_colors' (up to 4
                colors) and 'neokey_legends' (up to 4 strings), left to
                right; None keeps the default.
        """
        self.name = appdata["name"]
        self.macros = appdata["macros"]
        self.icons = [0] * 12
        self.legends = [macro_legend(macro) for macro in self.macros[:13]]
        self.legends += [""] * (13 - len(self.legends))

        self.neokey_legends = list(DEFAULT_NEOKEY_LEGENDS)
        for i, legend in enumerate(appdata.get("neokey_legends", [])[:4]):
            if legend is not None:
                self.neokey_legends[i] = legend

        self.neokeys = list(DEFAULT_NEOKEY_SEQUENCES)
        for i, sequence in enumerate(appdata.get("neokeys", [])[:4]):
            if sequence is not None:
                self.neokeys[i] = sequence

        self.neokey_colors = [NEOKEY_COLOR] * 4
        for i, color in enumerate(appdata.get("neokey_colors", [])[:4]):
            if color is not None:
                self.neokey_colors[i] = color

        for i, macro in enumerate(self.macros[:12]):
            if len(macro) > 3 and macro[3]:
                tile = ICON_INDEX.get(macro[3])
                if tile is None:
                    print(f"Unknown icon '{macro[3]}' in {self.name}, key {i}")
                else:
                    self.icons[i] = tile

    def switch(self, macropad, group, title_at_bottom=False, neokey_manager=None):
        """Switch to this application.

        Updates display labels, icons and LED colors for all keys.

        Args:
            macropad: MacroPad instance.
            group: DisplayIO group from setup_display().
            title_at_bottom: Where the title bar currently is.
            neokey_manager: Optional NeoKeyManager, to set its key colors.
        """
        if neokey_manager:
            neokey_manager.set_colors(self.neokey_colors)

        group[13].text = self.name

        for i in range(12):
            if i < len(self.macros):
                macropad.pixels[i] = self.macros[i][0]
                group[i].text = self.macros[i][1]
            else:
                macropad.pixels[i] = 0
                group[i].text = ""
            group[ICON_GROUP_START + i][0] = self.icons[i]

        apply_title_position(
            group, macropad.display.width, macropad.display.height, title_at_bottom
        )

        macropad.keyboard.release_all()
        macropad.consumer_control.release()
        macropad.mouse.release_all()
        macropad.stop_tone()
        macropad.pixels.show()
        macropad.display.refresh()


def load_apps(macro_folder):
    """Load all macro applications from folder.

    Args:
        macro_folder: Path to folder containing .py macro files.

    Returns:
        List of App instances.
    """
    apps = []
    files = os.listdir(macro_folder)
    files.sort()

    for filename in files:
        if filename.endswith(".py") and not filename.startswith("._"):
            try:
                module = __import__(macro_folder + "/" + filename[:-3])
                apps.append(App(module.app))
            except (
                SyntaxError,
                ImportError,
                AttributeError,
                KeyError,
                NameError,
                IndexError,
                TypeError,
            ) as err:
                print(f"ERROR in {filename}")
                import traceback

                traceback.print_exception(err)

    return apps


def key_label_position(key_index, width, height, title_at_bottom=False):
    """Anchor point for a key label in the 3x4 grid.

    Args:
        key_index: Key number (0-11).
        width: Display width in pixels.
        height: Display height in pixels.
        title_at_bottom: True if the title bar is at the bottom, which moves
            the grid up to make room.

    Returns:
        (x, y) anchored position; labels are anchored at their bottom edge.
    """
    column = key_index % 3
    row = key_index // 3
    bottom = height - 1 - (3 - row) * KEY_ROW_HEIGHT
    if title_at_bottom:
        bottom -= KEY_GRID_SHIFT
    return ((width - 1) * column / 2, bottom)


def key_cell_layout(key_index, text, has_icon, width, height, title_at_bottom=False):
    """Where a key's label (and icon, if any) go.

    Without an icon, labels keep the classic layout: left, centered and
    right-aligned columns. With an icon, the icon and text are laid out as
    one block (icon, gap, text) aligned the same way, with the icon sitting
    on the text baseline.

    Args:
        key_index: Key number (0-11).
        text: The key's label text.
        has_icon: Whether the key shows an icon.
        width: Display width in pixels.
        height: Display height in pixels.
        title_at_bottom: Where the title bar is.

    Returns:
        (anchor_point, anchored_position, icon_xy) for the label; icon_xy is
        the icon's top-left corner, or None without an icon.
    """
    column = key_index % 3
    x, bottom = key_label_position(key_index, width, height, title_at_bottom)
    if not has_icon:
        return ((column / 2, 1.0), (x, bottom), None)

    # Last glyph column is blank spacing, so it doesn't count toward width
    text_width = FONT_WIDTH * len(text) - 1 if text else -ICON_GAP
    block_width = ICON_SIZE + ICON_GAP + text_width
    if column == 0:
        left = 0
    elif column == 1:
        left = (width - block_width) // 2
    else:
        left = width - block_width

    # Capitals occupy rows bottom-10..bottom-3 of a label anchored at bottom;
    # the icon shares their baseline and stands one pixel taller.
    icon_xy = (left, bottom - ICON_SIZE - 2)
    return ((0, 1.0), (left + ICON_SIZE + ICON_GAP, bottom), icon_xy)


def build_icon_sheet():
    """Build the icon sprite sheet from icons.py.

    Returns:
        (bitmap, palette): one ICON_SIZE-square tile per icon, in
        ICON_INDEX order, after a blank tile 0.
    """
    bitmap = displayio.Bitmap(ICON_SIZE * (len(ICON_INDEX) + 1), ICON_SIZE, 2)
    for name, tile in ICON_INDEX.items():
        for y, row in enumerate(icons.ICONS[name]):
            for x, pixel in enumerate(row):
                if pixel == "#":
                    bitmap[tile * ICON_SIZE + x, y] = 1

    palette = displayio.Palette(2)
    palette[0] = 0x000000
    palette[1] = 0xFFFFFF
    palette.make_transparent(0)
    return bitmap, palette


def title_bar_y(height, title_at_bottom=False):
    """Top edge of the title bar background."""
    return height - TITLE_BAR_HEIGHT if title_at_bottom else 0


def title_label_y(height, title_at_bottom=False):
    """Anchored y of the title text, keeping it centered in its bar."""
    return title_bar_y(height, title_at_bottom) - 2


def apply_title_position(group, width, height, title_at_bottom):
    """Lay out the title bar (top or bottom) and every key's label and icon.

    Positions are set absolutely (not nudged) because a label snaps back to
    its anchored_position whenever its text changes. Call again after
    changing key text or icons.

    Args:
        group: DisplayIO group from setup_display().
        width: Display width in pixels.
        height: Display height in pixels.
        title_at_bottom: True to put the title bar at the bottom.
    """
    for key_index in range(12):
        key_label = group[key_index]
        icon = group[ICON_GROUP_START + key_index]
        anchor_point, position, icon_xy = key_cell_layout(
            key_index, key_label.text, icon[0] != 0, width, height, title_at_bottom
        )
        key_label.anchor_point = anchor_point
        key_label.anchored_position = position
        if icon_xy:
            icon.x, icon.y = icon_xy

    group[12].y = title_bar_y(height, title_at_bottom)

    # Keep the scrolling title's horizontal position; only move it vertically
    title = group[13]
    scroll_x = title.x
    title.anchored_position = (width // 2, title_label_y(height, title_at_bottom))
    title.x = scroll_x


class TitleBarSwapper:
    """Alternates the title bar between top and bottom to prevent burn-in.

    Attributes:
        interval: Seconds between swaps.
        at_bottom: Whether the title bar is currently at the bottom.
    """

    def __init__(self, interval, now):
        """Initialize with the title bar at the top.

        Args:
            interval: Seconds between swaps.
            now: Current time, used as the start of the first interval.
        """
        self.interval = interval
        self.at_bottom = False
        self._last_swap = now

    def update(self, now, group, width, height):
        """Swap the title bar if the interval has passed.

        Args:
            now: Current time in seconds.
            group: DisplayIO group from setup_display().
            width: Display width in pixels.
            height: Display height in pixels.

        Returns:
            True if the layout changed (the display needs a refresh).
        """
        if now - self._last_swap < self.interval:
            return False
        self._last_swap = now
        self.at_bottom = not self.at_bottom
        apply_title_position(group, width, height, self.at_bottom)
        return True


def setup_display(macropad):
    """Create and configure the display layout.

    Args:
        macropad: MacroPad instance.

    Returns:
        DisplayIO group with all labels configured.
    """
    group = displayio.Group()
    width = macropad.display.width
    height = macropad.display.height

    # Create labels for 12 keys (3x4 grid)
    for key_index in range(12):
        group.append(
            label.Label(
                terminalio.FONT,
                text="",
                color=0xFFFFFF,
                anchored_position=key_label_position(key_index, width, height),
                anchor_point=((key_index % 3) / 2, 1.0),
            )
        )

    # App name background
    group.append(Rect(0, title_bar_y(height), width, TITLE_BAR_HEIGHT, fill=0xFFFFFF))

    # App name label
    group.append(
        label.Label(
            terminalio.FONT,
            text="",
            color=0x000000,
            anchored_position=(width // 2, title_label_y(height)),
            anchor_point=(0.5, -0.2),
        )
    )

    # One icon slot per key; App.switch() picks the tile, layout places it
    sheet, palette = build_icon_sheet()
    for _ in range(12):
        group.append(
            displayio.TileGrid(
                sheet,
                pixel_shader=palette,
                width=1,
                height=1,
                tile_width=ICON_SIZE,
                tile_height=ICON_SIZE,
                default_tile=0,
            )
        )

    return group


def animate_label(label_obj, last_move_time, macropad, speed=5):
    """Animate label scrolling across screen.

    Args:
        label_obj: Label object to animate.
        last_move_time: Timestamp of last movement.
        macropad: MacroPad instance.
        speed: Pixels to move per second. Default is 5.

    Returns:
        Updated last_move_time.
    """
    current_time = time.time()
    if current_time - last_move_time >= 1:
        label_obj.x += speed
        if label_obj.x > macropad.display.width:
            label_obj.x = -label_obj.bounding_box[2]
        macropad.display.refresh()
        return current_time
    return last_move_time


def tap_sequence(sequence, macropad):
    """Send a macro sequence as one quick press-and-release.

    Accepts the same items as MacroPad key macros: keycodes (negative to
    release early), floats (delay), strings (typed) and [consumer codes].
    Only the keys this sequence pressed are released, so keys held on the
    MacroPad stay held.

    Args:
        sequence: List of macro actions.
        macropad: MacroPad instance.
    """
    for item in sequence:
        if isinstance(item, int):
            if item >= 0:
                macropad.keyboard.press(item)
            else:
                macropad.keyboard.release(-item)
        elif isinstance(item, float):
            time.sleep(item)
        elif isinstance(item, str):
            macropad.keyboard_layout.write(item)
        elif isinstance(item, list):
            for code in item:
                if isinstance(code, int):
                    macropad.consumer_control.send(code)
                elif isinstance(code, float):
                    time.sleep(code)

    for item in sequence:
        if isinstance(item, int) and item >= 0:
            macropad.keyboard.release(item)


def handle_neokey_buttons(
    debouncers, neokey_manager, macropad, wake_only=False, sequences=None
):
    """Process NeoKey button presses.

    Args:
        debouncers: List of Debouncer instances.
        neokey_manager: NeoKeyManager instance.
        macropad: MacroPad instance.
        wake_only: If True, detect presses but don't send anything (the
            press is only waking the display).
        sequences: Macro sequence for each of the 4 buttons; defaults to
            DEFAULT_NEOKEY_SEQUENCES. Pages can override these (App.neokeys).

    Returns:
        List of the buttons (0-3) pressed this loop; empty if none.
    """
    if sequences is None:
        sequences = DEFAULT_NEOKEY_SEQUENCES
    pressed = []
    keys = neokey_manager.get_keys()

    for i in range(4):
        debouncers[i].update(keys[i])

        if debouncers[i].is_pressed():
            pressed.append(i)
            if not wake_only:
                tap_sequence(sequences[i], macropad)

    return pressed


def execute_macro_sequence(
    sequence,
    pressed,
    key_number,
    macropad,
    display_manager,
    apps,
    app_index,
    neokey_manager=None,
):
    """Execute a macro key sequence.

    Args:
        sequence: List of macro actions (keycodes, delays, strings, dicts).
        pressed: True if key pressed, False if released.
        key_number: Index of the key (0-12).
        macropad: MacroPad instance.
        display_manager: DisplayManager instance.
        apps: List of all App instances.
        app_index: Current app index.
        neokey_manager: Optional NeoKeyManager instance.

    Returns:
        Updated activity timestamp.
    """
    start_time = time.time()

    if pressed:
        if key_number < 12:
            macropad.pixels[key_number] = KEY_PRESS_COLOR
            macropad.pixels.show()

        for item in sequence:
            if isinstance(item, int):
                if item >= 0:
                    macropad.keyboard.press(item)
                else:
                    macropad.keyboard.release(-item)
            elif isinstance(item, float):
                time.sleep(item)
            elif isinstance(item, str):
                macropad.keyboard_layout.write(item)
            elif isinstance(item, list):
                for code in item:
                    if isinstance(code, int):
                        macropad.consumer_control.release()
                        macropad.consumer_control.press(code)
                    elif isinstance(code, float):
                        time.sleep(code)
            elif isinstance(item, dict):
                handle_special_macro(item, macropad, display_manager, neokey_manager)
    else:
        # Release pressed keys/buttons
        for item in sequence:
            if isinstance(item, int) and item >= 0:
                macropad.keyboard.release(item)
            elif isinstance(item, dict):
                if "buttons" in item and item["buttons"] >= 0:
                    macropad.mouse.release(item["buttons"])
                elif "tone" in item:
                    macropad.stop_tone()

        macropad.consumer_control.release()

        if key_number < 12:
            macropad.pixels[key_number] = apps[app_index].macros[key_number][0]
            macropad.pixels.show()

    return start_time


def handle_special_macro(item, macropad, display_manager, neokey_manager=None):
    """Handle special macro commands (brightness, modes, etc).

    Args:
        item: Dictionary with special commands.
        macropad: MacroPad instance.
        display_manager: DisplayManager instance.
        neokey_manager: Optional NeoKeyManager instance.
    """
    if "test_string" not in item:
        return

    command = item["test_string"]

    # LED brightness controls (both MacroPad and NeoKey)
    if "increase_brightness" in command:
        display_manager.adjust_led_brightness(0.1, macropad, neokey_manager)
    elif "decrease_brightness" in command:
        display_manager.adjust_led_brightness(-0.1, macropad, neokey_manager)

    # Screen brightness controls (OLED only)
    elif "increase_screen_brightness" in command:
        display_manager.adjust_screen_brightness(0.1, macropad)
    elif "decrease_screen_brightness" in command:
        display_manager.adjust_screen_brightness(-0.1, macropad)

    # Preset modes
    elif "normal_mode" in command:
        display_manager.set_normal_mode(macropad, neokey_manager)
    elif "night_mode" in command:
        display_manager.set_night_mode(macropad, neokey_manager)
    elif "off_mode" in command:
        display_manager.set_off_mode(macropad, neokey_manager)


class WakeGate:
    """Decides which key events act and which only wake the display.

    A press that arrives while the display is asleep only wakes it, and the
    matching release of that key is ignored too, so no macro fires blind.
    Key numbers 0-11 are MacroPad keys; 12 is the encoder button.
    """

    def __init__(self):
        self._wake_only_keys = set()

    def should_act(self, key_number, pressed, is_asleep):
        """Record a key event and say whether it should run its macro.

        Args:
            key_number: Index of the key (0-12).
            pressed: True for press, False for release.
            is_asleep: Whether the display was asleep before this event.

        Returns:
            True if the event should run its macro.
        """
        if pressed:
            if is_asleep:
                self._wake_only_keys.add(key_number)
                return False
            return True

        if key_number in self._wake_only_keys:
            self._wake_only_keys.discard(key_number)
            return False
        return True


def encoder_app_index(app_index, delta, num_apps, is_asleep):
    """Work out the app to show after the encoder turns.

    Args:
        app_index: Current app index.
        delta: Encoder position change since last check.
        num_apps: Number of loaded apps.
        is_asleep: Whether the display is asleep (turning only wakes it).

    Returns:
        New app index.
    """
    if is_asleep:
        return app_index
    return (app_index + delta) % num_apps


def main():
    """Initialize hardware and run the main loop forever."""
    # INITIALIZATION -----------------------

    # Initialize crash logger FIRST, before anything else
    crash_logger = CrashLogger()
    crash_logger.log_event("=== BOOT: System starting ===")

    print("Initializing MacroPad...")
    macropad = MacroPad()
    macropad.display.auto_refresh = False
    macropad.pixels.auto_write = False
    macropad.display.brightness = INITIAL_SCREEN_BRIGHTNESS
    macropad.pixels.brightness = INITIAL_LED_BRIGHTNESS

    # Initialize NeoKey with resilience
    print("Initializing NeoKey...")
    try:
        i2c_bus = board.I2C()
        neokey_manager = NeoKeyManager(i2c_bus, brightness=INITIAL_LED_BRIGHTNESS)
        crash_logger.log_event("NeoKey initialized successfully")
    except Exception as e:
        crash_logger.log_crash(e, "During NeoKey initialization")
        # Continue without NeoKey
        neokey_manager = None
        print(f"NeoKey initialization failed, continuing without it: {e}")

    # Set up display
    group = setup_display(macropad)
    macropad.display.root_group = group

    # Load macro applications
    print("Loading macro applications...")
    apps = load_apps(MACRO_FOLDER)

    if not apps:
        group[13].text = "NO MACRO FILES"
        macropad.display.refresh()
        while True:
            pass

    # Initialize state
    display_manager = DisplayManager(INITIAL_LED_BRIGHTNESS, INITIAL_SCREEN_BRIGHTNESS)
    neokey_debouncers = [Debouncer() for _ in range(4)]
    wake_gate = WakeGate()

    last_position = macropad.encoder
    last_encoder_switch = macropad.encoder_switch_debounced.pressed
    activity_time = time.time()
    last_animation_time = activity_time
    title_swapper = TitleBarSwapper(TITLE_SWAP_INTERVAL, activity_time)
    title_text = TitleText()

    def update_title():
        """Show the right title text now (legend or app name)."""
        neokey_ok = neokey_manager is None or neokey_manager.is_connected
        desired = title_text.text(apps[app_index].name, neokey_ok, time.monotonic())
        if group[13].text != desired:
            group[13].text = desired
            if not display_manager.is_asleep:
                macropad.display.refresh()

    app_index = 0
    apps[app_index].switch(
        macropad, group, title_swapper.at_bottom, neokey_manager
    )

    print("Starting main loop...")

    # MAIN LOOP ----------------------------

    try:
        while True:
            # Handle NeoKey buttons
            try:
                if neokey_manager:
                    was_asleep = display_manager.is_asleep
                    pressed_neokeys = handle_neokey_buttons(
                        neokey_debouncers,
                        neokey_manager,
                        macropad,
                        wake_only=was_asleep,
                        sequences=apps[app_index].neokeys,
                    )
                    if pressed_neokeys:
                        activity_time = display_manager.wake_display(
                            macropad, neokey_manager
                        )
                        if not was_asleep:
                            title_text.show_legend(
                                apps[app_index].neokey_legends[pressed_neokeys[-1]],
                                time.monotonic(),
                            )
                            update_title()
            except Exception as e:
                crash_logger.log_crash(e, "In handle_neokey_buttons()")
                print(f"NeoKey button handling error: {e}")
                # Continue without NeoKey functionality

            # Animate app name
            last_animation_time = animate_label(
                group[13], last_animation_time, macropad
            )

            # Move title bar top<->bottom periodically to prevent burn-in.
            # While asleep the move still happens; wake_display() refreshes.
            if (
                title_swapper.update(
                    time.time(),
                    group,
                    macropad.display.width,
                    macropad.display.height,
                )
                and not display_manager.is_asleep
            ):
                macropad.display.refresh()

            # Manage sleep
            display_manager.manage_sleep(
                activity_time, SLEEP_TIME, macropad, neokey_manager
            )

            # Title: recent key legend, else app name (+ [!] if NeoKey lost)
            update_title()

            # Handle encoder rotation (only wakes if asleep)
            position = macropad.encoder
            if position != last_position:
                new_index = encoder_app_index(
                    app_index,
                    position - last_position,
                    len(apps),
                    display_manager.is_asleep,
                )
                if new_index != app_index:
                    app_index = new_index
                    title_text.clear()
                    apps[app_index].switch(
                        macropad, group, title_swapper.at_bottom, neokey_manager
                    )
                last_position = position
                activity_time = display_manager.wake_display(macropad, neokey_manager)

            # Handle encoder button
            macropad.encoder_switch_debounced.update()
            encoder_switch = macropad.encoder_switch_debounced.pressed

            if encoder_switch != last_encoder_switch:
                last_encoder_switch = encoder_switch
                key_number = 12
                pressed = encoder_switch
            else:
                event = macropad.keys.events.get()
                if not event:
                    continue
                key_number = event.key_number
                pressed = event.pressed

            # Any press/release wakes the display, even on unmapped keys
            act = wake_gate.should_act(key_number, pressed, display_manager.is_asleep)
            activity_time = display_manager.wake_display(macropad, neokey_manager)

            if not act or key_number >= len(apps[app_index].macros):
                continue

            if pressed:
                title_text.show_legend(
                    apps[app_index].legends[key_number], time.monotonic()
                )
                update_title()

            # Execute macro sequence
            try:
                sequence = apps[app_index].macros[key_number][2]
                activity_time = execute_macro_sequence(
                    sequence,
                    pressed,
                    key_number,
                    macropad,
                    display_manager,
                    apps,
                    app_index,
                    neokey_manager,
                )
            except Exception as e:
                crash_logger.log_crash(
                    e,
                    f"In execute_macro_sequence(), key={key_number}, app={apps[app_index].name}",
                )
                print(f"Macro execution error: {e}")

    except KeyboardInterrupt:
        crash_logger.log_event("=== SHUTDOWN: KeyboardInterrupt received ===")
        print("\nShutdown requested")
        raise

    except Exception as e:
        # Catch any uncaught exception in main loop
        crash_logger.log_crash(e, "UNCAUGHT EXCEPTION in main loop")
        print(f"\n!!! FATAL ERROR !!!")
        print(f"Exception: {type(e).__name__}: {e}")
        print(f"Crash logged to {CRASH_LOG_FILE}")
        print("Please check the log file for details")

        # Try to show error on display
        try:
            group[13].text = "CRASHED - SEE LOG"
            macropad.display.refresh()
        except:
            pass

        # Keep display showing error
        while True:
            time.sleep(1)


# code.py runs as __main__ on CircuitPython; tests import it without running.
if __name__ == "__main__":
    main()
