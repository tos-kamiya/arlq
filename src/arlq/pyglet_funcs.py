import locale
import math
import os
import sys
import time
from functools import wraps
from pathlib import Path
from typing import Optional


def _prepare_x11_locale() -> None:
    """Keep Pyglet's X11 window properties usable in the C locale.

    Pyglet selects its X11 title-property encoding from the process locale.
    With ``LC_ALL=C`` it uses the legacy STRING property, which some window
    managers display as an empty title.  The C.UTF-8 locale is sufficient for
    Pyglet's X11 UTF-8 property path and does not change the UI language
    selected by :mod:`arlq.i18n` (that is resolved before this module loads).
    """
    if sys.platform != "linux":
        return

    try:
        encoding = locale.getlocale(locale.LC_CTYPE)[1]
        if encoding and encoding.upper().replace("-", "") == "UTF8":
            return
        for candidate in ("C.UTF-8", "C.utf8"):
            try:
                locale.setlocale(locale.LC_CTYPE, candidate)
                return
            except locale.Error:
                continue
    except (locale.Error, IndexError):
        pass


_prepare_x11_locale()

import pyglet
if "PYGLET_DEBUG_GL" not in os.environ:
    pyglet.options["debug_gl"] = False
from pyglet.window import key as pgkey
from pyglet.window import mouse as pgmouse

from . import defs as d
from . import display as ui_display
from .__about__ import __version__
from .arlq import barrier_lp_damage
from .i18n import t as tr
from .pathfinding import find_path
from .pyglet_settings import PygletSettingsMixin
from .settings import (
    DEFAULT_AUTO_REPEAT_STOP_ENABLED,
    DEFAULT_FIELD_OF_VIEW,
    DEFAULT_GAMEPAD_HELP_BUTTON,
    DEFAULT_GAMEPAD_PREVIEW_BUTTON,
    DEFAULT_GAMEPAD_PREVIEW_MODE,
    DEFAULT_GAMEPAD_TRAIL_BUTTON,
    DEFAULT_KEY_REPEAT_INTERVAL,
    DEFAULT_TWO_FLOOR_VIEW_ENABLED,
    DEFAULT_UI_SCALE,
    FIELD_OF_VIEW_CHOICES,
    GAMEPAD_BUTTONS,
    KEY_REPEAT_CHOICES,
    MAX_UI_SCALE,
    MIN_UI_SCALE,
    UI_SCALE_CHOICES,
    auto_repeat_stop_enabled,
    combat_effect_seconds,
    field_of_view,
    field_of_view_label,
    floor_transition_seconds,
    gamepad_bindings,
    gamepad_bindings_settings,
    gamepad_trail_button,
    idle_bob_enabled,
    load_settings,
    move_glide_enabled,
    two_floor_view_enabled,
    save_settings,
    settings_path,
    ui_scale,
    valid_field_of_view,
    valid_key_repeat_interval,
)
from .settings import (
    gamepad_button_label as _gamepad_button_label,
)
from .settings import (
    next_gamepad_button as _next_gamepad_button,
)
from .treasure_particles import (
    CONFETTI_COLORS,
    CONFETTI_TICKS_PER_SECOND,
    IRIS_SPARKLE_FRAMES,
    IRIS_SPARKLE_SECONDS,
    SPARKLE_TICKS_PER_SECOND,
    confetti_cells,
    confetti_dots,
    iris_v2_beside,
    iris_sparkle_cells,
    iris_sparkle_frame,
    sparkle_cells,
    sparkle_frame,
)

_FONT_GLYPH_METRICS = {}
_FONT_METRIC_SAMPLE = "".join(chr(codepoint) for codepoint in range(32, 127))


def _font_glyph_metrics(font_name: str, size: int, weight: str) -> tuple[int, int, int]:
    """Return cached glyph bounds and line height for resize-time font fitting."""
    key = (font_name, size, weight)
    metrics = _FONT_GLYPH_METRICS.get(key)
    if metrics is None:
        font = pyglet.font.load(font_name, size=size, weight=weight)
        glyphs = font.get_glyphs(_FONT_METRIC_SAMPLE)
        if isinstance(glyphs, tuple):
            glyphs = glyphs[0]
        metrics = (
            max(max(glyph.advance, glyph.width) for glyph in glyphs),
            max(glyph.height for glyph in glyphs),
            font.ascent - font.descent,
        )
        _FONT_GLYPH_METRICS[key] = metrics
    return metrics


def _braille_dots(char: str):
    """Yield the two-column, four-row dot positions of a braille character."""
    bits = ((1, 8), (2, 16), (4, 32), (64, 128))
    pattern = ord(char) - 0x2800
    return ((column, row) for row, pair in enumerate(bits)
            for column, bit in enumerate(pair) if pattern & bit)


def _menu_method(method):
    """Keep menu text metrics stable while the resizable game view changes."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        was_active = self._menu_active
        self._menu_active = True
        self._menu_hover_index = None
        self._menu_icon_records = []
        if not was_active:
            self._menu_text_records = []
            self._path_hover_cell = None
        try:
            return method(self, *args, **kwargs)
        finally:
            self._menu_active = was_active
            if not was_active and self._menu_font_resize_pending:
                self._menu_font_resize_pending = False
                self._select_font_size()

    return wrapped

# RGB colors corresponding to terminal color names
CI_RED = 1
CI_GREEN = 2
CI_YELLOW = 3
CI_BLUE = 4
CI_MAGENTA = 5
CI_CYAN = 6

# Color mapping for the GUI renderer
COLOR_MAP = {
    CI_RED: (220, 82, 82),
    CI_GREEN: (104, 196, 128),
    CI_YELLOW: (244, 190, 78),
    CI_BLUE: (92, 154, 224),
    CI_MAGENTA: (188, 104, 174),
    CI_CYAN: (92, 190, 196),
    "default": (226, 230, 238),
}
_TONE_INDEX = {
    "red": CI_RED,
    "green": CI_GREEN,
    "yellow": CI_YELLOW,
    "blue": CI_BLUE,
    "magenta": CI_MAGENTA,
    "cyan": CI_CYAN,
}

BACKGROUND = (12, 14, 18)
FOG = (22, 25, 31)
FLOOR = (31, 38, 48)
WALL = (67, 73, 84)
VISIBLE_FLOOR = (43, 52, 65)
VISIBLE_WALL = (86, 96, 111)
REACHABLE_CELL_COLOR = (91, 129, 180)
STRENGTH_COLUMN_BG = (30, 34, 48)
STRENGTH_COLUMN_PADDING = 4
FIELD_SIDEBAR_GAP = 1

CELL_SIZE_Y = 20
CELL_SIZE_X = 13
FONT_WIDTH_RATIO = 0.95
FONT_HEIGHT_RATIO = 0.87
MESSAGE_FONT_SIZE_SCALE = 0.95
# Two-floor view: two floors share one row; the floor the player is
# not on is drawn at this brightness.
FLOOR_PAIR_FIELD_ROWS = 2 * d.FIELD_HEIGHT - 1
FLOOR_PAIR_DIM = 0.55
MENU_ROW_SPACING = 1.2
MOUSE_CURSOR_SECONDS = 3.0
MOUSE_MOVE_INTERVAL = 0.2

GAMEPAD_CONTROLLER_ATTRIBUTES = (
    "a",
    "b",
    "x",
    "y",
    "leftshoulder",
    "rightshoulder",
    "back",
    "start",
    "guide",
    "leftstick",
    "rightstick",
    "lefttrigger",
    "righttrigger",
)
GAMEPAD_TRIGGER_BUTTONS = (11, 12)
GAMEPAD_TRIGGER_PRESS_THRESHOLD = 0.5


def _held_gamepad_buttons(controller) -> set[int]:
    """Return pressed standard buttons, treating analog triggers as digital."""
    if controller is None:
        return set()
    held = set()
    for index, attribute in enumerate(GAMEPAD_CONTROLLER_ATTRIBUTES):
        value = getattr(controller, attribute, False)
        if index in GAMEPAD_TRIGGER_BUTTONS:
            value = float(value or 0.0) >= GAMEPAD_TRIGGER_PRESS_THRESHOLD
        if value:
            held.add(index)
    return held


def _settings_path() -> Path:
    return settings_path()


def _load_settings() -> dict:
    return load_settings(_settings_path())


def load_ui_scale() -> float:
    """Load the saved GUI scale, falling back safely to the default."""
    return ui_scale(_load_settings())


def save_ui_scale(scale: float) -> None:
    """Persist the GUI scale in the user's platform configuration directory."""
    save_settings({"scale": scale}, _settings_path())


def save_key_repeat_interval(interval: Optional[float]) -> None:
    """Persist the GUI key repeat interval without discarding other settings."""
    save_settings(
        {"key_repeat_interval": valid_key_repeat_interval(interval)}, _settings_path()
    )


def load_auto_repeat_stop_enabled() -> bool:
    """Load whether automatic movement repeat should stop at game events."""
    return auto_repeat_stop_enabled(_load_settings())


def save_auto_repeat_stop_enabled(enabled: bool) -> None:
    """Persist the automatic repeat stop setting without discarding other settings."""
    save_settings({"auto_repeat_stop_enabled": bool(enabled)}, _settings_path())


def load_gamepad_bindings() -> tuple[Optional[int], Optional[int], str, Optional[int]]:
    """Load configurable gamepad mode-button bindings safely."""
    settings = _load_settings()
    return (*gamepad_bindings(settings), gamepad_trail_button(settings))


def save_gamepad_bindings(
    help_button: Optional[int],
    preview_button: Optional[int],
    preview_mode: str,
    trail_button: Optional[int],
) -> None:
    """Persist gamepad mode-button bindings without discarding other settings."""
    save_settings(
        {
            **gamepad_bindings_settings(help_button, preview_button, preview_mode),
            "gamepad_trail_button": trail_button,
        },
        _settings_path(),
    )

# Keys that map to a movement direction, shared by input_direction().
_DIRECTION_KEYS = {
    pgkey.UP: (0, -1),
    pgkey.W: (0, -1),
    pgkey.DOWN: (0, 1),
    pgkey.S: (0, 1),
    pgkey.LEFT: (-1, 0),
    pgkey.A: (-1, 0),
    pgkey.RIGHT: (1, 0),
    pgkey.D: (1, 0),
}

# Digit key constants are named "_1".."_9" in pyglet.window.key; build a
# lookup from key symbol to the digit character.
_DIGIT_KEYS = {getattr(pgkey, "_%d" % n): "%d" % n for n in range(1, 10)}


