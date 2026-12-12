"""Settings screens for the Pyglet frontends."""

from pyglet.window import key as pgkey

from . import defs as d
from .i18n import t as tr
from .settings import clear_default_settings, gamepad_preview_label


class PygletSettingsMixin:
    def settings_menu(self) -> None:
        """Show GUI settings and persist the selected display and input options."""
        from . import pyglet_funcs as gui
        current_index = min(
            range(len(gui.UI_SCALE_CHOICES)),
            key=lambda index: abs(gui.UI_SCALE_CHOICES[index] - self._menu_scale),
        )

        repeat_index = gui.KEY_REPEAT_CHOICES.index(self.key_repeat_interval) if self.key_repeat_interval in gui.KEY_REPEAT_CHOICES else 0
        auto_repeat_stop_enabled = self.auto_repeat_stop_enabled
        effect_index = d.COMBAT_EFFECT_SECONDS_CHOICES.index(
            self.combat_effect_seconds
        )
        transition_index = d.FLOOR_TRANSITION_SECONDS_CHOICES.index(
            self.floor_transition_seconds
        )
        bob_enabled = self.idle_bob_enabled
        two_floor_enabled = self.two_floor_view_enabled
        fov_index = (
            gui.FIELD_OF_VIEW_CHOICES.index(self.field_of_view)
            if self.field_of_view in gui.FIELD_OF_VIEW_CHOICES
            else gui.FIELD_OF_VIEW_CHOICES.index(gui.DEFAULT_FIELD_OF_VIEW)
        )
        # Every frontend shows the same rows, even where a setting has no effect.
        rows = ["scale", "repeat", "stop", "two_floor", "fov", "sprites", "gamepad", "reset"]
        # Set by the reset row: also restore the gamepad buttons on apply.
        reset_gamepad = False
        # Set by the reset row: remove default values from the settings file.
        reset_all = False
        initial = (current_index, repeat_index, auto_repeat_stop_enabled, effect_index,
                   transition_index, bob_enabled, two_floor_enabled, fov_index)
        row = 0

        def reset():
            nonlocal current_index, repeat_index, auto_repeat_stop_enabled
            nonlocal effect_index, transition_index, bob_enabled, two_floor_enabled, fov_index
            nonlocal reset_gamepad, reset_all
            current_index = gui.UI_SCALE_CHOICES.index(gui.DEFAULT_UI_SCALE)
            repeat_index = gui.KEY_REPEAT_CHOICES.index(gui.DEFAULT_KEY_REPEAT_INTERVAL)
            auto_repeat_stop_enabled = gui.DEFAULT_AUTO_REPEAT_STOP_ENABLED
            effect_index = d.COMBAT_EFFECT_SECONDS_CHOICES.index(d.COMBAT_EFFECT_SECONDS)
            transition_index = d.FLOOR_TRANSITION_SECONDS_CHOICES.index(
                d.FLOOR_TRANSITION_SECONDS
            )
            bob_enabled = d.IDLE_BOB_ENABLED
            two_floor_enabled = gui.DEFAULT_TWO_FLOOR_VIEW_ENABLED
            fov_index = gui.FIELD_OF_VIEW_CHOICES.index(gui.DEFAULT_FIELD_OF_VIEW)
            reset_gamepad = True
            reset_all = True

        def apply():
            # Save only what was changed here (or everything after a reset),
            # so command-line settings for this run are not saved by accident.
            def changed(index, value):
                return reset_all or initial[index] != value

            if changed(0, current_index):
                self.set_scale(gui.UI_SCALE_CHOICES[current_index])
            if changed(1, repeat_index):
                self.set_key_repeat_interval(gui.KEY_REPEAT_CHOICES[repeat_index])
            if changed(2, auto_repeat_stop_enabled):
                self.set_auto_repeat_stop_enabled(auto_repeat_stop_enabled)
            if changed(3, effect_index):
                self.set_combat_effect_seconds(d.COMBAT_EFFECT_SECONDS_CHOICES[effect_index])
            if changed(4, transition_index):
                self.set_floor_transition_seconds(
                    d.FLOOR_TRANSITION_SECONDS_CHOICES[transition_index]
                )
            if changed(5, bob_enabled):
                self.set_idle_bob_enabled(bob_enabled)
            if changed(6, two_floor_enabled):
                self.set_two_floor_view_enabled(two_floor_enabled)
            if changed(7, fov_index):
                self.set_field_of_view(gui.FIELD_OF_VIEW_CHOICES[fov_index])
            if reset_gamepad:
                self.set_gamepad_bindings(
                    gui.DEFAULT_GAMEPAD_HELP_BUTTON,
                    gui.DEFAULT_GAMEPAD_PREVIEW_BUTTON,
                    gui.DEFAULT_GAMEPAD_PREVIEW_MODE,
                    gui.DEFAULT_GAMEPAD_TRAIL_BUTTON,
                )
            if reset_all:
                self.set_move_glide_enabled(d.MOVE_GLIDE_ENABLED)
                clear_default_settings(gui._settings_path())

        selectable = len(rows)
        while True:
            selected = rows[row] if row >= 0 else None
            self._clear_drawables()
            self._menu_mouse_regions = []
            self._menu_hover_regions = []
            self._draw_text(
                (8, 5),
                tr("Settings"),
                gui.COLOR_MAP[gui.CI_YELLOW],
                bold=True,
            )
            self._menu_navigation_row(-1, row, 6.5, tr("Return to previous screen"), pgkey.ESCAPE)
            values = {
                "scale": (
                    tr("Interface scale"),
                    f"<  {int(gui.UI_SCALE_CHOICES[current_index] * 100)}%  >",
                ),
                "repeat": (
                    tr("Movement repeat interval"),
                    f"<  {tr('No repeat') if gui.KEY_REPEAT_CHOICES[repeat_index] is None else format(gui.KEY_REPEAT_CHOICES[repeat_index], '.1f') + 's'}  >",
                ),
                "stop": (
                    tr("Automatic repeat stop"),
                    f"<  {tr('On') if auto_repeat_stop_enabled else tr('Off')}  >",
                ),
                "two_floor": (
                    tr("Two-floor view (Stages 7 and 9)"),
                    f"<  {tr('On') if two_floor_enabled else tr('Off')}  >",
                ),
                "fov": (
                    tr("Field of view"),
                    f"<  {gui.field_of_view_label(gui.FIELD_OF_VIEW_CHOICES[fov_index])}  >",
                ),
                "gamepad": (tr("Gamepad button settings"), "->"),
                "sprites": (tr("Sprite display settings"), "->"),
                "reset": (tr("Reset all settings to defaults"), ""),
            }
            row_spacing = gui.MENU_ROW_SPACING
            for index, name in enumerate(rows):
                label, value = values[name]
                heading = f"{'>' if selected == name else ' '} {label}"
                color = gui.COLOR_MAP["default"]
                y = 8 + row_spacing * index
                self._draw_text((8, y), heading, color, bold=selected == name)
                self._draw_text(
                    (8, y),
                    value,
                    color,
                    bold=selected == name,
                    x_offset=self._text_width(heading, bold=selected == name)
                    + self._menu_cell_size_x,
                )
                value_start = 8 + self._text_width(heading, bold=selected == name) / self._menu_cell_size_x + 1
                value_end = value_start + self._text_width(value, bold=selected == name) / self._menu_cell_size_x
                if name in ("scale", "repeat", "stop", "two_floor", "fov"):
                    self._menu_mouse_row(index, row, y, value_start, value_end, spacing=row_spacing)
                    self._menu_apply_control(y, value_end + 2)
                else:
                    self._menu_mouse_row(index, row, y, action=pgkey.RETURN, spacing=row_spacing)
            help_y = 8 + row_spacing * len(rows) + row_spacing
            help_color = (145, 150, 160)
            self._draw_text(
                (8, help_y),
                tr("Up/Down: item   Left/Right: value   Enter / Right: open submenu"),
                help_color,
            )
            self._draw_text(
                (8, help_y + 1),
                tr("Enter / Gamepad button 0: apply or open   Esc / Gamepad button 1: cancel"),
                help_color,
            )
            self._flip()

            def change(step):
                nonlocal current_index, repeat_index, auto_repeat_stop_enabled
                nonlocal effect_index, transition_index, bob_enabled, two_floor_enabled, fov_index
                nonlocal row, reset_gamepad
                if selected == "scale":
                    current_index = min(len(gui.UI_SCALE_CHOICES) - 1, max(0, current_index + step))
                elif selected == "repeat":
                    repeat_index = min(len(gui.KEY_REPEAT_CHOICES) - 1, max(0, repeat_index + step))
                elif selected == "stop":
                    auto_repeat_stop_enabled = not auto_repeat_stop_enabled
                elif selected == "two_floor":
                    two_floor_enabled = not two_floor_enabled
                elif selected == "fov":
                    fov_index = min(len(gui.FIELD_OF_VIEW_CHOICES) - 1, max(0, fov_index + step))
                elif selected == "sprites" and step > 0:
                    result = self.sprite_settings_menu(
                        effect_index, transition_index, bob_enabled,
                    )
                    if result is not None:
                        effect_index, transition_index, bob_enabled = result
                        apply()
                        return True
                elif selected == "gamepad" and step > 0:
                    if self.gamepad_button_settings_menu():
                        # Buttons set there are saved there; keep them.
                        reset_gamepad = False
                        apply()
                        return True
                return False

            while True:
                self._pump()
                if self._closed:
                    return
                hovered = self._menu_hover_selection(row)
                if hovered != row:
                    row = hovered
                    break
                event = self._next_key_event()
                if event is not None:
                    symbol, _ = event
                    if symbol == pgkey.UP:
                        row = (row - 1 + 1) % (selectable + 1) - 1
                        break
                    if symbol == pgkey.DOWN:
                        row = (row + 1 + 1) % (selectable + 1) - 1
                        break
                    if symbol == pgkey.LEFT:
                        change(-1)
                        break
                    if symbol == pgkey.RIGHT:
                        if change(1):
                            return
                        break
                    if symbol == pgkey.F12:
                        apply()
                        return
                    if symbol in (pgkey.RETURN, pgkey.NUM_ENTER):
                        if row == -1:
                            return
                        if selected in ("sprites", "gamepad"):
                            if change(1):
                                return
                            break
                        if selected == "reset":
                            reset()
                        apply()
                        return
                    if symbol in (pgkey.ESCAPE, pgkey.Q):
                        return

                # Use the same navigation and value changes for the gamepad
                # as for the keyboard. Gamepad button 0 applies; button 1
                # cancels.
                direction = self._controller_direction(self.controller)
                if direction != self.gamepad_previous_direction:
                    self.gamepad_previous_direction = direction
                    if direction == (0, -1):
                        row = (row - 1 + 1) % (selectable + 1) - 1
                        break
                    if direction == (0, 1):
                        row = (row + 1 + 1) % (selectable + 1) - 1
                        break
                    if direction == (-1, 0):
                        change(-1)
                        break
                    if direction == (1, 0):
                        if change(1):
                            return
                        break
                if 0 in self._gamepad_pressed_buttons:
                    if row == -1:
                        return
                    if selected in ("sprites", "gamepad"):
                        if change(1):
                            return
                        break
                    if selected == "reset":
                        reset()
                    apply()
                    return
                if 1 in self._gamepad_pressed_buttons:
                    return

    def sprite_settings_menu(self, effect_index, transition_index, bob_enabled):
        """Edit sprite display options, returning confirmed changes."""
        from . import pyglet_funcs as gui

        row = 0
        while True:
            self._clear_drawables()
            self._menu_mouse_regions = []
            self._menu_hover_regions = []
            self._draw_text((8, 5), tr("Sprite display settings"),
                            gui.COLOR_MAP[gui.CI_YELLOW], bold=True)
            self._menu_navigation_row(-1, row, 6.5, tr("Return to previous screen"), pgkey.ESCAPE)
            values = (
                (tr("Combat effect duration"), f"{d.COMBAT_EFFECT_SECONDS_CHOICES[effect_index]:.1f}s"),
                (tr("Floor transition duration"), f"{d.FLOOR_TRANSITION_SECONDS_CHOICES[transition_index]:.1f}s"),
                (tr("Character bobbing"), tr("On") if bob_enabled else tr("Off")),
            )
            row_spacing = gui.MENU_ROW_SPACING
            for index, (label, value) in enumerate(values):
                if index > 0 and not getattr(self, "supports_floor_transition", False):
                    label += " *"
                heading = f"{'>' if row == index else ' '} {label}"
                pos = (8, 8 + row_spacing * index)
                self._draw_text(pos, heading, gui.COLOR_MAP["default"], bold=row == index)
                self._draw_text(pos, f"<  {value}  >", gui.COLOR_MAP["default"],
                                bold=row == index,
                                x_offset=self._text_width(heading, bold=row == index)
                                + self._menu_cell_size_x)
                value_start = 8 + self._text_width(heading, bold=row == index) / self._menu_cell_size_x + 1
                value_end = value_start + self._text_width(f"<  {value}  >", bold=row == index) / self._menu_cell_size_x
                self._menu_mouse_row(index, row, pos[1], value_start, value_end, spacing=row_spacing)
                self._menu_apply_control(pos[1], value_end + 2)
            help_y = 8 + row_spacing * len(values) + row_spacing
            self._draw_text((8, help_y), tr("Up/Down: item   Left/Right: value"), (145, 150, 160))
            self._draw_text((8, help_y + 1), tr("Enter / Gamepad button 0: apply   Esc / Gamepad button 1: cancel"),
                            (145, 150, 160))
            if not getattr(self, "supports_floor_transition", False):
                self._draw_text((8, help_y + 4), tr("* Has no effect in arlq."), (145, 150, 160))
            self._flip()

            while True:
                self._pump()
                if self._closed:
                    return None
                hovered = self._menu_hover_selection(row)
                if hovered != row:
                    row = hovered
                    break
                event = self._next_key_event()
                symbol = event[0] if event is not None else None
                if symbol in (pgkey.RETURN, pgkey.NUM_ENTER, pgkey.F12) or 0 in self._gamepad_pressed_buttons:
                    if row == -1 and symbol != pgkey.F12:
                        return None
                    return effect_index, transition_index, bob_enabled
                if symbol in (pgkey.ESCAPE, pgkey.Q) or 1 in self._gamepad_pressed_buttons:
                    return None
                direction = self._controller_direction(self.controller)
                gamepad_move = (0, 0)
                if direction != self.gamepad_previous_direction:
                    self.gamepad_previous_direction = direction
                    gamepad_move = direction
                if symbol == pgkey.UP or gamepad_move == (0, -1):
                    row = (row - 1 + 1) % (len(values) + 1) - 1
                    break
                if symbol == pgkey.DOWN or gamepad_move == (0, 1):
                    row = (row + 1 + 1) % (len(values) + 1) - 1
                    break
                step = (-1 if symbol == pgkey.LEFT or gamepad_move == (-1, 0)
                        else 1 if symbol == pgkey.RIGHT or gamepad_move == (1, 0) else 0)
                if step:
                    if row == 0:
                        effect_index = min(len(d.COMBAT_EFFECT_SECONDS_CHOICES) - 1,
                                           max(0, effect_index + step))
                    elif row == 1:
                        transition_index = min(len(d.FLOOR_TRANSITION_SECONDS_CHOICES) - 1,
                                               max(0, transition_index + step))
                    elif row == 2:
                        bob_enabled = not bob_enabled
                    break

    def gamepad_button_settings_menu(self) -> bool:
        """Configure gamepad mode buttons while keeping menu controls fixed."""
        from . import pyglet_funcs as gui
        buttons = {0: self.gamepad_help_button, 1: self.gamepad_preview_button,
                   3: self.gamepad_trail_button}
        preview_mode = self.gamepad_preview_mode
        row = 0

        def occupied_buttons():
            return tuple(button for index, button in buttons.items() if index != row)

        def change(step):
            nonlocal preview_mode
            if row == 4 and step > 0:
                buttons.update({
                    0: gui.DEFAULT_GAMEPAD_HELP_BUTTON,
                    1: gui.DEFAULT_GAMEPAD_PREVIEW_BUTTON,
                    3: gui.DEFAULT_GAMEPAD_TRAIL_BUTTON,
                })
                preview_mode = gui.DEFAULT_GAMEPAD_PREVIEW_MODE
            elif row in buttons:
                buttons[row] = gui._next_gamepad_button(
                    buttons[row], step, *occupied_buttons()
                )
            elif row == 2:
                preview_mode = "toggle" if preview_mode == "hold" else "hold"

        while True:
            self._clear_drawables()
            self._menu_mouse_regions = []
            self._menu_hover_regions = []
            self._draw_text(
                (8, 5), tr("Gamepad button settings"), gui.COLOR_MAP[gui.CI_YELLOW], bold=True
            )
            back_y = 6.5
            self._menu_navigation_row(-1, row, back_y, tr("Return to previous screen"), pgkey.ESCAPE)
            rows = (
                ("Help button", gui._gamepad_button_label(buttons[0])),
                (
                    "Range / floor preview button",
                    gui._gamepad_button_label(buttons[1]),
                ),
                (
                    "Range / floor preview behavior",
                    gamepad_preview_label(buttons[1], preview_mode),
                ),
                ("Trail return button (Stage 7)", gui._gamepad_button_label(buttons[3])),
                (f"{tr('Load default settings')} ->", ""),
            )
            row_spacing = gui.MENU_ROW_SPACING
            for index, (label, value) in enumerate(rows):
                y = 8 + index * row_spacing
                heading = f"{'>' if row == index else ' '} {tr(label)}"
                self._draw_text(
                    (8, y), heading, gui.COLOR_MAP["default"], bold=row == index
                )
                if value:
                    value = f"<  {value}  >"
                    self._draw_text(
                        (8, y),
                        value,
                        gui.COLOR_MAP["default"],
                        bold=row == index,
                        x_offset=self._text_width(heading, bold=row == index)
                        + self._menu_cell_size_x,
                    )
                    value_start = 8 + self._text_width(heading, bold=row == index) / self._menu_cell_size_x + 1
                    value_end = value_start + self._text_width(value, bold=row == index) / self._menu_cell_size_x
                    self._menu_mouse_row(index, row, y, value_start, value_end, spacing=row_spacing)
                    self._menu_apply_control(y, value_end + 2)
                else:
                    self._menu_mouse_row(index, row, y, action=pgkey.RIGHT, spacing=row_spacing)
            help_y = 8 + len(rows) * row_spacing + row_spacing
            help_color = (145, 150, 160)
            self._draw_text(
                (8, help_y),
                tr("Up/Down: item   Left/Right: change / load defaults with Right"),
                help_color,
            )
            self._draw_text(
                (8, help_y + 1),
                tr("Buttons 2-12: assign   Enter / button 0: apply and exit   Esc / button 1: cancel"),
                help_color,
            )
            self._flip()

            while True:
                self._pump()
                if self._closed:
                    return False
                hovered = self._menu_hover_selection(row)
                if hovered != row:
                    row = hovered
                    break

                event = self._next_key_event()
                if event is not None:
                    symbol, _ = event
                    if symbol == pgkey.UP:
                        row = (row - 1 + 1) % (len(rows) + 1) - 1
                        break
                    if symbol == pgkey.DOWN:
                        row = (row + 1 + 1) % (len(rows) + 1) - 1
                        break
                    if symbol in (pgkey.LEFT, pgkey.RIGHT):
                        step = -1 if symbol == pgkey.LEFT else 1
                        change(step)
                        break
                    if symbol in (pgkey.RETURN, pgkey.NUM_ENTER, pgkey.F12):
                        if row == -1 and symbol != pgkey.F12:
                            return False
                        self.set_gamepad_bindings(
                            buttons[0], buttons[1], preview_mode, buttons[3]
                        )
                        return True
                    if symbol in (pgkey.ESCAPE, pgkey.Q):
                        return False

                pressed_buttons = self._gamepad_pressed_buttons
                assign_button = next(
                    (button for button in gui.GAMEPAD_BUTTONS if button >= 2 and button in pressed_buttons),
                    None,
                )
                if assign_button is not None and row in buttons:
                    if assign_button not in occupied_buttons():
                        buttons[row] = assign_button
                    break

                direction = self._controller_direction(self.controller)
                if direction != self.gamepad_previous_direction:
                    self.gamepad_previous_direction = direction
                    if direction == (0, -1):
                        row = (row - 1 + 1) % (len(rows) + 1) - 1
                        break
                    if direction == (0, 1):
                        row = (row + 1 + 1) % (len(rows) + 1) - 1
                        break
                    if direction in ((-1, 0), (1, 0)):
                        change(direction[0])
                        break
                if 0 in pressed_buttons:
                    if row == -1:
                        return False
                    self.set_gamepad_bindings(
                        buttons[0], buttons[1], preview_mode, buttons[3]
                    )
                    return True
                if 1 in pressed_buttons:
                    return False
