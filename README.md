# ARLQ, another rogue-like quest game

ARLQ (Another Rogue-Like Quest) is a rogue-like game created
through collaboration between humans and AIs. This repository contains
the Python implementation with Pyglet and Blessed terminal frontends.

<p align="center">
  <a href="https://pypi.org/project/arlq/">
    <img alt="PyPI version" src="https://img.shields.io/pypi/v/arlq" />
  </a>
  <a href="https://pepy.tech/projects/arlq">
    <img alt="PyPI downloads" src="https://static.pepy.tech/personalized-badge/arlq?period=total&units=INTERNATIONAL_SYSTEM&left_color=BLACK&right_color=GREEN&left_text=downloads" />
  </a>
  <a href="https://www.python.org/">
    <img alt="Python 3.9-3.14" src="https://img.shields.io/badge/Python-3.9--3.14-3776AB?logo=python&logoColor=white" />
  </a>
</p>

![](screenshot-arlq-sprites.png)

<a href="docs/images/screenshot2.png"><img src="docs/images/screenshot2.png" width="160" alt="Screenshot 2" /></a>
<a href="docs/images/screenshot3.png"><img src="docs/images/screenshot3.png" width="160" alt="Screenshot 3" /></a>
<a href="docs/images/screenshot4.png"><img src="docs/images/screenshot4.png" width="160" alt="Screenshot 4" /></a>
<a href="docs/images/screenshot5.png"><img src="docs/images/screenshot5.png" width="160" alt="Screenshot 5" /></a>

## Installation Instructions

ARLQ requires Python 3.9 or later. Install the latest released version with:

```bash
pipx install arlq
```

To install the latest development version directly from GitHub instead, use:

```bash
pipx install git+https://github.com/tos-kamiya/arlq
```

The required Pyglet and Blessed dependencies are installed automatically.
Once installed, the `arlq`, `arlq-sprites`, and `arlq-cli` commands become available.

```bash
arlq
arlq-sprites
arlq-cli
```

`arlq-cli` runs in a terminal, `arlq` opens a character-based GUI, and
`arlq-sprites` opens a GUI with character sprites. `arlq --terminal` also
starts the terminal version, and `arlq --sprites` the sprite GUI version.

Use `arlq-sprites --samurai` to play with the samurai character sprites.

<details>
  <summary>Command-line options</summary>

## Command-line options

| Option | Description |
| --- | --- |
| `--version` | Show the version. |
| `--rematch` | Replay the most recently started stage with the same seed. It cannot be combined with `--seed`. You may also specify `--stage` if it matches the saved stage. |
| `--seed VALUE` | Select an integer seed or a versioned seed string. |
| `--stage 1` to `--stage 9` | Select a stage directly (every stage can also be chosen from the stage selection menu). Stage 5 is a compact member-ability trial; Stage 6 is a three-floor boss and treasure dungeon with a 2,000-turn limit; Stage 7 is a six-floor survey mission; Stage 8 is a one-screen Mason and Mini-Juggernaut tutorial; Stage 9 is the Juggernaut stage. |
| `--lang en`, `--lang ja`, `--lang auto` | Choose the language of in-game messages and the stage-select screen. `auto` (the default) detects it from the locale. Status-bar labels and item names stay in English. |
| `-T` / `--large-torch` | Difficulty option. Widen the field of view. |
| `-t` / `--small-torch` | Difficulty option. Narrow the field of view. |
| `--allow-screensaver` | GUI only. Let the screensaver and display sleep start as usual. By default the GUI keeps them off while the game runs. |
| `--debug-show-entities` | Show undiscovered entities. |

In a versioned seed such as `v6.10.1-none-6.1-123`, `none` means no options, and the stage suffix `.1` selects the current Stage 6 roster; `.0` selects the roster without Iris for older traces. Seeds with the previous format remain readable.

At game start, the stage and seed are saved to `arlq/last-seed` under the user
cache directory. `--rematch` alone starts the saved stage directly. It is an
error if combined with `--seed`, if `--stage` differs from the saved stage, or if
no valid saved value exists.

The game uses its own MT19937 generator, so the same game version, seed, and
options reproduce layouts across Python versions.

</details>

<details>
  <summary>Screen and controls</summary>

## Screen and controls

Screens and controls common to `arlq-cli`, `arlq`, and `arlq-sprites`:

- The stage selector arranges `[1]` through `[6]` in two columns and three rows; select a stage directly with a number key.
- Control the player character (`@` in `arlq-cli` and `arlq`) using the arrow keys or WASD.
- Your vision is centered on your location, and explored areas remain visible on the automap.
- After contacting an enemy, its party composition remains in brackets, such as `[aaw]`, to the left of event messages.
- Temporary status popups appear near the player, while event messages appear at the bottom of the screen.
- The LP gauge is blue while LP exceeds its maximum. The background behind `@` turns yellow at 40 LP or below and red at 20 LP or below.