class PygletUI(PygletSettingsMixin):
    _courier_font_name = "Courier Prime"
    _map_font_name = _courier_font_name
    _map_font = None
    _hud_font = None
    supports_horizontal_view = False
    supports_fullscreen_toggle = False
    show_treasure_brackets = True
    show_core_brackets = True
    show_treasure_sparkles = True
    # Stage 7's win confetti as braille dots (the sprite GUI has its own).
    show_confetti_dots = True
    # A text cell shows one character, so a Stage 7 respawn "+" replaces the
    # stair under it; the sprite GUI draws the "+" over the stair.
    stairs_under_checkpoint = False
    dim_protected_hazards = True
    # Whether draw_floor_transition shows a still (and Settings offers its time).
    supports_floor_transition = False
    two_floor_view_enabled = DEFAULT_TWO_FLOOR_VIEW_ENABLED
    field_of_view = DEFAULT_FIELD_OF_VIEW
    # Two-floor view (docs/stage7-two-floor-view-spec.md): whether
    # the window is tall enough for two floors, the rows field drawing is
    # moved down by (for the lower floor and the status bar), and whether
    # colors are dimmed (for the floor the player is not on).
    _floor_pair_window = False
    _origin_rows = 0
    _dimmed_drawing = False
    # Whether the floor being drawn is the other floor of the pair, and the
    # row its floor label is on.
    _drawing_companion = False
    _floor_label_row = d.FIELD_HEIGHT - 1
    supports_idle_bob = False
    supports_move_glide = False

    def _initialize_state(self) -> None:
        """Initialize Python state before creating the window or loading settings."""
        self.window_width = None
        self.scale: float = 1
        self._text_overlay_group = None
        self._stage8_intro_cells = ()
        self._resize_redraw_pending = False
        self._menu_font_size = None
        self._menu_cell_size_x = CELL_SIZE_X
        self._menu_mouse_regions = []
        self._menu_hover_regions = []
        self._menu_hover_index = None
        self._menu_icon_records = []
        self._frame_drawable_cache = None
        self._reused_drawable_ids = set()
        self._text_width_cache: dict = {}
        self.controller = None
        self.gamepad_previous_direction = None
        self.gamepad_help_button = DEFAULT_GAMEPAD_HELP_BUTTON
        self.gamepad_preview_button = DEFAULT_GAMEPAD_PREVIEW_BUTTON
        self.gamepad_preview_mode = DEFAULT_GAMEPAD_PREVIEW_MODE
        self.gamepad_trail_button = DEFAULT_GAMEPAD_TRAIL_BUTTON
        self._next_trail_repeat_at = float("inf")
        self._gamepad_preview_held = False
        self._gamepad_preview_changed = False
        self._gamepad_pressed_buttons = set()
        self._gamepad_held_buttons: set[int] = set()
        self._path_stage_draw = None
        self.combat_effect_seconds = d.COMBAT_EFFECT_SECONDS
        self.floor_transition_seconds = d.FLOOR_TRANSITION_SECONDS
        self.idle_bob_enabled = d.IDLE_BOB_ENABLED
        self.move_glide_enabled = d.MOVE_GLIDE_ENABLED
        self._effect_player_pos: Optional[tuple[int, int]] = None
        self._treasure_sparkle_started: Optional[float] = None
        self._treasure_sparkle_cells: list[tuple[int, int]] = []
        self._sparkle_context = None
        self._win_confetti_started: Optional[float] = None
        self._win_confetti_cells: list[tuple[int, int]] = []

    def __init__(
        self,
        scale: Optional[float] = None,
        key_repeat_interval: Optional[float] = None,
        resizable: bool = False,
    ) -> None:
        self._initialize_state()
        # Field dimensions from defs
        self.field_width = d.FIELD_WIDTH
        self.field_height = d.FIELD_HEIGHT

        self.scale = self._valid_scale(load_ui_scale() if scale is None else scale)
        self.font_name = "monospace"
        fonts_dir = Path(__file__).with_name("fonts")
        for filename in ("CourierPrime-Regular.ttf", "CourierPrime-Bold.ttf"):
            pyglet.font.add_file(str(fonts_dir / filename))
        self._set_scaled_dimensions()

        self.window = pyglet.window.Window(
            width=self.window_width,
            height=self.window_height,
            caption=f"Arlq (Pyglet mix) v{__version__}",
            resizable=resizable,
        )
        self.window.set_mouse_visible(False)

        self._menu_active = False
        self._menu_font_resize_pending = False
        self._menu_text_records = []
        self._select_font_size()
        self._menu_scale = self.scale
        self._update_menu_metrics()

        self.batch = pyglet.graphics.Batch()
        self._tile_group = pyglet.graphics.Group(order=-1)
        self._drawables: list = []
        self._drawable_cache = {}
        self._drawable_use_counts = None

        self._closed = False
        self._key_queue: list = []
        self._replaying = False
        self._replay_cancelled = False
        self._replay_blocked_keys: set[int] = set()
        self._replay_blocked_buttons: set[int] = set()
        self._replay_blocked_direction = False
        self._stage_input_active = False
        self._path_hover_cell = None
        self._path_hover_dirty = False
        self._path_mouse_deadline = None
        self._mouse_move_target = None
        self._mouse_move_path = None
        self._next_mouse_move_at = 0.0
        self._mouse_expected_position = None
        self.input_was_mouse = False
        self.input_mouse_target = None
        self._path_group = pyglet.graphics.Group(order=1)
        self._keyboard_farthest_preview = False
        self._gamepad_preview_toggled = False
        self.floor_view_reset_requested = False
        self._f_key_held = False
        self._escape_key_held = False
        self.key_repeat_interval = self._valid_repeat_interval(
            _load_settings().get("key_repeat_interval", DEFAULT_KEY_REPEAT_INTERVAL)
            if key_repeat_interval is None else key_repeat_interval
        )
        self.auto_repeat_stop_enabled = load_auto_repeat_stop_enabled()
        self.combat_effect_seconds = combat_effect_seconds(_load_settings())
        self.floor_transition_seconds = floor_transition_seconds(_load_settings())
        self.idle_bob_enabled = idle_bob_enabled(_load_settings())
        self.move_glide_enabled = move_glide_enabled(_load_settings())
        self.two_floor_view_enabled = two_floor_view_enabled(_load_settings())
        self.field_of_view = field_of_view(_load_settings())
        (
            self.gamepad_help_button,
            self.gamepad_preview_button,
            self.gamepad_preview_mode,
            self.gamepad_trail_button,
        ) = load_gamepad_bindings()
        self._held_direction: Optional[tuple[int, int]] = None
        self._held_direction_keys: set[int] = set()
        self._held_shift_direction_keys: set[int] = set()
        self._next_repeat_at = 0.0
        self.input_was_repeat = False

        window = self.window
        window.push_handlers(on_mouse_press=self._menu_mouse_press,
                             on_mouse_motion=self._menu_mouse_motion)

        window.push_handlers(
            on_mouse_motion=self._path_mouse_motion,
            on_mouse_drag=self._path_mouse_drag,
            on_mouse_leave=self._path_mouse_leave,
            on_mouse_press=self._path_mouse_press,
        )

        @window.event
        def on_close():
            self._closed = True

        @window.event
        def on_resize(width, height):
            self._on_window_resize(width, height)

        @window.event
        def on_key_press(symbol, modifiers):
            if getattr(self, "_replaying", False):
                if symbol in (pgkey.Q, pgkey.ESCAPE):
                    self._replay_cancelled = True
                self._replay_blocked_keys.add(symbol)
                return pyglet.event.EVENT_HANDLED
            if symbol in self._replay_blocked_keys:
                return pyglet.event.EVENT_HANDLED
            if symbol == pgkey.ESCAPE:
                if self._escape_key_held:
                    return pyglet.event.EVENT_HANDLED
                self._escape_key_held = True
            if self._stage_input_active and symbol in _DIRECTION_KEYS:
                if symbol in self._held_direction_keys:
                    return
                self._held_direction_keys.add(symbol)
                if modifiers & pgkey.MOD_SHIFT:
                    self._held_shift_direction_keys.add(symbol)
            if self._stage_input_active and symbol == pgkey.F:
                if self._f_key_held:
                    return
                self._f_key_held = True
            self._key_queue.append((symbol, modifiers))
            if symbol == pgkey.ESCAPE:
                return pyglet.event.EVENT_HANDLED

        @window.event
        def on_key_release(symbol, modifiers):
            self._replay_blocked_keys.discard(symbol)
            if symbol == pgkey.ESCAPE:
                self._escape_key_held = False
            if symbol == pgkey.F:
                self._f_key_held = False
            was_held = symbol in self._held_direction_keys
            self._held_direction_keys.discard(symbol)
            self._held_shift_direction_keys.discard(symbol)
            if was_held and symbol in _DIRECTION_KEYS and not any(
                _DIRECTION_KEYS[key] == self._held_direction for key in self._held_direction_keys
            ):
                self._held_direction = None
                self._next_repeat_at = 0.0

        controllers = pyglet.input.get_controllers()
        controller = None
        if controllers:
            controller = controllers[0]
            try:
                controller.open()
            except Exception:
                controller = None
        self.controller = controller

        self._next_gamepad_repeat_at = 0.0
        self.map_mode = False
        self.shift_direction = False

    @staticmethod
    def _valid_scale(scale: float) -> float:
        scale = float(scale)
        if not math.isfinite(scale):
            return 1.0
        return min(MAX_UI_SCALE, max(MIN_UI_SCALE, scale))

    def _on_window_resize(self, width: int, height: int) -> None:
        """Track the drawable size; resizable frontends can refine this."""
        self.window_width = width
        self.window_height = height
        if self._menu_active:
            self._redraw_menu_text()

    def _handle_horizontal_view_key(self, symbol: int):
        """Handle Shift+Left/Right when a frontend supports horizontal viewing.

        Return a direction tuple to consume the key, or None to keep the
        default shifted-direction behavior.
        """
        return None

    _valid_repeat_interval = staticmethod(valid_key_repeat_interval)

    def set_key_repeat_interval(self, interval: Optional[float]) -> None:
        self.key_repeat_interval = self._valid_repeat_interval(interval)
        save_key_repeat_interval(self.key_repeat_interval)

    def set_auto_repeat_stop_enabled(self, enabled: bool) -> None:
        self.auto_repeat_stop_enabled = bool(enabled)
        save_auto_repeat_stop_enabled(self.auto_repeat_stop_enabled)

    def set_two_floor_view_enabled(self, enabled: bool) -> None:
        self.two_floor_view_enabled = bool(enabled)
        save_settings({"two_floor_view_enabled": self.two_floor_view_enabled},
                      _settings_path())

    def set_field_of_view(self, value: str) -> None:
        self.field_of_view = valid_field_of_view(value)
        save_settings({"field_of_view": self.field_of_view}, _settings_path())

    def set_combat_effect_seconds(self, seconds: float) -> None:
        self.combat_effect_seconds = combat_effect_seconds({"combat_effect_seconds": seconds})
        save_settings({"combat_effect_seconds": self.combat_effect_seconds}, _settings_path())

    def set_floor_transition_seconds(self, seconds: float) -> None:
        self.floor_transition_seconds = floor_transition_seconds(
            {"floor_transition_seconds": seconds}
        )
        save_settings({"floor_transition_seconds": self.floor_transition_seconds}, _settings_path())

    def set_idle_bob_enabled(self, enabled: bool) -> None:
        self.idle_bob_enabled = bool(enabled)
        save_settings({"idle_bob_enabled": self.idle_bob_enabled}, _settings_path())

    def set_move_glide_enabled(self, enabled: bool) -> None:
        self.move_glide_enabled = bool(enabled)
        save_settings({"move_glide_enabled": self.move_glide_enabled}, _settings_path())

    def set_gamepad_bindings(
        self,
        help_button: Optional[int],
        preview_button: Optional[int],
        preview_mode: str,
        trail_button: Optional[int],
    ) -> None:
        was_preview_active = self._gamepad_preview_held
        self._gamepad_preview_changed = False
        if help_button is not None and help_button == preview_button:
            preview_button = None
        self.gamepad_help_button = help_button
        self.gamepad_preview_button = preview_button
        self.gamepad_preview_mode = preview_mode
        self.gamepad_trail_button = gamepad_trail_button({
            **gamepad_bindings_settings(help_button, preview_button, preview_mode),
            "gamepad_trail_button": trail_button,
        })
        self._next_trail_repeat_at = float("inf")
        self._gamepad_preview_toggled = False
        self._gamepad_preview_held = False
        if was_preview_active:
            self._gamepad_preview_changed = True
            self.floor_view_reset_requested = True
        save_gamepad_bindings(help_button, preview_button, preview_mode, self.gamepad_trail_button)

    def _gamepad_is_connected(self) -> bool:
        controller = self.controller
        if controller is None:
            return False
        device = getattr(controller, "device", None)
        return bool(getattr(device, "connected", True))

    @staticmethod
    def _controller_direction(controller) -> tuple[int, int]:
        """Return a cardinal direction from a controller D-pad or left stick."""
        if controller is None:
            return (0, 0)

        dpad_x = getattr(controller, "dpadx", None)
        dpad_y = getattr(controller, "dpady", None)
        if dpad_x is None or dpad_y is None:
            dpad_x = int(bool(getattr(controller, "dpright", False))) - int(
                bool(getattr(controller, "dpleft", False))
            )
            dpad_y = int(bool(getattr(controller, "dpup", False))) - int(
                bool(getattr(controller, "dpdown", False))
            )
        dpad_x = float(dpad_x or 0.0)
        dpad_y = float(dpad_y or 0.0)
        if abs(dpad_x) > 0.5 or abs(dpad_y) > 0.5:
            if abs(dpad_x) > 0.5 and abs(dpad_y) > 0.5:
                return (0, 0)
            if abs(dpad_x) > 0.5:
                return (1 if dpad_x > 0 else -1, 0)
            return (0, -1 if dpad_y > 0 else 1)

        # Pyglet normalizes controller axes to [-1, 1]. Ignore small values so
        # stick drift does not move the player, and choose one axis for the
        # game's four-direction movement.
        x = float(getattr(controller, "leftx", 0.0) or 0.0)
        y = float(getattr(controller, "lefty", 0.0) or 0.0)
        if max(abs(x), abs(y)) < 0.5:
            return (0, 0)
        if abs(x) > abs(y):
            return (1 if x > 0 else -1, 0)
        # Controller stick Y axes increase downward, matching screen coordinates.
        return (0, 1 if y > 0 else -1)

    @property
    def supports_floor_pair_view(self) -> bool:
        # One floor when two do not fit on the screen.
        return self.two_floor_view_enabled and self._floor_pair_fits()

    @property
    def _draw_top(self) -> float:
        """Pixel y of the top of field row 0 for the current drawing."""
        if not self._origin_rows:
            return self.window_height
        return self.window_height - self._origin_rows * self.cell_size_y

    def _shown_field_rows(self) -> int:
        return FLOOR_PAIR_FIELD_ROWS if self._floor_pair_window else self.field_height

    def _floor_pair_fits(self) -> bool:
        """Whether a window tall enough for two floors fits on the screen."""
        screen = getattr(self.window, "screen", None)
        if self.window.fullscreen:
            return self.window.height >= (FLOOR_PAIR_FIELD_ROWS + 2) * self.cell_size_y
        if screen is None:
            return True
        return (FLOOR_PAIR_FIELD_ROWS + 2) * self.cell_size_y <= screen.height * 0.95

    def _set_floor_pair_window(self, enabled: bool) -> None:
        """Make the window tall enough for two floors, or back to one."""
        if enabled == self._floor_pair_window:
            return
        self._floor_pair_window = enabled
        self._origin_rows = 0
        self.window_height = (self._shown_field_rows() + 2) * self.cell_size_y
        if not self.window.fullscreen:
            self.window.set_size(self.window_width, self.window_height)
            self.window.dispatch_events()

    def _leave_floor_pair_view(self) -> None:
        """The stage is over: back to the one-floor window."""
        self._set_floor_pair_window(False)

    def _set_scaled_dimensions(self) -> None:
        self.cell_size_x = max(1, round(CELL_SIZE_X * self.scale))
        self.cell_size_y = max(1, round(CELL_SIZE_Y * self.scale))
        if self._map_font_name:
            width, size = self._font_width_for_height(
                self.cell_size_y, self._map_font_name, ("normal", "bold"), self.cell_size_x
            )
            self.cell_size_x = width
            self._map_font = self._map_font_name, size
        self.font_size = max(1, round(self.cell_size_y * FONT_HEIGHT_RATIO))
        self.strength_column_padding = max(1, round(STRENGTH_COLUMN_PADDING * self.scale))
        self.strength_column_width = 2 * self.cell_size_x + 2 * self.strength_column_padding
        self.field_pixel_width = (self.field_width + FIELD_SIDEBAR_GAP) * self.cell_size_x
        self.window_width = self.field_pixel_width + self.strength_column_width
        self.window_height = (self._shown_field_rows() + 2) * self.cell_size_y

    def _select_font_size(self) -> None:
        """Choose a font size that best fits measured glyphs inside a cell."""
        self.font_size = self._font_size_for_cells(
            self.cell_size_x, self.cell_size_y
        )
        if self._map_font_name:
            name = self._map_font_name
            self._hud_font = name, self._font_size_for_cells(
                self.cell_size_x, self.cell_size_y, font_name=name
            )

    def _font_width_for_height(
        self, height: int, font_name: str, weights: tuple[str, ...], fallback_width: int,
    ) -> tuple[int, int]:
        size = self._font_size_for_cells(None, height, font_name=font_name, weights=weights)
        try:
            width = max(_font_glyph_metrics(font_name, size, weight)[0] for weight in weights)
        except (AttributeError, OSError, RuntimeError, ValueError):
            width = fallback_width
        return max(1, math.ceil(width)), size

    def _font_size_for_cells(
        self, cell_size_x: Optional[float], cell_size_y: float, *,
        font_name: Optional[str] = None, weights: tuple[str, ...] = ("normal", "bold"),
    ) -> int:
        target_size_y = cell_size_y / FONT_HEIGHT_RATIO
        target_font_size = target_size_y
        if cell_size_x is not None:
            target_font_size = (cell_size_x / FONT_WIDTH_RATIO + target_size_y) / 2
        nominal_size = max(1, round(target_font_size))
        try:
            for size in range(nominal_size, 0, -1):
                glyph_width = 0
                glyph_height = 0
                for weight in weights:
                    width, height, line_height = _font_glyph_metrics(
                        font_name or self.font_name, size, weight
                    )
                    glyph_width = max(glyph_width, width)
                    glyph_height = max(glyph_height, height, line_height)
                if (cell_size_x is None or glyph_width <= cell_size_x) and glyph_height <= cell_size_y:
                    return size
        except Exception:
            # Keep the nominal size if this platform cannot expose glyph metrics.
            return nominal_size

        return 1

    def _update_menu_metrics(self) -> None:
        self._menu_cell_size_x = max(1, round(CELL_SIZE_X * self._menu_scale))
        self._menu_cell_size_y = max(1, round(CELL_SIZE_Y * self._menu_scale))
        if self._map_font_name:
            self._menu_cell_size_x, self._menu_font_size = self._font_width_for_height(
                self._menu_cell_size_y, self.font_name, ("normal", "bold"), self._menu_cell_size_x
            )
            return
        self._menu_font_size = self._font_size_for_cells(
            self._menu_cell_size_x, self._menu_cell_size_y
        )

    def set_scale(self, scale: float, save: bool = True) -> None:
        """Resize the GUI and its grid cells without changing gameplay."""
        self.scale = self._valid_scale(scale)
        self._menu_scale = self.scale
        self._update_menu_metrics()
        self._set_scaled_dimensions()
        self._prepare_window_resize()
        self._select_font_size()
        if self.window.fullscreen:
            self._on_window_resize(*self.window.get_size())
        else:
            self.window.set_size(self.window_width, self.window_height)
        self._update_minimum_window_size()
        # Process the resize immediately.  Otherwise the stage-selection
        # screen can be drawn with the old viewport until the next key event.
        self.window.dispatch_events()
        self._menu_font_resize_pending = False
        if save:
            save_ui_scale(self._menu_scale)

    def _update_minimum_window_size(self) -> None:
        """Hook for frontends that need to update resize constraints on scale changes."""

    def _prepare_window_resize(self) -> None:
        """Hook for frontends that need to clear constraints before a scale change."""

    def _display_color(self, color: tuple[int, ...]) -> tuple[int, ...]:
        if self.map_mode:
            value = round(color[0] * 0.299 + color[1] * 0.587 + color[2] * 0.114)
            color = (value, value, value, *color[3:])
        if self._dimmed_drawing:
            color = (*(round(c * FLOOR_PAIR_DIM) for c in color[:3]), *color[3:])
        return color

    def _dim_color(self, color: tuple[int, int, int]) -> tuple[int, int, int]:
        DIM_FACTOR = 2
        return (color[0] // DIM_FACTOR, color[1] // DIM_FACTOR, color[2] // DIM_FACTOR)

    def _tone_color(self, tone: str, dim: bool = False) -> tuple[int, int, int]:
        if tone == "black":
            color = (0, 0, 0)
        elif tone == "fairy":
            color = COLOR_MAP[CI_GREEN]
        elif tone == "stair":
            color = COLOR_MAP[CI_YELLOW]
        elif tone in ("default", "white"):
            color = COLOR_MAP["default"]
        else:
            color = COLOR_MAP[_TONE_INDEX[tone]]
        if dim:
            color = self._dim_color(color)
        return color

    def _clear_drawables(self):
        if self._menu_active:
            self._menu_text_records = []
            self._menu_icon_records = []
        for signature in list(self._drawable_cache):
            if not self._retain_drawable(signature):
                for drawable in self._drawable_cache.pop(signature):
                    drawable.delete()
        self._frame_drawable_cache = {}
        self._drawable_use_counts = {}
        self._reused_drawable_ids = set()
        self._drawables = []

    def _retain_drawable(self, signature):
        # Keep grid cells in their original vertex order: adjacent rectangles
        # overlap by one pixel. Other shapes and text retain insertion order.
        return signature[0] == 'tile'

    def _redraw_menu_text(self) -> None:
        """Rebuild the active menu at the saved display scale after resizing."""
        records = list(self._menu_text_records)
        icons = list(self._menu_icon_records)
        self._clear_drawables()
        for args in records:
            self._draw_text(*args)
        for x, y in icons:
            self._draw_menu_return_icon(x, y)
        self._flip()

    def _draw_object(self, signature, factory):
        """Reuse matching objects; tile colors are updated by the caller."""
        if self._frame_drawable_cache is None:
            drawable = factory()
            self._drawables.append(drawable)
            return drawable
        index = self._drawable_use_counts.get(signature, 0)
        self._drawable_use_counts[signature] = index + 1
        old_objects = self._drawable_cache.get(signature, ())
        if index < len(old_objects):
            drawable = old_objects[index]
            self._reused_drawable_ids.add(id(drawable))
        else:
            drawable = factory()
        self._frame_drawable_cache.setdefault(signature, []).append(drawable)
        self._drawables.append(drawable)
        return drawable

    def _set_drawable_attribute(self, drawable, name, value):
        if drawable is not None and id(drawable) not in self._reused_drawable_ids:
            setattr(drawable, name, value)

    def _finish_drawables(self):
        frame_cache = self._frame_drawable_cache
        if frame_cache is None:
            return
        for signature, old_objects in self._drawable_cache.items():
            new_objects = frame_cache.get(signature)
            if new_objects is None:
                for drawable in old_objects:
                    drawable.delete()
            elif len(new_objects) < len(old_objects):
                for drawable in old_objects[len(new_objects):]:
                    drawable.delete()
        self._drawable_cache = frame_cache
        self._frame_drawable_cache = None
        self._drawable_use_counts = None
        self._reused_drawable_ids = set()

    def _draw_text(
        self,
        pos: tuple[float, float],
        text: str,
        color: tuple[int, int, int],
        bold: bool = False,
        x_offset: int = 0,
        size_scale: float = 1.0,
        group=None,
        y_offset: int = 0,
        opacity: int = 255,
        font_override: Optional[tuple[str, float]] = None,
    ):
        """
        Draws text at the grid cell defined by pos, optionally nudged by
        pixel offsets (used for inset text and non-grid HUD rows).
        """
        if self._menu_active:
            self._menu_text_records.append(
                (pos, text, color, bold, x_offset, size_scale, group, y_offset)
            )
        cell_size_x = self._menu_cell_size_x if self._menu_active else self.cell_size_x
        cell_size_y = self._menu_cell_size_y if self._menu_active else self.cell_size_y
        if font_override is not None:
            font_name, font_size = font_override
            font_size *= size_scale
        else:
            font_name = self.font_name
            font_size = self._scaled_text_size(size_scale)
        x = pos[0] * cell_size_x + x_offset
        y = self._draw_top - pos[1] * cell_size_y + y_offset
        label_color = (*self._display_color(color), opacity)
        signature = ("label", text, font_name, font_size, "bold" if bold else "normal",
                     x, y, label_color, id(group) if group is not None else None, id(self.batch))
        self._draw_object(
            signature,
            lambda: pyglet.text.Label(
                text,
                font_name=font_name,
                font_size=font_size,
                weight="bold" if bold else "normal",
                x=x,
                y=y,
                anchor_x="left",
                anchor_y="top",
                color=label_color,
                batch=self.batch,
                group=group,
            ),
        )

    def _progress_mark_group(self):
        """Return the draw order group for stage progress marks."""
        return None

    def _progress_mark_x_offset(self):
        return 0

    def _field_overlay_font_scale(self) -> float:
        """Font scale used by labels placed along the field's lower edge."""
        return 1.0

    def _field_overlay_cell_width(self) -> int:
        return self.cell_size_x

    def _field_overlay_y_offset(self):
        return 0

    def _draw_progress_panel(self, width):
        """Draw an optional background beneath the stage progress marks."""

    def _draw_progress_marks(self, marks, *, bold_all=False):
        if not marks:
            return
        scale = self._field_overlay_font_scale()
        font = self._hud_font
        gap = self._text_width(" ", size_scale=scale, font_override=font)
        widths = [
            self._text_width(label, bold=bold_all or achieved, size_scale=scale,
                             font_override=font)
            for label, achieved in marks
        ]
        self._draw_progress_panel(sum(widths) + gap * (len(widths) - 1))
        x = self._progress_mark_x_offset()
        for (label, achieved), width in zip(marks, widths):
            color = COLOR_MAP["default"] if achieved else (100, 106, 118)
            self._draw_text(
                (0, self.field_height - 1), label, color, bold=bold_all or achieved,
                x_offset=x, size_scale=scale, y_offset=self._field_overlay_y_offset(),
                group=self._progress_mark_group(), font_override=font,
            )
            x += width + gap

    def _floor_label_group(self):
        return None

    def _floor_label_x(self, label_width, overlay_cell_width):
        return max(0, self.field_pixel_width - label_width - 2 * overlay_cell_width)

    def _draw_floor_label_panel(self, label, x, width):
        """Draw an optional background beneath the floor label."""

    def _field_col_x(self, col: int) -> int:
        """Pixel x-start of field column `col`."""
        return col * self.cell_size_x

    def _field_text_x_offset(self) -> int:
        """Horizontal camera offset for text drawn inside the field."""
        return 0

    def _field_col_width(self, _col: int) -> int:
        return self.cell_size_x

    def _field_draw_columns(self, width):
        return range(width)

    def _draw_tile(self, x: int, y: int, tile_color: tuple[int, int, int], field, discovered_at):
        """Fill one field cell; `field` and `discovered_at` let subclasses look at neighbors."""
        # Sprite mode uses complete signatures instead of mutable tile colors.
        if not self._retain_drawable(('rectangle',)):
            left = self._field_col_x(x)
            width = self._field_col_width(x) + 1
            height = self.cell_size_y + 1
            bottom = self._draw_top - y * self.cell_size_y - height
            color = self._display_color(tile_color)
            signature = ('tile', x, y, bottom, width, height, self._draw_top)
            frame_cache = self._frame_drawable_cache
            if frame_cache is not None:
                counts = self._drawable_use_counts
                index = counts.get(signature, 0)
                counts[signature] = index + 1
                old_objects = self._drawable_cache.get(signature)
                if old_objects is not None and index < len(old_objects):
                    drawable = old_objects[index]
                else:
                    drawable = pyglet.shapes.Rectangle(
                        left, bottom, width, height, color=color, batch=self.batch,
                        group=self._tile_group,
                    )
                frame_cache.setdefault(signature, []).append(drawable)
                self._drawables.append(drawable)
            else:
                drawable = self._draw_object(
                    signature,
                    lambda: pyglet.shapes.Rectangle(
                        left, bottom, width, height, color=color, batch=self.batch,
                        group=self._tile_group,
                    ),
                )
            if getattr(drawable, 'x', left) != left:
                drawable.x = left
            if drawable.color[:3] != color[:3]:
                drawable.color = color
            return
        self._draw_rect(
            self._field_col_x(x),
            y * self.cell_size_y,
            self._field_col_width(x) + 1,
            self.cell_size_y + 1,
            tile_color,
        )

    def _draw_core_shard(self, entity: d.CoreShard, glyph) -> bool:
        """Draw a Dungeon Core shard's glyph another way; True if done, so
        the glyph is not painted as text. Text frontends keep "(*)"."""
        return False

    def _draw_player(self, pos: d.Point, player: d.Player):
        """'@' in its foreground tone over a low/warning LP background cell."""
        foreground, background = ui_display.player_appearance(player)
        if background is not None:
            self._draw_rect(
                self._field_col_x(pos[0]),
                pos[1] * self.cell_size_y,
                self.cell_size_x + 1,
                self.cell_size_y + 1,
                COLOR_MAP[_TONE_INDEX[background]],
            )
        self._draw_field_text(pos, "@", self._tone_color(foreground), bold=True)

    def _draw_player_status_popup(
        self, pos: d.Point, text: str, tone: str = "default"
    ) -> None:
        popup_scale = self._status_font_scale() * MESSAGE_FONT_SIZE_SCALE
        text_width = self._text_width(
            text, bold=True, size_scale=popup_scale, font_override=self._hud_font,
        )
        text_x_offset = self._field_text_x_offset()
        popup_group = self._text_overlay_group
        popup_gap = max(1, round(self.cell_size_x * 0.2))
        player_x = pos[0] * self.cell_size_x + text_x_offset
        right_x = player_x + self.cell_size_x
        right_y = pos[1] - 1.25
        if right_y >= 0 and right_x + popup_gap + text_width <= self.field_pixel_width:
            self._draw_text(
                (pos[0] + 1, right_y), text, self._tone_color(tone),
                bold=True, x_offset=text_x_offset + popup_gap,
                size_scale=popup_scale,
                group=popup_group,
                font_override=self._hud_font,
            )
            return

        left_y = min(pos[1] + 1, self.field_height - 1)
        left_x = max(0, player_x - text_width)
        self._draw_text(
            (0, left_y), text, self._tone_color(tone), bold=True,
            x_offset=left_x, size_scale=popup_scale, group=popup_group,
            font_override=self._hud_font,
        )

    def _draw_player_dialogue(self, pos, text, line_formatter) -> None:
        scale = self._status_font_scale() * MESSAGE_FONT_SIZE_SCALE
        measure = lambda value: self._text_width(value, size_scale=scale)
        max_width = min(measure("M" * 30), self.field_pixel_width)
        lines = line_formatter(text, max_width, measure=measure)
        width = max(measure(line) for line in lines)
        gap = max(1, round(self.cell_size_x * 0.2))
        text_x = pos[0] * self.cell_size_x + self._field_text_x_offset()
        right_x = text_x + self.cell_size_x + gap
        on_left = right_x + width > self.field_pixel_width
        x = max(0, text_x - width - gap) if on_left else right_x
        lines = line_formatter(text, max_width, on_left=on_left, measure=measure)
        width = max(measure(line) for line in lines)
        x = max(0, text_x - width - gap) if on_left else right_x
        y = pos[1] - len(lines) - 0.25 if pos[1] >= len(lines) else min(pos[1] + 1, self.field_height - len(lines))
        padding_x = max(2, round(self.cell_size_x * 0.2))
        padding_y = max(2, round(self.cell_size_y * 0.12))
        panel_x = max(0, x - padding_x)
        panel_y = max(0, round(y * self.cell_size_y) - padding_y)
        panel_right = min(self.field_pixel_width, x + width + padding_x)
        panel_bottom = min(
            self.field_height * self.cell_size_y,
            round((y + len(lines)) * self.cell_size_y) + padding_y,
        )
        self._draw_dialogue_panel(
            panel_x,
            panel_y,
            max(0, panel_right - panel_x),
            max(0, panel_bottom - panel_y),
        )
        for index, line in enumerate(lines):
            self._draw_text((0, y + index), line, COLOR_MAP[CI_YELLOW], x_offset=x,
                            size_scale=scale, group=self._text_overlay_group)

    def _draw_dialogue_panel(self, x, y, width, height) -> None:
        """Draw an optional background behind field dialogue."""

    def _draw_player_wall_break_glyph(self, player: d.Player) -> None:
        glyph = ui_display.player_wall_break_glyph(player)
        if glyph is not None:
            self._draw_field_text(
                (glyph.x, glyph.y), glyph.char, self._tone_color(glyph.tone), bold=glyph.bold
            )

    def _draw_strength_entry(self, row: int, label: str, is_player: bool):
        """Draws one strength-column entry, right-aligned in the column."""
        text_width = self._text_width(label, bold=is_player, font_override=self._hud_font)
        known = is_player or ui_display.strength_label_known(label, self._strength_known_types)
        self._draw_text(
            (0, row), label, COLOR_MAP["default"] if known else (100, 106, 118), bold=is_player,
            x_offset=(
                self.field_pixel_width
                + self.strength_column_width
                - self.strength_column_padding
                - text_width
            ),
            font_override=self._hud_font,
        )

    def _strength_column_rows(self):
        return self.field_height

    def _prepare_strength_column(self, entries):
        pass

    def _build_strength_column(self, tribes, player_attack):
        return ui_display.build_strength_column(tribes, player_attack, self._strength_column_rows())

    def _draw_golem_rubble(self, pos: d.Point, visible: bool) -> None:
        color = COLOR_MAP[CI_GREEN]
        self._draw_field_text(pos, "+", color if visible else self._dim_color(color))

    def _stage9_party_glyphs(self, player):
        """Stage 9's party as the terminal labels it, e.g. IK3M."""
        return ui_display.stage9_party_glyphs(player)

    def _draw_member(self, glyph):
        self._draw_text((glyph.x, glyph.y), glyph.char, self._tone_color("default"),
                        bold=glyph.bold, x_offset=self._field_text_x_offset(),
                        font_override=self._map_font)

    def _draw_fairy_slot(self, pos: d.Point, char: str):
        """Draws the fairy travelling with the player, in the cell to its right."""
        self._draw_field_text(pos, char, COLOR_MAP[CI_GREEN], bold=True)

    def _draw_d_gate(self, pos: d.Point, glyph: str):
        self._draw_field_text(pos, glyph, COLOR_MAP[CI_GREEN], bold=True)

    def _draw_bridgehead(self, pos, part, visible):
        self._draw_field_text(pos, part, COLOR_MAP[CI_YELLOW], bold=True)

    def _draw_boss_route_marker(self, pos, visible: bool, under_player: bool) -> None:
        """Stage 6 route to the boss: a yellow dot, hidden under the player."""
        if not under_player:
            self._draw_field_text(pos, ".", COLOR_MAP[CI_YELLOW])

    def _draw_stairs(self, pos: d.Point, char: str):
        """Draw an ordinary stair or an Explorer stair marker."""
        is_scholar = char in (*d.SCHOLAR_STAIR_CHARS, d.CHAR_PIT_UP_MARKER)
        if is_scholar:
            char = (
                d.CHAR_STAIRS_UP
                if char in (d.CHAR_SCHOLAR_STAIRS_UP, d.CHAR_PIT_UP_MARKER)
                else d.CHAR_STAIRS_DOWN
            )
        color = COLOR_MAP[CI_GREEN if is_scholar else CI_YELLOW]
        self._draw_field_text(pos, char, color, bold=True)

    def _draw_pit(self, pos: d.Point):
        """Draws a revealed Collapse pit (`O`)."""
        self._draw_field_text(pos, d.CHAR_COLLAPSE, COLOR_MAP[CI_YELLOW])

    def _draw_field_text(self, pos: d.Point, text: str, color: tuple[int, int, int],
                         bold: bool = False, group=None):
        """Draws text at a field grid cell (never an edge column), applying
        the same grid alignment as the other field columns."""
        x_offset = self._field_text_x_offset()
        font = self._map_font if text.isascii() else None
        self._draw_text(pos, text, color, bold=bold, x_offset=x_offset, group=group,
                        font_override=font)

    def _draw_loop_trail(self, pos: d.Point, dim: bool = False):
        x, y = pos
        center_x = self._field_col_x(x) + self._field_col_width(x) / 2
        center_y = self._draw_top - (y + 0.5) * self.cell_size_y
        radius = max(1, min(self.cell_size_x, self.cell_size_y) / 8)
        color = self._display_color(
            self._dim_color(COLOR_MAP[CI_CYAN]) if dim else COLOR_MAP[CI_CYAN]
        )
        group = self._loop_trail_group(y)
        self._draw_object(
            ('loop_trail', center_x, center_y, radius, color, id(group)),
            lambda: pyglet.shapes.Circle(center_x, center_y, radius, color=color,
                                         batch=self.batch, group=group),
        )

    def _loop_trail_group(self, y):
        return None

    def _draw_cell_dot(self, pos: d.Point, color: tuple[int, int, int], kind: str):
        """A small dot in the middle of a field cell, like the trail's."""
        x, y = pos
        center_x = self._field_col_x(x) + self._field_col_width(x) / 2
        center_y = self._draw_top - (y + 0.5) * self.cell_size_y
        radius = max(1, min(self.cell_size_x, self.cell_size_y) / 8)
        color = self._display_color(color)
        group = self._loop_trail_group(y)
        self._draw_object(
            (kind, center_x, center_y, radius, color, id(group)),
            lambda: pyglet.shapes.Circle(center_x, center_y, radius, color=color,
                                         batch=self.batch, group=group),
        )

    def _draw_stage9_terrain(self, field, torched, show_entities, skip_row,
                             juggernaut_route, barricade_glyphs):
        """Stage 9 as the terminal draws it: the Juggernaut's route as red
        dots, barricades, the barricade sites the Mason can build on
        as yellow dots (red on the route) and rubble (`:`)."""
        def shown(x, y):
            return (y != skip_row and 0 <= y < len(field) and 0 <= x < len(field[y]))

        route = {
            (x, y) for x, y in juggernaut_route
            if shown(x, y)
            and field[y][x] in (d.CHAR_FLOOR, d.CHAR_STAIRS_UP, d.CHAR_STAIRS_DOWN)
        }
        marked = {}
        for (x, y), glyph in barricade_glyphs:
            if shown(x, y) and (show_entities or torched[y][x]):
                marked[(x, y)] = glyph
        for pos in route:
            if pos not in marked:
                self._draw_cell_dot(pos, COLOR_MAP[CI_RED], 'juggernaut_route')
        for pos, glyph in marked.items():
            if glyph == ".":
                color = COLOR_MAP[CI_RED] if pos in route else COLOR_MAP[CI_YELLOW]
                self._draw_cell_dot(pos, color, 'barricade_site')
            else:
                self._draw_field_text(pos, glyph, COLOR_MAP[CI_YELLOW])
        for y, row in enumerate(field):
            for x in self._field_draw_columns(len(row)):
                if (row[x] == d.CHAR_BARRICADE and shown(x, y)
                        and (show_entities or torched[y][x])):
                    self._draw_field_text((x, y), d.BARRICADE_GLYPH, COLOR_MAP[CI_YELLOW])

    def draw_combat_effect(self, pos, won: bool) -> None:
        seconds = self.combat_effect_seconds
        if seconds == 0:
            return
        positions = [pos] if len(pos) == 2 and all(
            isinstance(value, (int, float)) for value in pos
        ) else pos
        for x, y in positions:
            self._draw_rect(
                self._field_col_x(x), y * self.cell_size_y,
                self._field_col_width(x), self.cell_size_y,
                self._combat_cell_colors.get((x, y), VISIBLE_FLOOR),
                group=pyglet.graphics.Group(order=10001),
            )
            self._draw_text((x, y), "*", COLOR_MAP[CI_BLUE if won else CI_RED], bold=True,
                            x_offset=self._field_text_x_offset(),
                            group=pyglet.graphics.Group(order=10002))
        self._flip()
        deadline = time.monotonic() + seconds
        was_active = self._stage_input_active
        self._stage_input_active = True
        try:
            while not self._closed and time.monotonic() < deadline:
                self._pump()
                if not self._closed:
                    time.sleep(min(1 / 60, max(0, deadline - time.monotonic())))
        finally:
            self._stage_input_active = was_active

    def _draw_braille_effect(self, name, pos):
        from .braille_effects import effect_frames

        seconds, frames = effect_frames(name, pos, self.combat_effect_seconds)
        if not frames:
            return
        group = pyglet.graphics.Group(order=10002)
        background = pyglet.graphics.Group(order=10001)
        for cells in frames:
            if self._closed:
                break
            objects = []
            for (x, y), char, color in cells:
                if (x, y) == self._effect_player_pos:
                    continue
                cell_color = self._combat_cell_colors.get((x, y), VISIBLE_FLOOR)
                objects.append(pyglet.shapes.Rectangle(
                    self._field_col_x(x), self._draw_top - (y + 1) * self.cell_size_y,
                    self._field_col_width(x), self.cell_size_y,
                    color=self._display_color(cell_color), batch=self.batch, group=background,
                ))
                left = self._field_col_x(x)
                top = self._draw_top - y * self.cell_size_y
                width = self._field_col_width(x)
                for column, row in _braille_dots(char):
                    objects.append(pyglet.shapes.Rectangle(
                        left + width * column / 2,
                        top - self.cell_size_y * (row + 1) / 4,
                        width / 2, self.cell_size_y / 4,
                        color=self._display_color(color), batch=self.batch, group=group,
                    ))
            self._flip()
            deadline = time.monotonic() + seconds / len(frames)
            while not self._closed and time.monotonic() < deadline:
                self._pump()
                time.sleep(min(1 / 60, max(0, deadline - time.monotonic())))
            for obj in objects:
                obj.delete()
        if not self._closed:
            self._flip()

    def draw_iris_ration(self, pos):
        """Twinkle a small treasure-like sparkle in the cells beside Iris as
        she hands over her ration."""
        if self.combat_effect_seconds == 0 or self._sparkle_context is None:
            return
        cells = iris_sparkle_cells(pos, *self._sparkle_context)
        if not cells:
            return
        group = pyglet.graphics.Group(order=10002)
        for index in range(IRIS_SPARKLE_FRAMES):
            if self._closed:
                break
            objects = []
            for (x, y), char in iris_sparkle_frame(cells, index, pos):
                left = self._field_col_x(x)
                top = self._draw_top - y * self.cell_size_y
                width = self._field_col_width(x)
                for column, row in _braille_dots(char):
                    objects.append(pyglet.shapes.Rectangle(
                        left + width * column / 2,
                        top - self.cell_size_y * (row + 1) / 4,
                        width / 2, self.cell_size_y / 4,
                        color=self._display_color(COLOR_MAP[CI_YELLOW]),
                        batch=self.batch, group=group,
                    ))
            self._flip()
            deadline = time.monotonic() + IRIS_SPARKLE_SECONDS / IRIS_SPARKLE_FRAMES
            while not self._closed and time.monotonic() < deadline:
                self._pump()
                time.sleep(min(1 / 60, max(0, deadline - time.monotonic())))
            for obj in objects:
                obj.delete()
        if not self._closed:
            self._flip()

    def draw_vortex_effect(self, pos):
        self._draw_braille_effect("Vortex", pos)

    def draw_boss_afterglow(self, pos):
        self._draw_braille_effect("Boss", pos)

    def draw_core_burst(self, pos):
        self._draw_braille_effect("Dungeon Core", pos)

    def present_core_calamity(self, at, view):
        """The core ran wild at the time limit: cut to its floor and let its
        smoke reach out and scatter."""
        if self.combat_effect_seconds == 0 or self._closed:
            return
        self.draw_stage(**view)
        self._draw_braille_effect("Core Calamity", at)

    def _draw_stage8_intro_cell(self, pos, glyph: str, tone: str, bg_group, fg_group) -> None:
        x, y = pos
        self._draw_rect(
            self._field_col_x(x), y * self.cell_size_y,
            self._field_col_width(x), self.cell_size_y,
            self._combat_cell_colors.get((x, y), VISIBLE_FLOOR),
            group=bg_group,
        )
        self._draw_field_text(
            (x, y), glyph, self._tone_color(tone), bold=True, group=fg_group
        )

    def present_stage8_intro(self, before_view, after_view, machine_pos, breached_points):
        """Play Stage 8's ASCII opening skit: the experimental device overheats,
        the researcher (R) bolts north-west, and four partition walls blow open."""
        if self.combat_effect_seconds == 0 or self._closed:
            return
        from . import stage8

        try:
            for frame_seconds, frames in stage8.intro_phases(machine_pos, breached_points):
                for cells in frames:
                    if self._closed:
                        return
                    self._stage8_intro_cells = cells
                    self.draw_stage(**before_view)
                    deadline = time.monotonic() + frame_seconds
                    while not self._closed and time.monotonic() < deadline:
                        self._pump()
                        if not self._closed:
                            time.sleep(min(1 / 60, max(0, deadline - time.monotonic())))
        finally:
            self._stage8_intro_cells = ()
        if not self._closed:
            self.draw_stage(**after_view)
            self._key_queue.clear()

    def draw_rewind_transition(self, message: str) -> None:
        """Show the Loop Fairy transition before the next stage frame."""
        overlay_group = pyglet.graphics.Group(order=10000)
        text_group = self._text_overlay_group
        if text_group is None:
            text_group = pyglet.graphics.Group(order=10001)
        # Over every floor shown, then back to the player's floor.
        floor_origin, self._origin_rows = self._origin_rows, 0
        rows = self._shown_field_rows()
        self._draw_rect(
            0,
            0,
            self.field_pixel_width,
            rows * self.cell_size_y,
            (0, 0, 0, 190),
            group=overlay_group,
        )
        message_width = self._text_width(message, bold=True)
        x_offset = max(0, (self.field_pixel_width - message_width) // 2)
        y_offset = round(self.font_size / 2)
        self._draw_text(
            (0, rows / 2),
            message,
            COLOR_MAP["default"],
            bold=True,
            x_offset=x_offset,
            group=text_group,
            y_offset=y_offset,
        )
        self._origin_rows = floor_origin
        self._flip()

    def _draw_rect(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        color: tuple[int, ...],
        group=None,
    ):
        y_bottom = self._draw_top - y - height
        draw_color = self._display_color(color)
        signature = ("rectangle", x, y_bottom, width, height, draw_color, id(group))
        self._draw_object(
            signature,
            lambda: pyglet.shapes.Rectangle(
                x,
                y_bottom,
                width,
                height,
                color=draw_color,
                batch=self.batch,
                group=group,
            ),
        )

    def _draw_line(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        color: tuple[int, int, int],
        thickness: int = 1,
    ):
        draw_y1 = self._draw_top - y1
        draw_y2 = self._draw_top - y2
        draw_color = self._display_color(color)
        signature = ("line", x1, draw_y1, x2, draw_y2, thickness, draw_color)
        self._draw_object(
            signature,
            lambda: pyglet.shapes.Line(
                x1, draw_y1, x2, draw_y2, thickness=thickness,
                color=draw_color, batch=self.batch,
            ),
        )

    def _path_mouse_motion(self, x, y, dx, dy):
        if getattr(self, "_replaying", False):
            return
        self.window.set_mouse_visible(True)
        self._path_mouse_deadline = time.monotonic() + MOUSE_CURSOR_SECONDS
        if not self._stage_input_active or self._menu_active:
            return
        cell = self._path_cell_at(x, y)
        if cell != self._path_hover_cell:
            self._path_hover_cell = cell
            self._path_hover_dirty = True

    def _path_hover_target(self):
        return self._path_hover_cell

    def _path_cell_at(self, x, y):
        row = math.floor((self._draw_top - y) / self.cell_size_y)
        col = math.floor(x / self.cell_size_x)
        return (col, row) if (0 <= col < self.field_width and
                              0 <= row < self.field_height) else None

    def _path_mouse_press(self, x, y, button, modifiers):
        view = self._path_stage_draw
        if (getattr(self, "_replaying", False) or button != pgmouse.LEFT or not self._stage_input_active or self._menu_active
                or view is None or view.get('floor_view') or view.get('extra_keys')):
            return
        target = self._path_cell_at(x, y)
        if target is None:
            return
        player = view['player']
        self._mouse_move_target = target if target != (player.x, player.y) else None
        self._mouse_move_path = (
            self._mouse_path(view, target) if self._mouse_move_target is not None else None
        )
        self._next_mouse_move_at = time.monotonic()
        self._path_hover_dirty = True

    def _cancel_mouse_move(self):
        if getattr(self, '_mouse_move_target', None) is not None:
            self._mouse_move_target = None
            self._path_hover_dirty = True
        self._mouse_expected_position = None
        self._mouse_move_path = None

    def _mouse_path(self, view, target):
        player = view['player']
        roles = {member.role for member in getattr(player, 'members', ())}
        return find_path(
            view['field'], view['torched'], (player.x, player.y), target, view['cur_torched'],
            allow_d_gate=d.MEMBER_DUNGEON_EXPLORER in roles,
            allow_golem_wall=d.MEMBER_ROGUE in roles,
            allow_special_target=True, blocked=self._mouse_path_obstacles(view),
        )

    def _mouse_path_obstacles(self, view):
        player = view['player']
        seen = view['torched']
        show_entities = view.get('show_entities', False) or getattr(self, 'map_mode', False)
        reveal_disguises = view.get('debug_show_entities', False) or getattr(self, 'map_mode', False)
        known_types = view.get('known_types', set())
        obstacles = set()
        for entity in view.get('entities', ()):
            x, y = entity.x, entity.y
            if ((x, y) != (player.x, player.y) and 0 <= y < len(seen)
                    and 0 <= x < len(seen[y]) and ui_display.mouse_path_obstacle(
                        entity, seen[y][x], known_types, show_entities, reveal_disguises)):
                obstacles.add((x, y))
        return obstacles

    def _mouse_move_step(self):
        if self._mouse_move_target is None or time.monotonic() < self._next_mouse_move_at:
            return None
        view = self._path_stage_draw
        if view is None or view.get('floor_view'):
            self._cancel_mouse_move()
            return None
        player = view['player']
        start = (player.x, player.y)
        path = self._mouse_path(view, self._mouse_move_target)
        if path != self._mouse_move_path or len(path) < 2:
            self._cancel_mouse_move()
            return None
        self._mouse_move_path = path[1:]
        self._mouse_expected_position = path[1]
        self._next_mouse_move_at = time.monotonic() + (self.key_repeat_interval or MOUSE_MOVE_INTERVAL)
        self.input_was_mouse = True
        self.input_was_repeat = True
        self.input_mouse_target = self._mouse_move_target if path[1] == self._mouse_move_target else None
        return path[1][0] - start[0], path[1][1] - start[1]

    def finish_mouse_step(self, result, player):
        from .game_events import FloorChanged, Rewound

        if (result.stop_repeat or not result.consumed or result.floor_before != result.floor_after
                or (player.x, player.y) != self._mouse_expected_position
                or (player.x, player.y) == self._mouse_move_target
                or any(isinstance(event, (FloorChanged, Rewound)) for event in result.events)):
            self._cancel_mouse_move()

    def _path_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        self._path_mouse_motion(x, y, dx, dy)

    def _path_mouse_leave(self, x, y):
        self.window.set_mouse_visible(False)
        self._path_mouse_deadline = None
        if self._path_hover_cell is not None:
            self._path_hover_cell = None
            self._path_hover_dirty = True

    def _menu_mouse_press(self, x, y, button, modifiers):
        if getattr(self, "_replaying", False) or not self._menu_active or button != pgmouse.LEFT:
            return
        col = x / self._menu_cell_size_x
        row = (self.window_height - y) / self._menu_cell_size_y
        for left, top, right, bottom, keys in reversed(self._menu_mouse_regions):
            if left <= col < right and top <= row < bottom:
                self._menu_hover_index = None
                self._key_queue.extend((key, 0) for key in keys)
                break

    def _menu_mouse_motion(self, x, y, dx, dy):
        if getattr(self, "_replaying", False) or not self._menu_active:
            return
        col = x / self._menu_cell_size_x
        row = (self.window_height - y) / self._menu_cell_size_y
        for left, top, right, bottom, index in reversed(self._menu_hover_regions):
            if left <= col < right and top <= row < bottom:
                self._menu_hover_index = index
                break

    def _menu_hover_selection(self, current):
        index = self._menu_hover_index
        self._menu_hover_index = None
        return current if index is None else index

    def _menu_mouse_row(self, row, current, y, value_start=None, value_end=None,
                        action=None, spacing=1.5):
        keys = [pgkey.DOWN if row > current else pgkey.UP] * abs(row - current)
        top, bottom = y - 0.2, y + min(1.0, spacing - 0.2)
        end = value_end if value_end is not None else 70
        self._menu_hover_regions.append((8, top, end, bottom, row))
        self._menu_mouse_regions.append((8, top, end, bottom, keys + ([action] if action else [])))
        if value_start is not None and value_end is not None:
            middle = (value_start + value_end) / 2
            self._menu_mouse_regions.append((value_start, top, middle, bottom, keys + [pgkey.LEFT]))
            self._menu_mouse_regions.append((middle, top, value_end, bottom, keys + [pgkey.RIGHT]))

    def _menu_navigation_row(self, row, current, y, label, action):
        text = f"{'>' if row == current else ' '} {label}"
        self._draw_text((8, y), text, COLOR_MAP['default'], bold=row == current)
        width = max(1, self._text_width(text, bold=row == current) / self._menu_cell_size_x)
        self._menu_mouse_row(row, current, y, value_end=8 + width, action=action)

    def _menu_apply_control(self, y, x):
        label = f" ({tr('Apply')})"
        self._draw_menu_return_icon(x, y)
        self._draw_text((x + 1, y), label, COLOR_MAP['default'])
        width = 1 + self._text_width(label) / self._menu_cell_size_x
        self._menu_mouse_regions.append((x, y - 0.2, x + width, y + 1, [pgkey.F12]))

    def _draw_menu_return_icon(self, x, y):
        self._menu_icon_records.append((x, y))
        left = x * self._menu_cell_size_x
        top = y * self._menu_cell_size_y
        width, height = self._menu_cell_size_x, self._menu_cell_size_y
        tip = left + width * 0.18
        middle = top + height * 0.59
        right = left + width * 0.82
        thickness = max(1, round(min(width, height) * 0.08))
        color = COLOR_MAP['default']
        for x1, y1, x2, y2 in (
            (right, top + height * 0.25, right, middle),
            (right, middle, tip, middle),
            (tip, middle, left + width * 0.42, top + height * 0.42),
            (tip, middle, left + width * 0.42, top + height * 0.76),
        ):
            PygletUI._draw_line(self, x1, y1, x2, y2, color, thickness)

    def _draw_hover_path(self, path, seen, visible):
        if len(path) < 2:
            return
        radius = min(self.cell_size_x, self.cell_size_y) * 0.22
        color = (255, 230, 110, 180)
        for (x, y), (nx, ny) in zip(path, path[1:]):
            cx = self._field_col_x(x) + self.cell_size_x / 2
            if not 0 <= cx < self.field_pixel_width:
                continue
            cy = self._draw_top - (y + 0.5) * self.cell_size_y
            dx, dy = nx - x, y - ny
            vertices = (cx + dx * radius, cy + dy * radius,
                        cx - dx * radius - dy * radius, cy - dy * radius + dx * radius,
                        cx - dx * radius + dy * radius, cy - dy * radius - dx * radius)
            if seen[y][x] or visible[y][x]:
                signature = ('path_triangle', *vertices, color)
                self._draw_object(signature, lambda vertices=vertices: pyglet.shapes.Triangle(
                    *vertices, color=color, batch=self.batch, group=self._path_group
                ))
            else:
                points = list(zip(vertices[::2], vertices[1::2]))
                for index in range(3):
                    x1, y1 = points[index]
                    x2, y2 = points[(index + 1) % 3]
                    signature = ('path_triangle_outline', x1, y1, x2, y2, color)
                    self._draw_object(
                        signature,
                        lambda x1=x1, y1=y1, x2=x2, y2=y2: pyglet.shapes.Line(
                            x1, y1, x2, y2, thickness=1, color=color,
                            batch=self.batch, group=self._path_group,
                        ),
                    )
        x, y = path[-1]
        cx = self._field_col_x(x) + self.cell_size_x / 2
        if not 0 <= cx < self.field_pixel_width:
            return
        cy = self._draw_top - (y + 0.5) * self.cell_size_y
        self._draw_object(('path_endpoint', cx, cy, radius, color), lambda: pyglet.shapes.Circle(
            cx, cy, radius * 0.55, color=color, batch=self.batch, group=self._path_group
        ))

    def draw_stage(
        self,
        *,
        turn: int,
        game_start_turn: Optional[int] = None,
        player: d.Player,
        entities: list[d.Entity],
        field: list[list[str]],
        cur_torched: list[list[int]],
        torched: list[list[int]],
        known_types: set[str],
        show_entities: bool,
        stage_num: int = 0,
        message: Optional[str] = None,
        extra_keys: bool = False,
        debug_show_entities: bool = False,
        checkpoint: Optional[d.Point] = None,
        dim_types: Optional[set[str]] = None,
        stage_roster: Optional[list[d.MonsterTribe]] = None,
        floor_view: bool = False,
        floor_label: Optional[str] = None,
        reachable_cells: Optional[set[d.Point]] = None,
        loop_trail_markers: Optional[set[d.Point]] = None,
        dim_trail_markers: Optional[set[d.Point]] = None,
        decor: Optional[list[list[str]]] = None,
        d_gates: Optional[dict[d.Point, str]] = None,
        respawn_glows: Optional[set[d.Point]] = None,
        target_floors: Optional[dict[str, int]] = None,
        view_floor: Optional[int] = None,
        companion: Optional[dict] = None,
        companion_above: bool = False,
        juggernaut_glyphs: tuple[tuple[d.Point, str], ...] = (),
        barricade_glyphs: tuple[tuple[d.Point, str], ...] = (),
        juggernaut_route: tuple[d.Point, ...] = (),
        juggernaut_body: Optional[tuple[d.Point, str]] = None,
        mini_juggernauts: tuple[tuple[d.Point, str], ...] = (),
    ):
        """
        Renders the game stage (`decor`, the decorations no rule reads, and
        `respawn_glows` are not drawn here):
        - Clears the screen.
        - Draws the field and its cells, with the player and entities. With
          `companion`, the other floor of a two-floor view is drawn
          dimmed above or below it, and the shared row follows the player's
          floor.
        - Draws the status bar at the bottom.
        Stage 9's Juggernaut (`juggernaut_glyphs`), its route and the
        barricade sites and rubble (`barricade_glyphs`) are drawn as the
        terminal draws them; `juggernaut_body` and Stage 8's
        `mini_juggernauts` are for the sprite GUI.
        """
        floor_args = {key: value for key, value in locals().items()
                      if key not in ('self', 'companion', 'companion_above')}
        self._path_stage_draw = dict(floor_args, companion=companion,
                                     companion_above=companion_above)
        self._path_hover_dirty = False
        pair = companion is not None and self._floor_pair_fits()
        if companion is not None:
            self._set_floor_pair_window(pair)
        self._clear_drawables()
        shared = d.FIELD_HEIGHT - 1
        player_origin = 0
        if pair:
            # The floor the player is not on first, so the player's floor
            # (and the shared row) is drawn over it.
            self._origin_rows = 0 if companion_above else shared
            # Dimmed beside the player's floor; a browsed pair without the
            # player is drawn evenly.
            self._dimmed_drawing = not floor_view
            self._drawing_companion = True
            try:
                self._draw_floor_view(
                    **{key: companion.get(key) for key in floor_args if key in companion},
                    skip_row=shared if companion_above else 0,
                    label_row=0 if companion_above else None, sidebar=False,
                )
            finally:
                self._dimmed_drawing = False
                self._drawing_companion = False
            player_origin = shared if companion_above else 0
        self._origin_rows = player_origin
        self._draw_floor_view(**floor_args, label_row=0 if pair and not companion_above else None)

        # Draw the status bar at the bottom of the window.
        self._origin_rows = self._shown_field_rows() - self.field_height
        self.draw_status_bar(
            turn, player, stage_num, message, extra_keys, game_start_turn
        )
        self._origin_rows = player_origin
        from .stage5 import TrialDialogue, trial_dialogue_lines

        if isinstance(message, TrialDialogue) and not floor_view:
            self._draw_player_dialogue((player.x, player.y), str(message), trial_dialogue_lines)

        self._flip()

    def _draw_floor_view(
        self,
        *,
        turn: int,
        player: d.Player,
        entities: list[d.Entity],
        field: list[list[str]],
        cur_torched: list[list[int]],
        torched: list[list[int]],
        known_types: set[str],
        show_entities: bool,
        stage_num: int = 0,
        message: Optional[str] = None,
        extra_keys: bool = False,
        debug_show_entities: bool = False,
        checkpoint: Optional[d.Point] = None,
        dim_types: Optional[set[str]] = None,
        stage_roster: Optional[list[d.MonsterTribe]] = None,
        floor_view: bool = False,
        floor_label: Optional[str] = None,
        reachable_cells: Optional[set[d.Point]] = None,
        loop_trail_markers: Optional[set[d.Point]] = None,
        dim_trail_markers: Optional[set[d.Point]] = None,
        decor: Optional[list[list[str]]] = None,
        d_gates: Optional[dict[d.Point, str]] = None,
        target_floors: Optional[dict[str, int]] = None,
        juggernaut_glyphs: tuple[tuple[d.Point, str], ...] = (),
        barricade_glyphs: tuple[tuple[d.Point, str], ...] = (),
        juggernaut_route: tuple[d.Point, ...] = (),
        skip_row: Optional[int] = None,
        label_row: Optional[int] = None,
        sidebar: bool = True,
        **_unused,
    ):
        """Draw one floor's field, entities, strength column and labels.
        skip_row leaves out a row (the shared row of the floor the player is
        not on); label_row moves the floor label (default: the last row)."""
        show_entities = show_entities or self.map_mode
        reveal_disguises = debug_show_entities or self.map_mode
        px, py = player.x, player.y
        self._effect_player_pos = None if floor_view else (px, py)
        self._combat_cell_colors = {}
        blocked = set(loop_trail_markers or ())
        if checkpoint is not None:
            blocked.add(checkpoint)
        if player.fairy is not None:
            blocked.add((px + 1, py))
        if not (player.treasure_collected and player.stage_won):
            self._treasure_sparkle_started = None
        elif self._treasure_sparkle_started is None:
            self._treasure_sparkle_started = time.monotonic()
        self._treasure_sparkle_center = (px, py)
        self._sparkle_context = (
            None if floor_view or self.map_mode
            else (player, entities, field, torched, decor, blocked)
        )
        self._treasure_sparkle_cells = (
            sparkle_cells(player, entities, field, torched, decor, blocked)
            if self.show_treasure_sparkles and self.combat_effect_seconds > 0
            and player.treasure_collected and player.stage_won
            and not floor_view and not self.map_mode else []
        )
        confetti = (self.show_confetti_dots and self.combat_effect_seconds > 0
                    and player.core_shards_needed and player.stage_won
                    and not floor_view and not self.map_mode
                    and iris_v2_beside(player, entities))
        if not confetti:
            self._win_confetti_started = None
        elif self._win_confetti_started is None:
            self._win_confetti_started = time.monotonic()
        self._win_confetti_cells = (
            confetti_cells(player, entities, field, torched, decor, blocked)
            if confetti else []
        )

        def discovered_at(x: int, y: int) -> bool:
            return bool(torched[y][x] or show_entities)

        wall_chars = (*d.WALL_CHARS, d.CHAR_HIDDEN_D_GATE)
        barrier_damage = barrier_lp_damage(player)
        barrier_full_damage = barrier_damage == d.BARRIER_LP_DAMAGE
        barrier_dimmed = self.dim_protected_hazards and barrier_damage == 0
        barrier_color = (
            self._dim_color(COLOR_MAP[CI_RED]) if barrier_dimmed else COLOR_MAP[CI_RED]
        )
        barrier_tile_color = (
            COLOR_MAP[CI_RED] if self.dim_protected_hazards else (67, 42, 45)
        )
        cached_cols_len = -1
        cached_cols = ()

        for y, row in enumerate(field):
            if y == skip_row:
                continue
            row_len = len(row)
            if row_len != cached_cols_len:
                cached_cols = self._field_draw_columns(row_len)
                cached_cols_len = row_len
            cur_row = cur_torched[y]
            torched_row = torched[y]
            for x in cached_cols:
                cell = row[x]
                is_wall = cell in wall_chars
                discovered = bool(torched_row[x] or show_entities)
                if cur_row[x]:
                    tile_color = VISIBLE_WALL if is_wall else VISIBLE_FLOOR
                elif discovered:
                    tile_color = WALL if is_wall else FLOOR
                else:
                    tile_color = FOG
                if discovered:
                    if cell == d.CHAR_CALTROP:
                        tile_color = (132, 70, 60)
                    elif cell == d.CHAR_BARRIER and barrier_full_damage:
                        tile_color = barrier_tile_color
                if reachable_cells and (x, y) in reachable_cells and not floor_view:
                    tile_color = REACHABLE_CELL_COLOR
                self._combat_cell_colors[(x, y)] = tile_color
                self._draw_tile(x, y, tile_color, field, discovered_at)

                if not discovered:
                    continue
                if cell in d.STAIR_CHARS:
                    if not (stage_num in d.SEAM_STAGES and not floor_view
                            and not self.stairs_under_checkpoint
                            and checkpoint == (x, y) and checkpoint != (px, py)):
                        self._draw_stairs((x, y), cell)
                elif cell == d.CHAR_GOLEM_WALL:
                    self._draw_golem_rubble((x, y), bool(cur_row[x]))
                elif cell == d.CHAR_BARRIER:
                    if (self.dim_protected_hazards and barrier_full_damage
                            and tile_color != REACHABLE_CELL_COLOR):
                        color = (0, 0, 0)
                    else:
                        color = barrier_color
                    self._draw_field_text((x, y), d.CHAR_BARRIER, color, bold=not barrier_dimmed)
                elif cell == d.CHAR_COLLAPSE:
                    self._draw_pit((x, y))

        for (x, y), glyph in (d_gates or {}).items():
            if field[y][x] == d.CHAR_D_GATE:
                self._draw_d_gate((x, y), glyph)

        for y, row in enumerate(decor or ()):
            torched_row = torched[y]
            cur_row = cur_torched[y]
            field_row = field[y]
            for x, value in enumerate(row):
                if not value or not torched_row[x]:
                    continue
                if value.startswith(d.DECOR_BRIDGEHEAD_PREFIX):
                    self._draw_bridgehead((x, y), value[len(d.DECOR_BRIDGEHEAD_PREFIX):],
                                      bool(cur_row[x]))
                elif (value in (d.DECOR_BOSS_ROUTE, d.DECOR_BOSS_ROUTE_FALLEN_ROCKS)
                        and field_row[x] in (d.CHAR_FLOOR, d.CHAR_PIT_LANDING)):
                    self._draw_boss_route_marker(
                        (x, y), bool(cur_row[x]), not floor_view and (x, y) == (px, py)
                    )

        for x, y in loop_trail_markers or set():
            if (
                y != skip_row
                and 0 <= y < len(field)
                and 0 <= x < len(field[y])
                and torched[y][x]
                and field[y][x] in (d.CHAR_FLOOR, d.CHAR_PIT_LANDING, *d.STAIR_CHARS)
                and (floor_view or (x, y) != (px, py))
            ):
                if (x, y) in (dim_trail_markers or set()):
                    self._draw_loop_trail((x, y), dim=True)
                else:
                    self._draw_loop_trail((x, y))

        self._draw_stage9_terrain(field, torched, show_entities, skip_row,
                                  juggernaut_route, barricade_glyphs)

        for entity in entities:
            if not isinstance(entity, d.Monster) or entity.tribe.char != "k":
                continue
            for (x, y), char in entity.arrow_marks:
                if (show_entities or torched[y][x]) and (x, y) != (px, py):
                    self._draw_field_text((x, y), char, COLOR_MAP[CI_RED], bold=True)

        if not floor_view:
            self._draw_visibility_boundary(cur_torched)

        if (not floor_view and checkpoint is not None and checkpoint != (px, py)
                and (stage_num in d.SEAM_STAGES
                     or field[checkpoint[1]][checkpoint[0]] not in d.STAIR_CHARS)):
            self._draw_field_text(checkpoint, "+", COLOR_MAP[CI_YELLOW], bold=True)

        if not floor_view:
            self._draw_player((px, py), player)

        if not floor_view and player.fairy is not None and px + 1 < d.FIELD_WIDTH:
            self._draw_fairy_slot((px + 1, py), player.fairy.tribe.char)

        # Draw entities (monster and treasures)
        player_attack = d.current_player_attack(player)
        party_tones = ui_display.stage_party_tones(entities, known_types, player_attack, stage_num)

        painted = set() if floor_view else {(px, py)}

        def paint(glyph: ui_display.FieldGlyph) -> None:
            painted.add((glyph.x, glyph.y))
            if glyph.tone in ("member", "member_waiting"):
                self._draw_member(glyph)
                return
            self._draw_field_text(
                (glyph.x, glyph.y), glyph.char, self._tone_color(glyph.tone, glyph.dim), bold=glyph.bold
            )

        party_glyphs = (self._stage9_party_glyphs(player) if stage_num == 9
                        else ui_display.member_glyphs(player))
        drawing_entities = ui_display.entities_for_drawing(entities)
        entity_glyphs = []
        if show_entities:
            for entity in drawing_entities:
                entity_glyphs.extend((entity, glyph) for glyph in ui_display.preview_entity_glyphs(
                    entity, reveal_disguises=reveal_disguises, known_types=known_types,
                ))

        for entity in drawing_entities:
            if torched[entity.y][entity.x] == 0 or (entity.x, entity.y) == (px, py):
                continue
            entity_glyphs.extend((entity, glyph) for glyph in ui_display.revealed_entity_glyphs(
                entity, known_types, show_entities, player_attack, dim_types,
                reveal_disguises=reveal_disguises,
                debug_show_entities=debug_show_entities,
                party_entities=entities if stage_num in d.PARTY_STAGES else None,
                party_tones=party_tones,
            ))

        def is_bracket(entity, glyph):
            return ui_display.is_side_glyph(entity, glyph)

        occupied = {(glyph.x, glyph.y) for entity, glyph in entity_glyphs
                    if not is_bracket(entity, glyph)}
        bracket_owners = {}
        for entity, glyph in entity_glyphs:
            if is_bracket(entity, glyph):
                bracket_owners.setdefault((glyph.x, glyph.y), set()).add(id(entity))
        occupied.update(point for point, owners in bracket_owners.items() if len(owners) > 1)
        if not floor_view:
            occupied.add((px, py))
            if player.fairy is not None and px + 1 < d.FIELD_WIDTH:
                occupied.add((px + 1, py))
            occupied.update((glyph.x, glyph.y) for glyph in party_glyphs)
            wall_break = ui_display.player_wall_break_glyph(player)
            if wall_break is not None:
                occupied.add((wall_break.x, wall_break.y))
            occupied.update(loop_trail_markers or set())
            if checkpoint is not None:
                occupied.add(checkpoint)
        occupied.update((x, y) for entity in entities
                        if isinstance(entity, d.Monster) and entity.tribe.char == "k"
                        for (x, y), _ in entity.arrow_marks
                        if show_entities or torched[y][x])
        for entity, glyph in entity_glyphs:
            if is_bracket(entity, glyph):
                is_core = isinstance(entity, d.CoreShard) or (
                    isinstance(entity, d.Monster)
                    and entity.tribe.char == d.CHAR_DUNGEON_CORE)
                if not (self.show_core_brackets if is_core else self.show_treasure_brackets):
                    continue
            if is_bracket(entity, glyph):
                bracket_over_wall = (
                    0 <= glyph.y < len(field)
                    and 0 <= glyph.x < len(field[glyph.y])
                    and field[glyph.y][glyph.x] in d.WALL_CHARS
                )
                if (not bracket_over_wall
                        and not ui_display.core_bracket_is_clear(glyph, field, occupied, decor)):
                    continue
            if glyph.y == skip_row:
                continue
            if isinstance(entity, d.CoreShard) and self._draw_core_shard(entity, glyph):
                continue
            paint(glyph)

        if not floor_view:
            for glyph in party_glyphs:
                paint(glyph)
            self._draw_player_wall_break_glyph(player)
            if player.status_popup and player.status_popup_ticks > 0:
                self._draw_player_status_popup(
                    (px, py), player.status_popup, player.status_popup_tone
                )

        # The Juggernaut's cells, under whatever stands on them, as in the
        # terminal.
        for (x, y), glyph in juggernaut_glyphs:
            if y != skip_row and (x, y) not in painted:
                self._draw_field_text((x, y), glyph, COLOR_MAP[CI_MAGENTA], bold=True)

        if self._stage8_intro_cells and not floor_view:
            bg_group = pyglet.graphics.Group(order=10001)
            fg_group = pyglet.graphics.Group(order=10002)
            for (x, y), glyph, tone in self._stage8_intro_cells:
                if y == skip_row:
                    continue
                self._draw_stage8_intro_cell((x, y), glyph, tone, bg_group, fg_group)

        if (not floor_view and not extra_keys and not self._menu_active
                and self._mouse_move_target is None and not self._stage8_intro_cells):
            target = self._path_hover_target()
            if target is not None:
                path = self._mouse_path(self._path_stage_draw, target)
                self._draw_hover_path(path, torched, cur_torched)

        # Draw the right-edge strength column: the stage's monster tribes and
        # the player, ranked strongest-first. A tinted background (full
        # column width) sets it apart from the field; the characters are
        # padded in from its left/right edges. It stays beside the top rows.
        floor_origin = self._origin_rows
        self._origin_rows = 0
        if sidebar:
            self._draw_strength_column(player, stage_num, stage_roster, known_types)
        self._origin_rows = floor_origin

        if stage_num in d.ELF_STAGES:
            self._draw_progress_marks(
                ui_display.elf_stage_progress_marks(player, stage_num, target_floors),
                bold_all=True,
            )
        elif stage_num == 6:
            self._draw_progress_marks(ui_display.stage6_progress_marks(player, target_floors))

        if floor_label:
            overlay_font_scale = self._field_overlay_font_scale()
            overlay_cell_width = self._field_overlay_cell_width()
            label_width = self._text_width(
                floor_label, size_scale=overlay_font_scale, font_override=self._hud_font,
            )
            label_x = self._floor_label_x(label_width, overlay_cell_width)
            self._floor_label_row = self.field_height - 1 if label_row is None else label_row
            self._draw_floor_label_panel(floor_label, label_x, label_width)
            self._draw_text(
                (0, self.field_height - 1 if label_row is None else label_row),
                floor_label, COLOR_MAP["default"],
                x_offset=label_x, size_scale=overlay_font_scale,
                y_offset=self._field_overlay_y_offset(),
                group=self._floor_label_group(),
                font_override=self._hud_font,
            )

    def _draw_strength_column(self, player, stage_num, stage_roster, known_types):
        self._draw_rect(
            self.field_pixel_width,
            0,
            self.strength_column_width,
            self.field_height * self.cell_size_y,
            STRENGTH_COLUMN_BG,
        )
        tribes = stage_roster if stage_roster is not None else (
            d.get_stage_roster_tribes(stage_num) if stage_num in (1, 2) else []
        )
        ranking_attack = d.current_player_attack(player)
        self._strength_known_types = known_types
        entries = self._build_strength_column(tribes, ranking_attack)
        self._prepare_strength_column(entries)
        for y, (strength_char, is_player) in enumerate(entries):
            if strength_char is None:
                continue
            self._draw_strength_entry(y, strength_char, is_player)

    def draw_status_bar(
        self,
        turn: int,
        player: d.Player,
        stage_num: int,
        message: Optional[str],
        extra_keys: bool,
        game_start_turn: Optional[int] = None,
    ):
        """
        Draws the status bar at the bottom of the screen similar to the terminal version.
        This includes stage, turn, level (with item modifiers), item info,
        beatable monsters, LP value, and a rectangular LP bar.
        """
        status_line = (
            ui_display.status_prefix(player, stage_num, turn, game_start_turn) + "LP: "
        )

        hud_scale = self._status_font_scale()
        row_height = self._status_row_height()
        top_row_y_offset = self._status_row_y_offset(0)
        bottom_row_y_offset = self._status_row_y_offset(1)
        self._draw_text(
            (0, self.field_height), status_line, COLOR_MAP["default"],
            size_scale=hud_scale, y_offset=top_row_y_offset,
            font_override=self._hud_font,
        )
        text_width = self._text_width(status_line, size_scale=hud_scale, font_override=self._hud_font)
        x_offset = text_width + round(10 * hud_scale)

        lp_str = f"{int(player.lp)} "
        flexible_hud = self._status_uses_window_width()
        lp_text_x_offset = (
            x_offset if flexible_hud else x_offset // self.cell_size_x * self.cell_size_x
        )
        self._draw_text(
            (0, self.field_height), lp_str, COLOR_MAP["default"],
            x_offset=lp_text_x_offset, size_scale=hud_scale,
            y_offset=top_row_y_offset,
            font_override=self._hud_font,
        )
        lp_width = self._text_width(lp_str, size_scale=hud_scale, font_override=self._hud_font)
        x_offset = lp_text_x_offset + lp_width

        extra = "/ [q]uit/[m]ap/[s]eed" if extra_keys else "/ [q]uit"
        bar_height = max(1, round(self.cell_size_y * hud_scale / 2))
        # Iris.v2's rations as dots left of the gauge.
        rations = (ui_display.iris_rations_left(player)
                   if self._status_shows_lp_gauge() else 0)
        dot_pitch = bar_height + max(2, bar_height // 2)
        rations_width = dot_pitch * rations + (dot_pitch // 2 if rations else 0)
        if not self._status_shows_lp_gauge():
            bar_width = 0
            item_x_offset = x_offset + round(10 * hud_scale)
        elif flexible_hud:
            item_width = self._text_width(extra, size_scale=hud_scale, font_override=self._hud_font)
            item_gap = round(10 * hud_scale)
            available_bar_width = (self.window_width - item_width - item_gap - x_offset
                                   - rations_width)
            max_bar_width = 8 * self._menu_cell_size_x
            if rations:
                max_bar_width //= 2
            bar_width = max(1, min(max_bar_width, available_bar_width))
            item_x_offset = x_offset + bar_width + rations_width + item_gap
        else:
            bar_width = (4 if rations else 8) * self.cell_size_x
            item_x_offset = x_offset + bar_width + rations_width + 10
        y_offset = self.field_height * self.cell_size_y + (row_height - bar_height) // 2
        if bar_width > 0 and rations:
            color = self._display_color(COLOR_MAP[CI_YELLOW])
            radius = bar_height / 2
            cy = self._draw_top - y_offset - radius
            for index in range(rations):
                cx = x_offset + radius + dot_pitch * index
                self._draw_object(
                    ('ration_dot', cx, cy, radius, color),
                    lambda cx=cx: pyglet.shapes.Circle(cx, cy, radius, color=color,
                                                       batch=self.batch),
                )
            x_offset += rations_width
        if bar_width > 0:
            fill_width = int(bar_width * self._lp_gauge_ratio(player))
            self._draw_rect_outline(
                x_offset, y_offset, bar_width, bar_height, COLOR_MAP["default"]
            )
            if fill_width > 0:
                self._draw_rect(
                    x_offset, y_offset, fill_width, bar_height, self._lp_gauge_color(player)
                )

        self._draw_text(
            (0, self.field_height), extra, COLOR_MAP["default"],
            x_offset=(
                item_x_offset if flexible_hud
                else item_x_offset // self.cell_size_x * self.cell_size_x
            ),
            size_scale=hud_scale,
            y_offset=top_row_y_offset,
            font_override=self._hud_font,
        )

        from .stage5 import TrialDialogue

        dialogue = message if isinstance(message, TrialDialogue) else None
        party = "" if dialogue else player.last_encounter_party
        message_x_offset = 0
        shard_label = ui_display.expedition_shard_label(player, stage_num)
        if shard_label:
            shard_prefix = shard_label + "  "
            self._draw_text(
                (0, self.field_height), shard_prefix, COLOR_MAP[CI_CYAN],
                size_scale=hud_scale * MESSAGE_FONT_SIZE_SCALE,
                y_offset=bottom_row_y_offset,
                font_override=self._hud_font,
            )
            message_x_offset = self._text_width(
                shard_prefix, size_scale=hud_scale * MESSAGE_FONT_SIZE_SCALE,
                font_override=self._hud_font,
            )
        if party:
            party_prefix = f"[{party}]  "
            party_width = self._text_width(
                party_prefix, size_scale=hud_scale * MESSAGE_FONT_SIZE_SCALE,
            )
            self._draw_text(
                (0, self.field_height),
                party_prefix,
                COLOR_MAP[CI_CYAN],
                x_offset=message_x_offset,
                size_scale=hud_scale * MESSAGE_FONT_SIZE_SCALE,
                y_offset=bottom_row_y_offset,
            )
            message_x_offset += party_width
        if message and dialogue is None:
            self._draw_text(
                (0, self.field_height), message, COLOR_MAP[CI_YELLOW],
                x_offset=message_x_offset,
                size_scale=hud_scale * MESSAGE_FONT_SIZE_SCALE,
                y_offset=bottom_row_y_offset,
            )

    def _status_shows_lp_gauge(self) -> bool:
        return True

    @staticmethod
    def _lp_gauge_ratio(player: d.Player) -> float:
        lp_max = d.player_lp_max(player)
        return max(0, min(player.lp, lp_max)) / lp_max

    @staticmethod
    def _lp_gauge_color(player: d.Player) -> tuple[int, int, int]:
        """LP gauge fill color (see display.lp_gauge_tone)."""
        tone = ui_display.lp_gauge_tone(player)
        return COLOR_MAP[_TONE_INDEX[tone]] if tone else COLOR_MAP["default"]

    def _status_font_scale(self) -> float:
        return 1.0

    def _status_uses_window_width(self) -> bool:
        return False

    def _status_row_height(self) -> int:
        return self.cell_size_y

    def _status_row_y_offset(self, row: int) -> int:
        return -row * self.cell_size_y

    def _scaled_text_size(self, size_scale: float) -> float:
        base_font_size = self._menu_font_size if self._menu_active else self.font_size
        return base_font_size * size_scale

    def _text_width(
        self, text: str, bold: bool = False, size_scale: float = 1.0,
        *, font_override: Optional[tuple[str, float]] = None,
    ) -> int:
        if not text:
            return 0
        if font_override is None:
            font_name, font_size = self.font_name, self._scaled_text_size(size_scale)
        else:
            font_name, font_size = font_override
            font_size *= size_scale
        cache = getattr(self, "_text_width_cache", None)
        font_key = tuple(font_name) if isinstance(font_name, list) else font_name
        weight = "bold" if bold else "normal"
        key = (text, font_key, font_size, bold)
        if cache is not None and key in cache:
            return cache[key]
        try:
            font = pyglet.font.load(font_name, size=font_size, weight=weight)
            glyphs = font.get_glyphs(text)
            if isinstance(glyphs, tuple):
                glyphs = glyphs[0]
            width = sum(glyph.advance for glyph in glyphs)
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
            label = pyglet.text.Label(
                text,
                font_name=font_name,
                font_size=font_size,
                weight=weight,
            )
            width = label.content_width
            label.delete()
        if cache is not None:
            if len(cache) >= 1024:
                cache.clear()
            cache[key] = width
        return width

    def _draw_rect_outline(self, x: int, y: int, width: int, height: int, color: tuple[int, int, int]):
        self._draw_line(x, y, x + width, y, color)
        self._draw_line(x, y + height, x + width, y + height, color)
        self._draw_line(x, y, x, y + height, color)
        self._draw_line(x + width, y, x + width, y + height, color)

    def _draw_visibility_boundary(self, visibility: list[list[int]]) -> None:
        """Draw the outline around the currently visible area."""
        if not visibility:
            return
        height = len(visibility)
        width = len(visibility[0])
        boundary_color = (125, 180, 235, 150)
        line_width = self._visibility_boundary_line_width()
        cell_y = self.cell_size_y
        # Merge contiguous horizontal and vertical boundary edges into runs.
        for y in range(height):
            row = visibility[y]
            above = visibility[y - 1] if y > 0 else None
            below = visibility[y + 1] if y + 1 < height else None
            top = y * cell_y
            bottom = top + cell_y
            top_start = None
            bot_start = None
            for x in range(width + 1):
                vis = x < width and bool(row[x])
                need_top = vis and (above is None or not above[x])
                if need_top:
                    if top_start is None:
                        top_start = x
                elif top_start is not None:
                    self._draw_line(
                        self._field_col_x(top_start), top,
                        self._field_col_x(x - 1) + self._field_col_width(x - 1), top,
                        boundary_color, thickness=line_width,
                    )
                    top_start = None
                need_bot = vis and (below is None or not below[x])
                if need_bot:
                    if bot_start is None:
                        bot_start = x
                elif bot_start is not None:
                    self._draw_line(
                        self._field_col_x(bot_start), bottom,
                        self._field_col_x(x - 1) + self._field_col_width(x - 1), bottom,
                        boundary_color, thickness=line_width,
                    )
                    bot_start = None
        for x in range(width):
            left = self._field_col_x(x)
            right = left + self._field_col_width(x)
            left_start = None
            right_start = None
            for y in range(height + 1):
                vis = y < height and bool(visibility[y][x])
                need_left = vis and (x == 0 or not visibility[y][x - 1])
                if need_left:
                    if left_start is None:
                        left_start = y
                elif left_start is not None:
                    self._draw_line(
                        left, left_start * cell_y, left, y * cell_y,
                        boundary_color, thickness=line_width,
                    )
                    left_start = None
                need_right = vis and (x + 1 == width or not visibility[y][x + 1])
                if need_right:
                    if right_start is None:
                        right_start = y
                elif right_start is not None:
                    self._draw_line(
                        right, right_start * cell_y, right, y * cell_y,
                        boundary_color, thickness=line_width,
                    )
                    right_start = None

    def _visibility_boundary_line_width(self) -> int:
        """Keep the visibility outline at a fixed surface-pixel width."""
        return 4

    def _flip(self):
        self.window.switch_to()
        self.window.clear()
        self._finish_drawables()
        self.batch.draw()
        self.window.flip()

    def _pump(self):
        self._poll_events()
        self._refresh_display()

    def _poll_events(self):
        self.window.dispatch_events()
        # Pyglet's regular app loop polls open input devices (including
        # controllers) from the platform event loop. This UI has its own loop,
        # so perform a non-blocking step here to keep device state current.
        pyglet.app.platform_event_loop.step(0)
        if (self._path_mouse_deadline is not None
                and time.monotonic() >= self._path_mouse_deadline):
            self._path_mouse_leave(0, 0)
        held_buttons = _held_gamepad_buttons(self.controller)
        blocked_buttons = getattr(self, "_replay_blocked_buttons", set())
        if getattr(self, "_replaying", False):
            blocked_buttons = held_buttons.copy()
            self._replay_blocked_buttons = blocked_buttons
        else:
            blocked_buttons.intersection_update(held_buttons)
        held_buttons = held_buttons - blocked_buttons
        was_preview_held = self._gamepad_preview_held
        self._gamepad_pressed_buttons = held_buttons - self._gamepad_held_buttons
        self._gamepad_held_buttons = held_buttons
        if self.gamepad_trail_button not in held_buttons:
            self._next_trail_repeat_at = float("inf")
        if not self._stage_input_active:
            self._gamepad_preview_toggled = False
        if self.gamepad_preview_mode == "toggle":
            if (
                self._stage_input_active
                and self.gamepad_preview_button in self._gamepad_pressed_buttons
            ):
                self._gamepad_preview_toggled = not self._gamepad_preview_toggled
            self._gamepad_preview_held = (
                self._stage_input_active and self._gamepad_preview_toggled
            )
        else:
            self._gamepad_preview_held = (
                self._stage_input_active and self.gamepad_preview_button in held_buttons
            )
        if self._gamepad_preview_held != was_preview_held:
            if self._stage_input_active:
                self._gamepad_preview_changed = True
            if was_preview_held and not self._gamepad_preview_held:
                self.floor_view_reset_requested = True

    def _refresh_display(self):
        if (self._path_hover_dirty and self._stage_input_active
                and not self._menu_active and self._path_stage_draw is not None):
            self.draw_stage(**self._path_stage_draw)

    @property
    def farthest_preview(self) -> bool:
        return self._keyboard_farthest_preview or self._gamepad_preview_held

    @farthest_preview.setter
    def farthest_preview(self, enabled: bool) -> None:
        self._keyboard_farthest_preview = bool(enabled)

    @staticmethod
    def _wait_for_input(timeout: float = 1 / 30) -> None:
        """Wait until a window or device event arrives, or at most `timeout`
        seconds, so a key press is handled without a fixed polling delay."""
        pyglet.app.platform_event_loop.step(timeout)

    def begin_replay(self) -> None:
        self._replaying = True
        self._replay_cancelled = False
        self._key_queue.clear()
        self._cancel_mouse_move()
        self._path_hover_cell = None

    def end_replay(self) -> None:
        if not self._replaying:
            return
        self._pump()
        self._key_queue.clear()
        self._replay_blocked_direction = bool(
            self.controller and self._controller_direction(self.controller) != (0, 0)
        )
        self.gamepad_previous_direction = (0, 0)
        self._next_gamepad_repeat_at = float("inf")
        self._replaying = False

    def poll_events(self) -> bool:
        """Process pending window events and report whether the window closed."""
        self._pump()
        return self._closed or (
            getattr(self, "_replaying", False) and self._replay_cancelled
        )

    def _next_key(self) -> Optional[int]:
        """Pops the oldest queued key symbol, or None if no key is queued."""
        if self._key_queue:
            key = self._key_queue.pop(0)
            return key[0] if isinstance(key, tuple) else key
        return None

    def _next_key_event(self):
        if self._key_queue:
            key = self._key_queue.pop(0)
            return key if isinstance(key, tuple) else (key, 0)
        return None

    def _discard_queued_key(self, symbol: int) -> None:
        self._key_queue = [
            event for event in self._key_queue
            if (event[0] if isinstance(event, tuple) else event) != symbol
        ]

    def input_direction(self) -> tuple[int, int] | str | None:
        self._stage_input_active = True
        try:
            return self._input_direction()
        finally:
            self._stage_input_active = False

    def stop_movement_repeat(self) -> None:
        """Require held movement controls to be released before repeating again."""
        self._held_direction = None
        self._cancel_mouse_move()
        self._next_repeat_at = 0.0
        self._next_trail_repeat_at = float("inf")
        if self.gamepad_previous_direction not in (None, (0, 0)):
            self._next_gamepad_repeat_at = float("inf")

    def _input_direction(self) -> tuple[int, int] | str | None:
        """
        Waits for a directional input.
        Returns a tuple (dx, dy) if an arrow key, WASD key, controller D-pad,
        or left stick is used.
        Returns None if ESC or 'q' is pressed, or the window is closed.
        """
        self.shift_direction = False
        self.input_was_repeat = False
        self.input_was_mouse = False
        self.input_mouse_target = None
        while True:
            # Resolve queued moves and repeats before drawing the old turn.
            self._poll_events()
            if self._closed:
                return None

            if self.gamepad_help_button in self._gamepad_pressed_buttons:
                self._cancel_mouse_move()
                self.controls_menu()
                return (0, 0)

            if self._gamepad_preview_changed:
                self._cancel_mouse_move()
                self._gamepad_preview_changed = False
                return (0, 0)

            trail_stage = self._path_stage_draw and self._path_stage_draw["stage_num"] == 7
            if trail_stage and self.gamepad_trail_button in self._gamepad_pressed_buttons:
                self._next_trail_repeat_at = (
                    time.monotonic() + self.key_repeat_interval
                    if self.key_repeat_interval is not None else float("inf")
                )
                self._cancel_mouse_move()
                return "b"

            while self._key_queue:
                event = self._next_key_event()
                if event is None:
                    symbol = None
                    modifiers = 0
                else:
                    symbol, modifiers = event
                if symbol == pgkey.ESCAPE and getattr(self, '_mouse_move_target', None) is not None:
                    self._cancel_mouse_move()
                    return (0, 0)
                if symbol is not None:
                    self._cancel_mouse_move()
                if symbol == pgkey.F:
                    self._keyboard_farthest_preview = not self._keyboard_farthest_preview
                    self.escape_check_requested = True
                    return (0, 0)
                if symbol == pgkey.B:
                    return "b"
                if symbol == pgkey.M:
                    self.map_mode = True
                    return (0, 0)
                if symbol == pgkey.H:
                    self.controls_menu()
                    return (0, 0)
                if symbol in (pgkey.ESCAPE, pgkey.Q):
                    return None
                if symbol in _DIRECTION_KEYS:
                    self.shift_direction = bool(modifiers & pgkey.MOD_SHIFT)
                    if symbol in self._held_direction_keys:
                        self._held_direction = _DIRECTION_KEYS[symbol]
                        self._next_repeat_at = (
                            time.monotonic() + self.key_repeat_interval
                            if self.key_repeat_interval is not None else float("inf")
                        )
                    if self.shift_direction and symbol in (pgkey.LEFT, pgkey.RIGHT):
                        result = self._handle_horizontal_view_key(symbol)
                        if result is not None:
                            return result
                    return _DIRECTION_KEYS[symbol]

            repeat_interval = self.key_repeat_interval
            if (
                trail_stage
                and repeat_interval is not None
                and self.gamepad_trail_button in self._gamepad_held_buttons
                and time.monotonic() >= self._next_trail_repeat_at
            ):
                self._next_trail_repeat_at = time.monotonic() + repeat_interval
                self._cancel_mouse_move()
                self.input_was_repeat = True
                return "b"

            if (
                self._held_direction is not None
                and repeat_interval is not None
                and time.monotonic() >= self._next_repeat_at
            ):
                self._cancel_mouse_move()
                self._next_repeat_at = time.monotonic() + repeat_interval
                self.input_was_repeat = True
                shifted_keys = [
                    key for key in self._held_shift_direction_keys
                    if key in self._held_direction_keys
                    and _DIRECTION_KEYS[key] == self._held_direction
                ]
                self.shift_direction = bool(shifted_keys)
                if self.shift_direction and shifted_keys[0] in (pgkey.LEFT, pgkey.RIGHT):
                    result = self._handle_horizontal_view_key(shifted_keys[0])
                    if result is not None:
                        return result
                return self._held_direction

            controller = self.controller
            if controller:
                current_direction = self._controller_direction(controller)
                if getattr(self, "_replay_blocked_direction", False):
                    if current_direction == (0, 0):
                        self._replay_blocked_direction = False
                    else:
                        current_direction = (0, 0)

                if current_direction != self.gamepad_previous_direction:
                    self.gamepad_previous_direction = current_direction
                    if current_direction != (0, 0):
                        self._cancel_mouse_move()
                        if self._gamepad_preview_held:
                            if current_direction[0] != 0:
                                self._next_gamepad_repeat_at = float("inf")
                                time.sleep(1 / 30)
                                continue
                            self.shift_direction = True
                        self._next_gamepad_repeat_at = (
                            time.monotonic() + self.key_repeat_interval
                            if self.key_repeat_interval is not None else float("inf")
                        )
                        return current_direction
                    self._next_gamepad_repeat_at = 0.0
                elif (
                    current_direction != (0, 0)
                    and self.key_repeat_interval is not None
                    and time.monotonic() >= self._next_gamepad_repeat_at
                ):
                    self._cancel_mouse_move()
                    if self._gamepad_preview_held:
                        if current_direction[0] != 0:
                            time.sleep(1 / 30)
                            continue
                        self.shift_direction = True
                    self._next_gamepad_repeat_at = time.monotonic() + self.key_repeat_interval
                    self.input_was_repeat = True
                    return current_direction

            move = self._mouse_move_step()
            if move is not None:
                return move

            self._refresh_display()
            self._wait_for_input()

    def input_alphabet(self) -> Optional[str]:
        """
        Waits for an alphabetic key input.
        Returns the key in lowercase, or None if ESC or 'q' is pressed.
        """
        while True:
            self._pump()
            if self._closed:
                return None

            while self._key_queue:
                event = self._next_key_event()
                symbol = event[0]
                if symbol in (pgkey.ESCAPE, pgkey.Q):
                    return None
                if symbol in _DIGIT_KEYS:
                    return _DIGIT_KEYS[symbol]
                if symbol == pgkey.H:
                    self.controls_menu()
                    return "h"
                key_name = pgkey.symbol_string(symbol)
                return key_name.lower()
            if self.gamepad_help_button in self._gamepad_pressed_buttons:
                self.controls_menu()
                return "h"

            self._wait_for_input()

    def confirm_game_over(self):
        return self._confirm_choice(tr("No reachable encounters or exits. End the game?"))

    def _confirm_choice(self, prompt):
        """Ask for an explicit continuation without consuming a game turn."""
        self.stop_movement_repeat()
        self._key_queue.clear()
        yes = False
        while True:
            self._clear_drawables()
            width = self.field_pixel_width
            height = self.field_height * self.cell_size_y
            self._draw_rect(0, 0, width, height, (0, 0, 0, 255))
            lines = ui_display.wrap_prompt(
                prompt,
                lambda value: self._text_width(value, bold=True), width * .9,
            )
            group = self._text_overlay_group
            for line_index, line in enumerate(lines):
                self._draw_text(
                    (0, self.field_height * .48 + line_index),
                    line, COLOR_MAP["default"], bold=True, group=group,
                    x_offset=max(0, (width - self._text_width(line, bold=True)) // 2),
                )
            options = ui_display.choice_options(yes)
            gap = self._text_width("    ")
            widths = [self._text_width(text, bold=selected) for text, selected in options]
            x = max(0, (width - sum(widths) - gap) // 2)
            for (text, selected), option_width in zip(options, widths):
                self._draw_text(
                    (0, self.field_height * .48 + len(lines) + 1), text, COLOR_MAP["default"],
                    bold=selected, x_offset=x, group=group,
                )
                x += option_width + gap
            self._draw_text(
                (0, self.field_height * .48 + len(lines) + 4), tr("Esc / q: cancel"), COLOR_MAP["default"],
                x_offset=max(0, (width - self._text_width(tr("Esc / q: cancel"))) // 2),
                group=self._text_overlay_group,
            )
            self._flip()
            while True:
                self._pump()
                if self._closed:
                    return None
                event = self._next_key_event()
                if event is not None:
                    symbol, _ = event
                    if symbol == pgkey.Y:
                        return True
                    if symbol in (pgkey.ESCAPE, pgkey.Q):
                        return None
                    if symbol == pgkey.N:
                        return False
                    if symbol in (pgkey.ENTER, pgkey.RETURN):
                        return yes
                    if symbol in (pgkey.LEFT, pgkey.RIGHT):
                        yes = symbol == pgkey.LEFT
                        break
                if self._resize_redraw_pending:
                    self._resize_redraw_pending = False
                    break
                self._wait_for_input()

    def _final_screen_ticks(self):
        """The current frame numbers of the treasure sparkle and the Stage 7
        confetti (None for one not shown)."""
        now = time.monotonic()
        sparkle = (int((now - self._treasure_sparkle_started) * SPARKLE_TICKS_PER_SECOND)
                   if self._treasure_sparkle_cells else None)
        confetti = (int((now - self._win_confetti_started) * CONFETTI_TICKS_PER_SECOND)
                    if self._win_confetti_cells else None)
        return sparkle, confetti

    def _draw_treasure_sparkles(self, cells, tick, confetti_tick=None):
        """Overlay animated particles without changing the saved stage drawing."""
        batch = pyglet.graphics.Batch()
        dots = []

        def dot(x, y, column, row, color):
            left = self._field_col_x(x)
            top = self._draw_top - y * self.cell_size_y
            width = self._field_col_width(x)
            dots.append(pyglet.shapes.Rectangle(
                left + width * column / 2,
                top - self.cell_size_y * (row + 1) / 4,
                width / 2, self.cell_size_y / 4,
                color=self._display_color(color), batch=batch,
            ))

        if tick is not None:
            for (x, y), char in sparkle_frame(cells, tick, self._treasure_sparkle_center):
                for column, row in _braille_dots(char):
                    dot(x, y, column, row, COLOR_MAP[CI_YELLOW])
        if confetti_tick is not None:
            for (x, y), column, row, color in confetti_dots(
                    self._win_confetti_cells, confetti_tick, self._treasure_sparkle_center):
                dot(x, y, column, row, CONFETTI_COLORS[color][1])
        self.window.switch_to()
        self.window.clear()
        self.batch.draw()
        batch.draw()
        self.window.flip()
        for dot in dots:
            dot.delete()

    def input_game_over(self):
        """Wait for a game-over command or a shifted floor-view direction."""
        last_tick = None
        while True:
            self._pump()
            if self._closed:
                return None
            ticks = self._final_screen_ticks()
            if ticks != (None, None) and ticks != last_tick:
                self._draw_treasure_sparkles(self._treasure_sparkle_cells, *ticks)
                last_tick = ticks

            if self.gamepad_help_button in self._gamepad_pressed_buttons:
                self.controls_menu()
                return (0, 0, False)

            while self._key_queue:
                event = self._next_key_event()
                symbol, modifiers = event
                if symbol in (pgkey.ESCAPE, pgkey.Q):
                    return None
                if symbol == pgkey.M:
                    return "m"
                if symbol == pgkey.S:
                    return "s"
                if symbol == pgkey.H:
                    self.controls_menu()
                    return (0, 0, False)
                if symbol in _DIRECTION_KEYS:
                    return (*_DIRECTION_KEYS[symbol], bool(modifiers & pgkey.MOD_SHIFT))

            if self._resize_redraw_pending:
                # Let the game loop redraw the final screen for the new size.
                self._resize_redraw_pending = False
                return (0, 0, False)

            self._wait_for_input()

    def quit(self):
        """Closes the game window."""
        self.window.close()

    @_menu_method
    def controls_menu(self) -> None:
        """Show controls until the player dismisses the help screen."""
        self._clear_drawables()
        self._draw_text((8, 4), tr("Controls"), COLOR_MAP[CI_YELLOW], bold=True)
        help_changed = self.gamepad_help_button != DEFAULT_GAMEPAD_HELP_BUTTON
        preview_changed = (
            self.gamepad_preview_button != DEFAULT_GAMEPAD_PREVIEW_BUTTON
            or self.gamepad_preview_mode != DEFAULT_GAMEPAD_PREVIEW_MODE
        )
        preview_mode = tr("Hold") if self.gamepad_preview_mode == "hold" else tr("Toggle")
        help_line = (
            tr("Gamepad help button: unassigned")
            if self.gamepad_help_button is None
            else tr("Gamepad {button}: open / close this help").format(
                button=_gamepad_button_label(self.gamepad_help_button)
            )
        )
        preview_line = (
            tr("Gamepad range/floor button: unassigned")
            if self.gamepad_preview_button is None
            else tr("Gamepad {button}: {mode} reachable-area preview").format(
                button=_gamepad_button_label(self.gamepad_preview_button),
                mode=preview_mode,
            )
        )
        floor_line = (
            tr("Gamepad floor inspection: unavailable (button unassigned)")
            if self.gamepad_preview_button is None
            else tr(
                "Hold {button} + Up/Down: view another floor (Stages 3–7)"
                if self.gamepad_preview_mode == "hold"
                else "Toggle {button}, then Up/Down: view another floor (Stages 3–7)"
            ).format(button=_gamepad_button_label(self.gamepad_preview_button))
        )
        trail_line = (
            tr("B: follow your trail one step toward base (Stage 7)")
            if self.gamepad_trail_button is None
            else tr("B / {button}: follow your trail one step toward base (Stage 7)").format(
                button=_gamepad_button_label(self.gamepad_trail_button)
            )
        )
        controls = (
            ("Arrow keys / WASD / Gamepad D-pad / left stick: move; button 0 confirm", False),
            (help_line, help_changed),
            ("F: toggle reachable-area preview", False),
            (trail_line, self.gamepad_trail_button != DEFAULT_GAMEPAD_TRAIL_BUTTON),
            (preview_line, preview_changed),
            ("M: enter map and entity display mode (cannot be undone)", False),
            ("Shift + Up/Down: view another floor (Stages 3–7)", False),
            (floor_line, preview_changed),
            ("S: show the seed", False),
            ("Q / Esc: quit the stage", False),
        )
        if self.supports_horizontal_view:
            controls = controls[:1] + (
                ("When the field does not fit: Shift + Left/Right to scroll without moving", False),
            ) + controls[1:]
        for index, (line, changed) in enumerate(controls):
            self._draw_text(
                (8, 7 + MENU_ROW_SPACING * index),
                tr(line),
                COLOR_MAP[CI_YELLOW] if changed else COLOR_MAP["default"],
            )
        return_y = 7 + MENU_ROW_SPACING * (len(controls) - 1) + 2
        self._draw_text(
            (8, return_y),
            tr("Press any key to return")
            if self.gamepad_help_button is None
            else tr("Press any key or {button} to return").format(
                button=_gamepad_button_label(self.gamepad_help_button)
            ),
            (145, 150, 160),
        )
        self._flip()
        while not self._closed:
            self._pump()
            if self._next_key_event() is not None:
                return
            if (
                self.gamepad_help_button is not None
                and self.gamepad_help_button in self._gamepad_pressed_buttons
            ):
                return
            self._wait_for_input()

    settings_menu = _menu_method(PygletSettingsMixin.settings_menu)
    gamepad_button_settings_menu = _menu_method(PygletSettingsMixin.gamepad_button_settings_menu)

    @_menu_method
    def select_stage(self, stage_numbers: tuple[int, ...] = d.PUBLIC_STAGE_NUMBERS) -> int:
        """
        Displays a stage selection menu where the user can navigate with arrow keys or D-pad,
        and confirm with Enter (or gamepad button 0), or directly press numeric keys or Q/ESC.

        The selected option has a leading ">" and is bold.

        Returns:
            int: The selected stage number (1, 2, ...), or 0 if "Quit" is chosen.
        """
        assert len(stage_numbers) <= 9
        # Back to a one-floor window after a two-floor view.
        self._leave_floor_pair_view()

        options = [tr("[q]uit")]
        for n in stage_numbers:
            options.append(tr("Stage {number}").format(number=f"[{n}]"))
        options.append(tr("[s]ettings"))

        current_index = 1  # Initial selection: stage 1
        settings_index = len(options) - 1
        stage_rows = (len(stage_numbers) + 2) // 3
        positions = [(0, 0)] + [
            (i % 3, 1 + i // 3) for i in range(len(stage_numbers))
        ] + [(0, stage_rows + 1)]

        def move_selection(dx, dy):
            col, row = positions[current_index]
            if dy:
                target_row = (row + dy) % (stage_rows + 2)
                candidates = [i for i, (_, r) in enumerate(positions) if r == target_row]
                return min(candidates, key=lambda i: abs(positions[i][0] - col))
            target = (col + dx, row)
            return positions.index(target) if target in positions else current_index

        while True:
            self._clear_drawables()
            self._menu_mouse_regions = []
            self._menu_hover_regions = []
            self._draw_text(
                (8, 5),
                tr("Stage Selection"),
                COLOR_MAP[CI_YELLOW],
                bold=True,
            )

            base_x = 8
            base_y = 8
            for i, option in enumerate(options):
                text = f"{'>' if i == current_index else ' '} {option}"
                col, row = positions[i]
                display_row = row + (2 if i == settings_index else 1 if i else 0)
                self._draw_text(
                    (base_x + 22 * col, base_y + MENU_ROW_SPACING * display_row),
                    text,
                    COLOR_MAP["default"],
                    bold=(i == current_index),
                )
                x = base_x + 22 * col
                y = base_y + MENU_ROW_SPACING * display_row
                symbol = (pgkey.Q if i == 0 else pgkey.S if i == settings_index
                          else next(key for key, value in _DIGIT_KEYS.items()
                                    if int(value) == stage_numbers[i - 1]))
                width = max(3, self._text_width(text, bold=i == current_index)
                            / self._menu_cell_size_x)
                self._menu_mouse_regions.append((x, y - 0.2, x + width, y + 1, [symbol]))
                self._menu_hover_regions.append((x, y - 0.2, x + width, y + 1, i))
            help_y = base_y + MENU_ROW_SPACING * (stage_rows + 3) + 2
            self._draw_text(
                (8, help_y),
                tr("[h]elp: controls (gamepad button unassigned)")
                if self.gamepad_help_button is None
                else tr("[h]elp / {button}: controls").format(
                    button=_gamepad_button_label(self.gamepad_help_button)
                ),
                (145, 150, 160),
            )
            if self.supports_fullscreen_toggle:
                self._draw_text(
                    (8, help_y + MENU_ROW_SPACING),
                    tr("F11: toggle fullscreen"),
                    (145, 150, 160),
                )

            self._flip()

            while True:
                self._pump()
                if self._closed:
                    return 0
                hovered = self._menu_hover_selection(current_index)
                if hovered != current_index:
                    current_index = hovered
                    break
                # SpriteUI recalculates its cell and camera dimensions in the
                # resize callback. Rebuild this menu as soon as that callback
                # has run, rather than waiting for a key press to redraw it.
                if self._resize_redraw_pending:
                    self._resize_redraw_pending = False
                    break

                if 0 in self._gamepad_pressed_buttons:
                    if current_index == 0:
                        return 0
                    if current_index == settings_index:
                        self.settings_menu()
                        self._discard_queued_key(pgkey.ESCAPE)
                        break
                    return stage_numbers[current_index - 1]
                if self.gamepad_help_button in self._gamepad_pressed_buttons:
                    self.controls_menu()
                    break

                event = self._next_key_event()
                if event is not None:
                    symbol, _ = event
                    if symbol == pgkey.UP:
                        current_index = move_selection(0, -1)
                    elif symbol == pgkey.DOWN:
                        current_index = move_selection(0, 1)
                    elif symbol == pgkey.LEFT:
                        current_index = move_selection(-1, 0)
                    elif symbol == pgkey.RIGHT:
                        current_index = move_selection(1, 0)
                    elif symbol in (pgkey.RETURN, pgkey.NUM_ENTER):
                        if current_index == 0:
                            return 0
                        if current_index == settings_index:
                            self.settings_menu()
                            self._discard_queued_key(pgkey.ESCAPE)
                            break
                        return stage_numbers[current_index - 1]
                    elif symbol == pgkey.S:
                        self.settings_menu()
                        self._discard_queued_key(pgkey.ESCAPE)
                        break
                    elif symbol == pgkey.H:
                        self.controls_menu()
                        break
                    elif symbol in (pgkey.Q, pgkey.ESCAPE):
                        return 0
                    elif symbol in _DIGIT_KEYS:
                        n = int(_DIGIT_KEYS[symbol])
                        if n in stage_numbers:
                            return n
                    break

                controller = self.controller
                if controller:
                    direction = self._controller_direction(controller)
                    if direction != self.gamepad_previous_direction:
                        self.gamepad_previous_direction = direction
                        if direction != (0, 0):
                            current_index = move_selection(*direction)
                            break

                self._wait_for_input()