Controls in `arlq` and `arlq-sprites`:

**Gamepad**

Use the D-pad or left stick to move. You can change the controls help and
range / floor preview buttons in `Settings` → `Gamepad button settings`.

**Mouse**

Hover over a stage or menu option to highlight it, and click to select it.
In settings, click the left or right side of a value to change it, then click
its apply control or select Back to discard changes.

Hover over a map cell to preview a route. The route treats unexplored cells
as clear, except at the map edge, and avoids visible obstacles such as monsters
unless they occupy the destination.

Left-click a map cell to move toward it. If newly revealed terrain or obstacles
change the remaining route, movement stops before the next step. Taking damage
also stops movement.

### Reading the stage progress marks

In Stages 3, 4, and 6, a row of marks at the bottom left of the map shows the
stage's progress; the floor on display appears at the bottom right, such as
`2/3`. Every mark follows the same rule:

- **Grey**: not done yet.
- **Grey with a floor number**, such as `K2`: its location is known. `?`
  means it was found but has since moved to an unknown floor.
- **White**: done.

| Mark | Stages | Floor number appears | White when |
| --- | --- | --- | --- |
| Elves `I` `J` `K` `H` `L` `S` | 3, 4 | When the elf is identified, by contact or in view with the fairy `n`. Meeting the Isolated Elf (`I`) reveals every elf's floor. `L`, who keeps moving, shows `?` once met. | You met it with its condition fulfilled. |
| Rare Chimera `C` | 3, 4 | Each floor where it has been identified, such as `C23`. | Defeated. |
| Party members `D` `G` `H` `I` `J` `K` `R` `S` `Y` | 6 | When you see it. A member who leaves the party stays known: one stopped by a barrier waits where it stopped, and one replaced in a full party goes back near the first-floor bridgehead (`1`). When waiting members scatter to random floors, each member you have seen shows `?`. In the party it shows `@`. | In the party (`@`). |
| Stage boss `W` / `F'` | 3, 4, 6 | When it is identified and stands on an explored cell. | Defeated. |
| Dungeon Core `[*]` | 6 | When it appears, on the defeat of `F'`. | Destroyed. |
| Treasure chest `[T]` | 3, 4, 6 | When it is unsealed. | Taken. |

After Iris is discovered, her mark includes `+` when she has a ration and `-`
when she does not. For example, `I+@` means she is in the party with a ration,
while `I-3` means she is waiting on floor 3 without one.

The floor number of the boss, the core, and the chest disappears once they are
done, as they leave the map.

In the character GUI (`arlq`), the bundled
[Courier Prime font](https://fonts.google.com/specimen/Courier+Prime) is used
for map symbols, status statistics and shard count, the right-side strength
column, short status popups, and the progress and floor overlays.
Menus, dialogue, and the message log use the system's monospace font.

### Terminal version: `arlq-cli`

The terminal must be at least 80 columns by 24 lines.
If the terminal is too small, the resize prompt draws a frame at the required
size. A missing right edge means more columns are needed, and a missing bottom
edge means more lines are needed.
Run `arlq-cli --wide` to display the map using two terminal columns per cell.
The strength column, progress marks, and floor label use normal-width text.
This mode requires at least 154 columns by
24 lines and **a terminal font that supports fullwidth characters**. Dialogue and
status messages retain their normal text size. Braille effects use two characters
per map cell for finer horizontal detail. The mode stays fixed for the entire run.

With `Two-floor view (Stage 7)` turned on (see `Settings`), Stage 7 shows two
adjacent floors, one above the other, joined at the row they share. The floor you
are not on is dimmed, and the shared row shows your current floor's side of it.
The pair changes only when you move to a floor outside it. Shift+Up/Down (Shift+W/S
in `arlq-cli`) moves the pair one floor; a pair that holds your floor stays, and
any other pair is shown until your next move. This view needs a
terminal of at least 45 lines; until it is that tall, the Stage 7 screen asks you
to resize it (Esc or `q` still quits). Menus and the other stages still need only 24 lines.

### Sprite GUI version: `arlq-sprites`

The sprite GUI uses bundled Courier Prime for map text, status statistics and
shard count, strength labels, short status popups, and the progress and floor
overlays. The right-side strength
column reserves space based on Courier Prime's measured glyph widths. Menus,
dialogue, the message log, and hover names use the system's monospace font.

After you select a stage, the game shows its opening message while it prepares
the sprites and terrain for play. Stages without an opening message show
“[Preparing display...]”.

**Window**: The window can be resized in both dimensions. Press F11 to toggle
fullscreen on the window's current monitor. If the window is narrower than the
field, the camera follows the player;
Shift+Left/Right scrolls the view three cells at a time.

The attack-power ranking overlays the right edge of the field. The initial
window width fits the field.

The player's position in the attack-power ranking moves vertically to make room
for more monsters.

**Player**: The sprite changes when the player's sword is one obtained from a
Chimera or Rare Chimera. The LP gauge
appears just above the player, as in a fighting game. The disc under the player
shows its LP status. When LP runs out, the player sinks for a moment after its
last move and then lies collapsed on the final screen.

**Monsters**: The disc under a monster shows whether it is identified and its
strength. Hover over a character to enlarge it and display its name above it.
Unidentified characters show no name.

</details>

<details>
  <summary>Game settings</summary>

## Game settings

`Settings` on the stage selection screen (the `s` key) changes display and
control settings. Settings are saved in the per-user configuration directory and
used by every mode on later starts.

The items other than the gamepad ones can be given as command-line options.
However, an option is used for that run only and does not change the saved
settings. The settings screen shows the option values; applying it saves only
the items changed in the settings screen.

### Settings screen

In the settings screens, Up/Down selects an item and Left/Right changes its
value. Enter or Right opens a submenu (an item marked `->`). Enter applies the
changes and exits settings, and Esc cancels; in a submenu, Esc cancels the
submenu's changes and returns to `Settings`.

#### `Settings`

An asterisk marks settings that have no effect in the current mode; they can
still be saved for use in another mode.

| Settings item | Command-line option | Description |
| --- | --- | --- |
| `Interface scale` | `--scale FACTOR` | GUI display scale (`0.5` to `4.0`; default `1.0`). The settings screen selects it in 25% steps. In `arlq`, the scale sets the row height and the width of a map cell is measured from Courier Prime. |
| `Movement repeat interval` | `--key-repeat-interval SECONDS` | GUI movement repeat delay and interval while a direction is held (`0.1` to `1.0` seconds). `none` (`No repeat`, the default) disables it. |
| `Automatic repeat stop` | `--auto-repeat-stop on\|off` | Stops held movement near known hazards and visible entities (default: On). |
| `Two-floor view (Stage 7)` | `--two-floor-view on\|off` | Shows two adjacent Stage 7 floors stacked (default: Off). Works in all modes. `arlq` and `arlq-sprites` make the window taller during Stage 7 (`arlq` shows one floor when that does not fit on the screen; `arlq-sprites` shrinks the scale to fit, and in full screen); `arlq-cli` needs at least 45 lines. |
| `Field of view` | `-t` / `-T` | Sets the field-of-view size to `Small`, `Normal` (default), or `Large`. Works in all modes. Ignored when replaying a trace or a versioned seed string. |
| `Sprite display settings ->` | | Opens the submenu below. |
| `Gamepad button settings ->` | | Opens the submenu below. |
| `Reset all settings to defaults` | | Enter sets every setting, including those in the submenus, back to its default and exits settings. The saved settings are removed from the settings file. |

#### `Settings` → `Sprite display settings`

| Settings item | Command-line option | Description |
| --- | --- | --- |
| `Combat effect duration` | `--combat-effect-duration SECONDS` | Duration of combat and barrier damage effects (`0` to `0.5` seconds in 0.1-second steps; default `0.3`). 0 disables the effects and their delay. Used in every mode. |
| `Floor transition duration` | `--floor-transition-duration SECONDS` | Duration of the short scene `arlq-sprites` shows between floors (`0` to `1` second in 0.1-second steps; default `0.5`). 0 skips it. |
| `Character bobbing` | `--character-bobbing on\|off` | In `arlq-sprites`, makes the player and other eligible characters in view hop slightly after 5 seconds without input, then alternate heights every 0.7 seconds (default: On). |

#### `Settings` → `Gamepad button settings`

Gamepads work in the GUI versions (`arlq` and `arlq-sprites`). The items on this
screen have no command-line options.

| Settings item | Description |
| --- | --- |
| `Help button` | Button that shows the controls (button 0 to 12; default: button 3), or unassigned. |
| `Range / floor preview button` | Button for showing the area reachable with your remaining LP (button 0 to 12; default: button 2), or unassigned. It cannot be the same as the help button. |
| `Range / floor preview behavior` | Choose whether the preview shows only while the button is held (default) or toggles with each press. While it is shown, use the D-pad or left stick to view other floors in Stages 3–7. |
| `Trail return button (Stage 7)` | Button for taking one step back along your trail (default: left shoulder, button 4), or unassigned. It cannot share a button with help or preview. |
| `Load default settings ->` | Right resets the items on this screen to their defaults. |

In the GUI versions, pressing gamepad button 2 to 12 also assigns it to the selected item.

</details>

## Game Description

* **Objective**  
  Explore the dungeon and take on missions such as defeating a boss and claiming its treasure. Elves and party members can help in later stages.

  LP represents the player's life and decreases with movement or damage; reaching zero ends the game. Defeating monsters restores LP.

  Level represents the player's strength. Defeating monsters grants experience, which is added to the player's level.

  Every stage starts with 120 LP, temporarily above the normal maximum of 100, to give you more time to explore. Defeating monsters cannot replenish the excess. Returning after a defeat subtracts 6 LP, then guarantees a minimum of 20 LP, without imposing an upper limit. This does not grant the starting bonus again.

* **Player Support Features**

  | Feature | Description |
  | --- | --- |
  | Movement repeat | Holding a direction repeats movement when enabled. Automatic stopping is on by default before known hazards and visible entities, and after some special movement; release and press the direction again to resume. Change it in `Settings`, or with `--auto-repeat-stop off` for one run. |
  | Reachable area preview | Press `F` to highlight explored cells reachable with your remaining LP. A gamepad button can show the preview while held or toggle it. While viewing the preview, Up or Down inspects another floor in Stages 3–7; moving closes the keyboard preview. Unexplored cells and routes remain hidden. The estimate avoids displayed entities and stairs, does not break walls or count LP recovery, and excludes Marksman and Ivy damage, so actual reach may differ. |

* **Monsters**

  Unencountered monsters appear as `?`; contact reveals their type. Rank 1 Amoeba (`a`) is known from the start, while stronger ranks are identified separately. Monster identification persists across floors. In `arlq` and `arlq-cli`, the strength column shows identified monsters in white and unidentified ones in gray.

  Contact with an ordinary monster starts combat. You win when its level is at or below your attack power. Most victories raise your level and restore LP; some give no LP or drain LP or levels. Defeat by a stronger monster returns you to the checkpoint and clears your item. Losing twice in a row to the same monster instead sends you to a random location. Victories, stairs, and falls update the checkpoint.

  Defeating an ordinary monster replaces your item and removes poison or Spores. Some monsters, such as `d`, respawn. Defeating a stage boss unlocks its treasure; contact with `[T]` clears the stage.

* **Fairies**

  Unencountered fairies appear as `!`; contact reveals their type. Fairy identification resets on each floor. Fairies give a temporary benefit, with one at a time. Each monster combat encounter and Pegasus jump consumes one duration unit; a party encounter counts once.

* **Elves**

  Unidentified elves appear as `&`; contact reveals their type. They appear in Stages 3 and 4 and provide support when you meet certain conditions. Contact with an elf clears Spores; Lifebringer also cures poison.

* **Rare Monster Types and Empowered Monsters**  
  Rare variants have different effects: `A` (Rare Amoeba) grants extra levels, `C` (Rare Chimera) gives a cursed sword, and `E` (Rare Erebus) drains levels. Empowered monsters appear from Stage 2 onward. Rank 2 has the normal level × 3 + 10; rank 3 has three times the rank-2 level. Their rank marks (`b'` and `b"`) identify them as stronger, separate monster types.

* **Party Members**

  Stages 5, 6, and 7 feature party members whose abilities support combat and exploration. Up to two can accompany you at a time. The first stays with you; each later recruit replaces the second member. Members follow the path you take, in joining order, and move to your landing cell when you jump with Pegasus.

<details>
  <summary>Fairy List</summary>

## Fairy List

| Display & Name | Description                                                      |
| -------------- | ---------------------------------------------------------------- |
| **l** Loop Fairy | Appears from Stage 3 onward. Rewinds up to 80 turns on contact, or to the start if fewer turns have elapsed. |
| **n** Nomicon  | Reveals the type of every active monster and elf within the player's field of vision. |
| **o** Ocular   | Significantly extends the player's field of vision.              |
| **p** Pegasus  | Appears from Stage 2 onward. Helps the player overcome walls when a collision is imminent. Barrier landings require barrier immunity or G; R clears Golem walls at the landing point. |

Note on the Loop Fairy: The destination becomes the new anchor, and subsequent rewinds cannot go earlier than that anchor, even when using a Loop Fairy on another floor. Explored maps, monster identities, and learned elf and member locations remain known. Map knowledge is carried over as it stands immediately before the rewind, including any areas erased by a Vortex. The random generator continues from its current state through the rewind, so later encounters can differ. The path from the discarded future appears as cyan dots for 10 turns after the rewind.

</details>

<details>
  <summary>Stages, Monsters, and Party Members</summary>

## Stages, Monsters, and Party Members

### Stage 1: The First Dungeon

| Display & Name      | Description                                                                                                                                                       |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **a** Amoeba        | Weak enough to be defeated from the start. Useful for leveling up.                                                                                                |
| **A** Rare Amoeba   | Worth 10 experience instead of the usual 1. |
| **b** Bison         | The second weakest. Defeating it restores a large amount of LP. Hunt it when you're hungry.                                                                       |
| **c** Chimera       | Moderately strong. It carries a sword. Taking it raises combat power to 1.5x and lets you break up to three walls.                                               |
| **d** Komodo Dragon | Powerful but dangerous. Defeating it restores a large amount of LP, but leaves you poisoned, reducing combat power to one third (rounded up) until replaced.        |
| **D** Dragon        | Very strong; defeating it unlocks a treasure chest.                                                                                                               |

### Stage 2: Full-Size Dungeon

In addition to the monsters from Stage 1 except for Dragon, the following appear:

Stage 2 also features empowered Bison (`b'`). Stage 6 has Bison and Buffalo variants in Stage 6.

| Display & Name      | Description                                                                                                             |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| **C** Rare Chimera  | Its Cursed Sword gives 3x attack power. Each monster or elf contact and each wall broken costs an extra 10 LP. Like the normal sword, it can break up to three walls. |
| **e** Erebus        | Battling it drains your vitality by a small amount.                                                                     |
| **F** Fire Drake    | Extremely powerful; defeating it unseals the Fire Drake's treasure chest.                                               |
| **g** Golem         | When defeated, rocks scatter up to two tiles in each of the four diagonal directions around you, replacing any walls, barriers, or caltrops there. It yields no food. In the character GUI and terminal, explored rubble is marked with `+`. |
| **H** High Elf      | In Stage 2, a passive elf: contact reveals it without combat or a reward. |
| **X** Caltrop Plant | Contacting it scatters caltrops (`x`) around you in a checkerboard pattern centered on the contact cell, consistent at every location. It replaces walls and barriers but not Golem rubble. Hidden passages and pit climb points are protected from caltrops, rubble, and barriers. The rank-2 form `X'` scatters them one tile farther. |

Queued respawns are processed every 65 turns. Rare Erebus (`E`) and the Vortex
(`V`) can return on any Stage 4 floor. The Caltrop Plant (`X`), which appears
in Stages 2, 3, and 4, also respawns on a random floor; Stage 2 has one floor.

### Stage 3: Dungeon with Elves

Stage 3 has three connected floors and four elves: `I`, `J`, `K`, and `H`.
Empowered Bison, Chimeras, and Komodo Dragons (`b'`, `c'`, and `d'`) also
appear.

The HUD shows the current floor and the stage's progress marks (see
"Reading the stage progress marks" under "Screen and controls").
Use Shift+Up/Down in the GUI
or Shift+W/S in `arlq-cli` to inspect another floor (also available in Stages 4–7). Unexplored areas remain
hidden; moving returns the display to the player's floor.

#### Monsters

| Display & Name | Description |
| -------------- | ----------- |
| **m** Spore | Defeating it gives you Spores and clouds your vision. |
| **w** Wyrm | Worth 5 experience at every rank. Protected by a barrier. |
| **W** Dread Wyrm | Worth 5 experience at every rank. Protected by a barrier and unlocks the treasure chest when defeated. |

#### Elves

| Display & Name | Description |
| -------------- | ----------- |
| **I** Isolated Elf | Reveals information about the other elves. It is in a sealed room, which you must enter by breaking a wall with a sword, flying in with Pegasus, or using stairs or a Collapse. On the second and later contacts, it sends the player to a random location on the map. |
| **J** Javelin Elf | Follows the player and increases attack power by 25%. Returns with the player after defeat. |
| **K** Collector Elf | After you have defeated Rare Chimera (`C`), grants a permanent 1.2x attack enhancement and clears your held item. You need not still carry the cursed sword. The enhancement cannot break walls. |
| **H** High Elf | Grants the protective amulet after receiving help from any two of `I`, `J`, `K`, `L`, and `S` (only `I`, `J`, and `K` appear in Stage 3). |

The High Elf (`H`) and the Collector Elf (`K`) only show a message on the first contact made while their condition is unmet; any contact after that sends you to a random location on the map.

Entering a barrier (`=`) costs an extra 30 LP. The protective amulet removes
this cost unless you are holding the cursed sword. Collector and Javelin
bonuses stack with item modifiers, including swords and poison.

In `arlq` and `arlq-cli`, barriers have a red background and black glyph when they deal 30 LP damage. With G they have a red glyph on the normal background; when the amulet prevents their damage, the glyph is dim red.

In `arlq-sprites`, barriers are drawn as orange light rising from the floor. Around the player (their own cell and the eight around it), barriers shrink to about a quarter of the area with lower light when G reduces their damage, and turn into faint grey smoke when the amulet prevents their damage.

### Stage 4: Deep Labyrinth

Stage 4 has five connected floors and features elves, including some new ones. New monsters and traps also appear. The boss is the empowered Fire Drake (`F'`).

#### Monsters

| Display & Name | Description |
| -------------- | ----------- |
| **E** Rare Erebus | On defeat, reduces your level to two thirds, rounded down, with a minimum of 1. |
| **k** Marksman | Worth 3 experience. Shoots arrows along a horizontal or vertical line for 4 LP damage per hit, but not from an adjacent cell. Walls, stairs, fairies, waiting party members, treasure, and active monsters block arrows; caltrops (`x`), Collapse terrain (`O`), and barriers do not. Respawns on a 195-turn cycle after defeat. |

#### Traps

Traps are monsters with special abilities, such as disguising themselves as treasure chests or changing the field.

Unidentified traps appear as `?`. The Mimic appears with the same timing and symbol as the treasure chest.

| Display & Name | Description |
| -------------- | ----------- |
| **T** Mimic | Appears as a treasure chest after the stage boss is defeated. It has level 1; defeating it moves the player to a random position on the same floor. |
| **?** / **O** Collapse | When a Rogue is in the party and its `?` cell enters the field of view, pits (`O`) open in the four adjacent cells, except where a wall already exists. Otherwise, entering its `?` cell opens the pits. On the next move, entering a pit drops the player to the next floor. Defeating Collapse removes the `?`; it does not respawn. |
| **V** Vortex | Repositions nearby monsters, fairies, and treasure chests when defeated, and erases map memory in the affected area. A repeating 2×2 hatch pattern erases 100% of eligible cells within 90% of the radius and 75% from 90% to the edge. Collapses remain in place. Map memory lost to a Vortex is not restored by the Loop Fairy's rewind. |

#### Elves

| Display & Name | Description |
| -------------- | ----------- |
| **L** Lifebringer Elf | Each meeting cures poison, raises your permanent LP maximum by 5, up to 120, and restores LP to 120. L then disappears and returns on a random floor at a later 65-turn respawn tick. |
| **S** Sylvan Elf | Gives you fairy nectar. Fairies recruited afterward, except `l`, stay with you 1.25 times longer. |

### Stage 5: Training Ground

Stage 5 is a fixed-map training ground for trying enemy parties and the abilities of six Stage 6 party members (excluding Iris, the Fairy Seer, and the Yawning Cat). Defeated monsters do not respawn.

### Stage 6: Dungeon with a Party

Stage 6 is a three-floor dungeon starting at level 1. Recruit party members near the bridgehead and destroy the Dungeon Core within 2,000 turns, before it runs wild and the capital falls. Defeat the empowered Fire Drake (`F'`) to reveal the core; destroying it lifts the time limit and unseals the treasure chest. Watch out for Mimics as you claim the treasure. Returning to the floor 1 bridgehead restores LP to 60 if it is lower.

The core appears as `[*]`; either bracket is hidden when another map feature occupies its cell.

The status line shows the party members, `F'`, the core, and the treasure chest; see "Reading the stage progress marks" under "Screen and controls".

Deeper floors contain stronger monsters and barriers. Defeated monsters do not respawn. Unrecruited members scatter to random floors when you use a different staircase or pit from your previous floor change, and their known locations are cleared (their marks show `?`).

#### Party members

In Stage 6, H, J, and S cannot cross barriers. If they would enter a barrier, they leave the party and wait on their current cell; contact them again to recruit them.

| Display & Profession | Ability |
| --- | --- |
| **D** Dungeon Explorer | A dragon who became interested in humans while exploring ancient ruins. Lets you climb pits using a rope and travel through hidden passages. These are shown with green characters or light. |
| **G** Guardian | Reduces barrier damage from 30 LP to 5 LP per turn. |
| **H** Healer | Reduces the LP cost per turn to 0.75 and the defeat cost to 3. |
| **I** Iris | A talkative robot built in the capital's arsenal. She carries one ration and offers it if you collapse from hunger while she is in the party, preventing the game from ending. Entering a bridgehead with her refills the ration. |
| **J** Jester | Multiplies your experience by 1.5, leaves at level 100 or above, and can rejoin below level 100. |
| **K** Knight | Adds a fixed 40 to your attack power. |
| **R** Rogue | Identifies trap-type monsters (`M`, `g`, `X`, `E`) in view and opens Collapse pits. Breaks Golem walls and warns about pits and Rare Erebus, stopping key repeat after the current move. Negates each Marksman's odd-numbered shots. |
| **S** Fairy Seer | While in the party, identifies fairies in explored areas on every floor. |
| **Y** Yawning Cat | Patrols independently and reveals information a short distance away. |

Vertically adjacent monsters fight in parties of up to eight, combining their strength and experience; the highest LP reward applies. If a defeated party includes a sword-bearing `c`, its sword takes precedence over other items.

#### Monsters

| Display & Name | Description |
| --- | --- |
| **B** Buffalo | Attack power 8. Defeating it restores 90 LP and can raise LP to 5 above the current permanent maximum. Other monster recovery cannot replenish LP above the normal cap. |
| **f** / **f'** Flame cobra | Worth 5 experience. `f` places barriers on available cells immediately to its left and right; the empowered form `f'` places them in all four cardinal directions. |
| **i** Ivy | Base attack power 50. Ivies appear on floors 2 and 3. Each active Ivy deals 4 LP damage every turn when the player is directly above, below, left, or right of it. Rogue does not block this damage. |

### Stage 7: Survey Mission

Stage 7 is a deep, six-floor dungeon. Your mission is to recover the Dungeon Core shards scattered through it.
Because the expeditions are long, Iris.v2 comes with you. She carries up to five rations and a return-spell charm that brings you back to the bridgehead from deep in the dungeon.

However, if you use the return-spell charm on an expedition without recovering a Dungeon Core shard, you will be relieved of the mission.

The status line shows how many shards you have recovered.
`[(*)x2]` on the message line means you have recovered two Dungeon Core shards since the last return spell.

The trail of your last expedition (your route from leaving the bridgehead until you returned) is shown in the dungeon as cyan dots.
On a cell with the trail, press **B** or the assigned gamepad button (default: **left shoulder**, button 4) to take one step back toward the bridgehead along the trail.
If no connected route reaches the bridgehead, you stay in place.

#### Party members

Iris.v2, a new member, is in your party from the start.
`D` (Dungeon Explorer), `R` (Rogue), and `Y` (Yawning Cat) from Stage 6 also appear.

| Display & Profession | Ability |
| --- | --- |
| **I** Iris.v2 | In your party from the start. She introduces herself after the mission objective is displayed. If she is waiting outside the party when you change floors, she returns near the first-floor bridgehead. |

#### Monsters

The Hurlhorn (`h'`) is new. Every floor also has `a`, `A`, `b`, `B`, `c`, `d`, `E`, `g`, and `k`.

The monsters `e`, `f`, `i`, `m`, `X`, and `V'` each appear on one of floors 2–6, chosen per game.

| Display & Name | Description |
| --- | --- |
| **h'** Hurlhorn | Stepping into one while your attack is too low throws you on past it in the direction you moved (instead of a respawn), for 1 LP. You fly over caltrops, barriers, and collapse pits, and stop just before a wall, barricade, door, stair, bridgehead, or other character. With enough attack, you defeat it as usual. |
| **k** Marksman | In Stage 7, two Marksmen can be placed diagonally adjacent to each other. |
| **V'** Vortex | Has the same effects as `V`, and also repositions the player's party members. |

</details>

### Stage 8 prototype (Mason and Mini-Juggernaut tutorial)

`arlq --stage 8`, `arlq-sprites --stage 8`, and `arlq-cli --stage 8` open a single-screen tutorial introducing Stage 9's Mason (`M`) and Juggernaut (`N`) mechanics (in `arlq-sprites`, the opening skit draws the experimental device and the researcher as images, while the explosion is still ASCII art, and the lower partition is drawn as the steel bars of the cage the creatures were kept in; it is still a wall). The whole 37×13 facility is visible from the start, with walls on the west, east, and south and an open north exit. At the start of the stage, an experimental device overheats, a researcher (`R`) flees north-west, and the device explodes—blasting open the center two openings of the upper partition and both openings of the lower partition (leaving rubble `:` behind; the outer two upper openings are already open). Two 1×1 Mini-Juggernauts (`N`) start below the lower partition, advancing north every 2 turns and turning back if they bump into each other. There is no combat. Meet the Mason (`M`) nearby to build or remove barricades (`B`) by stepping onto the openings (`.`): seal off every path north for both Mini-Juggernauts to clear the stage before either reaches the open top row or your LP runs out.

### Stage 9 prototype

Run `arlq-cli --stage 9` to try the Juggernaut in the regular game loop. `arlq --stage 9` and `arlq-sprites --stage 9` also run it. The `arlq` window draws it as the terminal does, with the Juggernaut's cells as `N`, its route as red dots, and the barricade sites as yellow dots. the sprite GUI draws the Juggernaut, facing its next step, its projected route, the barricades, and, with the Mason in the party, a yellow dot on each explored barricade site, like the terminal's `.`, and the rubble of broken walls and barricades and the ruins of the bridgehead, which the terminal marks with `:`. Knights waiting to be met lie wounded on the floor. The Juggernaut (a 2×2 block of `N` cells) starts on 4F, begins moving on turn 250, and advances every 5 turns, even when you are on another floor. Each floor has three extra corridors that create loops. Each pair of adjacent floors starts with two connecting passages. Clearing a caltrop or breaking a Golem fragment on a floor boundary opens a passage between both floors. One room on 2F and two rooms each on 3F and 4F are filled with walls. The north edge of 1F starts sealed. Breaking through it to the surface triggers game over.

Use V to switch between tracking the Juggernaut and viewing your own floor. On each floor, red dots show the Juggernaut’s projected route up to the first room that has never entered the player’s field of view. M shows the map. Use `arlq-cli --stage 9 --seed 12345` to reproduce a map. Stage 9 records a trace like the other stages. Add `--output stage9.json` to save an extra copy and use `arlq-cli --trace stage9.json` to replay it. The Juggernaut’s attack power is fixed at 500; monsters overlapping its 2×2 footprint do not add to it and are not fought on contact with the Juggernaut. Iris.v3 (`I`) and the Mason (`M`) start in the party. Four Knights (`K`) start in the dungeon, one on each floor. Up to four more appear on random floors, one every 50 turns (eight in total). Knights placed on 1F are randomly placed at least 12 tiles from base by Manhattan distance. The vanguard failed to defeat the Juggernaut. On contact with a wounded Knight, Iris.v3 treats them with her reusable healing potion and they join immediately. Iris.v3 has three rations, each restoring the player to 30 LP when LP runs out. Entering the bridgehead on 1F restores LP to at least 60 and refills the rations if Iris.v3 is in the party. `ATK` shows the player’s attack power including all recruited Knights. The party follows your trail and is shown compactly, for example `@IK3M`; the sprite GUI draws Iris.v3, one Knight with the number of Knights in the party beside it (from two), and the Mason. The status line shows the recruited Knights, for example `K: 3/8`. Within each floor, every other tile along room boundaries can hold a barricade. A four-tile opening has sites in a `._._` or `_._.` pattern. With the Mason in the party, stepping onto an eligible tile builds a barricade (`B`) and stepping onto it again removes it. A tile cleared by breaking a wall or stepping on a caltrop remains open that turn. Barricades block movement like walls. Caltrops (`x`) and Golem fragments (`G`) can replace them. The Juggernaut can break barricades, Golem fragments and the bridgehead, leaving rubble (`:`). Once the bridgehead turns to rubble, it no longer restores LP or refills rations. The Juggernaut plans one room at a time. It takes an open route north if available, then considers open routes to either side without returning to the room it just left. If neither option is available, it tries to break through to the north. Golem fragments do not close a route: the Juggernaut breaks them, taking as long as a wall. Within each room it takes the quickest route, counting the time it spends breaking walls and fragments. Each floor starts with one Nomicon (`n`), one Ocular (`o`), and two Pegasi (`p`). Regular monsters from Stage 4 populate all four floors, including two solitary Chimeras (`c`) and four rank-1 Ivies (`i`) per floor. Each floor starts with one buffalo (`B`). Initial bison (`b`) counts from 1F to 4F are 4, 3, 3, and 3, and Komodo dragon (`d`) counts are 4, 4, 4, and 3. All bison and Komodo dragons start at rank 1 and are placed separately for LP recovery. Normal amoebas (`a`) also start alone on 1F. Four lone Hurlhorns appear on each floor: rank 2 (`h'`) / rank 3 (`h''`) counts are 4/0 on 1F, 2/2 on 2F, 0/4 on 3F, and 0/4 on 4F. They favor positions with long throws to the left or right and can throw a player who is too weak to defeat them. One `e` and one `m` are placed on two different floors chosen from 2F through 4F. Each floor has one rare amoeba (`A`), and two more are placed on floors chosen at random. During initial placement and respawns, other monsters have a 50% chance to try spawning beside another monster of the same species, including different ranks, in groups of up to three. Vertical groups fight as a party. Marksmen (`k` and `k'`) pair up diagonally, at most two together, and fight individually. If a monster does not spawn beside another, it tries to spawn alone. Two rank-1 `w` monsters appear on 3F. The starting counts of regular and empowered marksmen (`k` / `k'`) are 1/0 on 1F, 2/1 on 2F, 1/2 on 3F, and 0/3 on 4F. Eligible defeated monsters respawn under the usual rules. Movement spends LP, and defeating monsters can recover it. Matching or exceeding the Juggernaut’s attack power on contact defeats it and immediately clears the stage. A victory plays the boss defeat effect and drops no treasure. On defeat, the party respawns together at its checkpoint with the usual LP penalty and item loss. If the Juggernaut covers the checkpoint or defeats the party twice in a row, the party respawns on another open tile when available.

## Troubleshooting

### The player flickers back to the previous cell (Linux, Wayland)

In a Wayland session (such as Ubuntu's default GNOME session), the GUI versions run through XWayland. With an NVIDIA GPU and an XWayland older than 24.1, which does not support explicit sync, the display can briefly show an older frame. In `arlq-sprites`, this can make the player seem to jump back to the previous cell for a moment when you move quickly, especially in a large or maximized window. The game itself draws the frames correctly.

If you see this flicker, choose **Ubuntu on Xorg** on the login screen and run the game in that session. Updating to XWayland 24.1 or later, together with a driver and compositor that support explicit sync, should also fix it.

## Development commands

```bash
uv run -p .venv/bin/python python -m compileall src
uv run -p .venv/bin/python python -c "import arlq"
uv run -p .venv/bin/python pytest
uv run -p .venv/bin/python ruff check src
```

## Acknowledgments

ChatGPT, Gemini, Claude, and Grok contributed to the design and implementation of this game. Their assistance is gratefully acknowledged.

## License

This project is licensed under the BSD-2 license.
