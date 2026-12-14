"""Pyglet frontend with character sprites and the original text fallback."""

import json
import math
import os
import random
import time
from functools import partial
from pathlib import Path

import pyglet
if "PYGLET_DEBUG_GL" not in os.environ:
    pyglet.options["debug_gl"] = False
from pyglet.window import key as pgkey

from .. import defs as d
from .. import display as ui_display
from ..arlq import barrier_lp_damage
from ..game_events import Combat, FloorChanged, MemberJoined, Rewound
from ..i18n import t as tr
from ..pyglet_funcs import (
    CELL_SIZE_X,
    CELL_SIZE_Y,
    CI_BLUE,
    CI_GREEN,
    CI_RED,
    CI_YELLOW,
    COLOR_MAP,
    FLOOR_PAIR_FIELD_ROWS,
    FONT_HEIGHT_RATIO,
    MAX_UI_SCALE,
    MESSAGE_FONT_SIZE_SCALE,
    MIN_UI_SCALE,
    STRENGTH_COLUMN_PADDING,
    PygletUI,
    _font_glyph_metrics,
)
from .sprite_defs import (
    DUNGEON_CORE_CELL_UNITS,
    FLOOR_PAIR_DIM_ALPHA,
    FLOOR_PAIR_SCREEN_SHARE,
    GROUND_DISC_RADIUS,
    LOW_RESOLUTION_DETAIL_SCALE,
    NEIGHBOR_SCALE,
    ROCK_SPRITE,
    SPRITE_CELL_SIZE_X,
    SPRITE_GROUND_OFFSET_PIXELS,
    SPRITE_REFERENCE_PIXELS,
    TERRAIN_SIDE,
)
from .sprite_effects import SpriteEffectsMixin
from ..presentation import iris_ration_events
from ..treasure_particles import iris_v2_beside
from .sprite_fx import Presenter
from .sprite_images import (
    FOLLOWER_SCALE,
    GROUND_DISC_FLATTEN,
    LETTER_EM_DOTS,
    PILLAR_HEIGHT,
    PILLAR_RADIUS,
    RESPAWN_COLUMN_GAP_SHADE,
    RESPAWN_COLUMN_HEIGHT,
    RESPAWN_COLUMN_RADIUS,
    _luminance,
    barrier_image,
    brightened_image,
    gray_image,
    ground_disc_image,
    mipmapped,
    outlined_letter_image,
    pillar_image,
    pixel_glyph_mask,
    respawn_column_image,
    smoke_image,
    soft_outline_image,
    strength_shaded_image,
)
from .sprite_terrain import (
    BARRIER_REDUCED_SCALE,
    FLOOR_CHECKER_SHADE,
    FLOOR_PARTS,
    FLOOR_TINTS,
    STAGE_TERRAIN_THEMES,
    TERRAIN_EXPLORED_SHADE,
    TERRAIN_FILES,
    TERRAIN_THEMES,
    THEME_SPRITES,
    WALL_IMAGE_GAIN,
    WALL_PARTS,
    SpriteTerrainMixin,
    floor_depth_shade,
)

SPRITE_FILES = {
    '@': 'player.png',
    'a': 'amoeba.png',
    'A': 'rare-amoeba.png',
    'b': 'bison.png',
    'B': 'buffalo.png',
    'c': 'chimera.png',
    'd': 'comodo-dragon.png',
    'D': 'dragon.png',
    'T': 'treasure.png',
    'M': 'mimic.png',
    'l': 'loop-watch.png',
    'n': 'nomicon.png',
    'o': 'ocular.png',
    'C': 'rare-chimera.png',
    'F': 'fire-drake.png',
    'f': 'flame-cobra.png',
    'g': 'golem.png',
    'k': 'marksman.png',
    'h': 'hurlhorn.png',
    # Stage 7 Dungeon Core shard (drawn for the "*" of its "(*)"), in
    # variants with differently broken fracture faces (see SHARD_VARIANTS).
    'shard': 'core-shard.png',
    **{f'shard{k}': f'core-shard-{k}.png' for k in range(1, 6)},
    'V': 'vortex.png',
    'w': 'wyrm.png',
    'W': 'dread-wyrm.png',
    'm': 'spore.png',
    'e': 'erebus.png',
    'E': 'rare-erebus.png',
    'X': 'caltrop-plant.png',
    'i': 'ivy.png',
    'p': 'pegasus.png',
    'H': 'high-elf.png',
    'I': 'isolated-elf.png',
    'J': 'javelin-elf.png',
    'K': 'collector-elf.png',
    'L': 'lifebringer-elf.png',
    'S': 'sylvan-elf.png',
    # Not a glyph: the rubble drawn on walls a defeated Golem raised.
    'golem rock': 'golem-rock.png',
    # Not a glyph: the player collapsed from hunger, face down without a sword.
    'player collapsed': 'player-collapsed.png',
    'player kneeling': 'player-kneeling.png',
    # Not glyphs: the player holding a chimera's sword taken from it, or its
    # own sword glowing blue after the Collector Elf's blessing.
    'player sword': 'player-sword.png',
    'player cursed sword': 'player-cursed-sword.png',
    'player blessed': 'player-blessed.png',
    # Not a glyph: the plastic toy chest drawn for 'T' in Stage 5.
    'T-toy': 'treasure-toy.png',
    # Unidentified monsters (and traps), fairies and elves.
    '?': 'unknown-question.png',
    '!': 'unknown-exclamation.png',
    '&': 'unknown-ampersand.png',
}
# The unidentified symbols stand in a light pillar of their text color; the
# near-white symbol takes on only this fraction of that color.
UNKNOWN_SPRITES = ('?', '!', '&')
UNKNOWN_TINT = 0.4
# Their pillar is dimmed to this fraction, so it does not outshine the
# identified characters around it.
UNKNOWN_PILLAR = 0.21
# Their ground disc is darkened, if needed, to no brighter (by luminance) than
# the blue disc of a beatable identified monster.
UNKNOWN_DISC_REFERENCE = CI_BLUE
# Member sprite files are named '<job>-<gender>-<skin>.png': gender f, m, or
# n for a job drawn alike for both; skin l(ight), m(edium) or d(ark). The
# Dungeon Explorer, a dragon, has one build whose scales lean blue (l), sit
# midway (m) or lean green (d).
MEMBER_SPRITES = {'J': ('jester-n',), 'H': ('healer-f', 'healer-m'),
                  'R': ('rogue-n',), 'K': ('knight-n',),
                  'G': ('guardian-n',), 'D': ('explorer-n',),
                  'S': ('seer-f', 'seer-m'), 'M': ('mason-f', 'mason-m')}
CAT_SPRITE = 'yawning-cat'
SPRITE_FILES[CAT_SPRITE] = 'yawning-cat.png'
# Dungeon Core shard sprites: 'shard' and 'shard1' to 'shard5'.
SHARD_VARIANTS = 6
# The ground disc of the Stage 6 Dungeon Core and of a Stage 7 shard is the
# core's violet, not the text's yellow, which is the unidentified monsters'
# "?" disc color.
CORE_DISC_COLOR = (150, 95, 235)
# Stage 9's Juggernaut: one image over its 2x2 cells per facing, with its
# glow's light layer (see dev-samples/3d-stage1/build-juggernaut.py).
JUGGERNAUT_FACINGS = ('down', 'up', 'left', 'right')
# Draw these with sprites instead of the Pyglet text renderer.
STAGE9_DRAW_KEYS = ('juggernaut_glyphs', 'juggernaut_body', 'juggernaut_route',
                    'barricade_glyphs', 'mini_juggernauts')
# The size of the respawn column where a Stage 9 Knight joined the party,
# relative to a respawn's.
KNIGHT_JOIN_COLUMN_SIZE = 0.6
# Off for now: the column was not seen in play.
KNIGHT_JOIN_COLUMN = False
# Its height alone is scaled down again by this.
KNIGHT_JOIN_COLUMN_HEIGHT = 0.5
# The count of Stage 9's Knights in the party, as large as the messages shown
# beside the player, starts this many cell widths right of the Knight's cell.
PARTY_COUNT_X = 0.7
IRIS_SPRITE = 'robot-iris'
SPRITE_FILES[IRIS_SPRITE] = 'robot-iris.png'
# Stage 7's Iris.v2 shares Iris's glyph but wears a bandolier of ration cases.
IRIS_V2_SPRITE = 'robot-iris-v2'
SPRITE_FILES[IRIS_V2_SPRITE] = 'robot-iris-v2.png'
# Stage 9's Iris.v3: three ration cases and a holder of potions.
IRIS_V3_SPRITE = 'robot-iris-v3'
SPRITE_FILES[IRIS_V3_SPRITE] = 'robot-iris-v3.png'
# Stage 8's researcher, who flees the experimental device in the intro skit,
# facing down (the plain image), left, right or up.
RESEARCHER_SPRITE = 'researcher'
RESEARCHER_FACINGS = ('left', 'right', 'up')
SPRITE_FILES[RESEARCHER_SPRITE] = 'researcher.png'
SPRITE_FILES.update({f'{RESEARCHER_SPRITE} {facing}': f'researcher-{facing}.png'
                     for facing in RESEARCHER_FACINGS})
# The experimental device's image for each stage of the intro skit, by the
# glyph of its core cell ('*' with a red core is the critical stage too,
# as the device flickers while the researcher flees).
LAB_DEVICE_STAGES = ('idle', 'heat', 'critical')
LAB_DEVICE_STAGE_BY_CORE = {'=': 'idle', '*': 'heat', '!': 'critical'}
# The player's images facing up, left and right; facing down (the camera) is
# the plain image. Keys add the facing to the plain image's key, e.g.
# 'player sword left' for player-sword-left.png.
PLAYER_FACINGS = ('up', 'left', 'right')
PLAYER_FACING_BY_MOVE = {(0, -1): 'up', (0, 1): 'down', (-1, 0): 'left', (1, 0): 'right'}
PLAYER_SPRITE_FILES = {
    '@': 'player', 'player sword': 'player-sword',
    'player cursed sword': 'player-cursed-sword', 'player blessed': 'player-blessed',
}
SPRITE_FILES.update({f'{key} {facing}': f'{name}-{facing}.png'
                     for key, name in PLAYER_SPRITE_FILES.items()
                     for facing in PLAYER_FACINGS})
SPRITE_FILES.update({f'{key} {facing} {pose}': f'{name}-{facing}-{pose}.png'
                     for key, name in PLAYER_SPRITE_FILES.items()
                     for facing in ('down', *PLAYER_FACINGS)
                     for pose in ('walk-right', 'walk-left')})
MEMBER_SKINS = ('l', 'm', 'd')
SPRITE_FILES.update({f'{name}-{skin}': f'{name}-{skin}.png'
                     for names in MEMBER_SPRITES.values() for name in names
                     for skin in MEMBER_SKINS})
# Stage 9's Knights waiting to be met lie wounded on their backs, in the
# skin tone the standing Knight has.
WOUNDED_KNIGHT_SPRITE = 'knight-wounded'
SPRITE_FILES.update({f'{WOUNDED_KNIGHT_SPRITE}-{skin}': f'{WOUNDED_KNIGHT_SPRITE}-{skin}.png'
                     for skin in MEMBER_SKINS})
SPRITE_NAMES = {
    '@': 'Player', 'a': 'Amoeba', 'A': 'Rare Amoeba', 'b': 'Bison',
    'B': 'Buffalo', 'c': 'Chimera', 'C': 'Rare Chimera', 'd': 'Komodo Dragon',
    'D': 'Dragon', 'T': 'Treasure', 'M': 'Mimic', 'l': 'Loop Fairy',
    'n': 'Nomicon', 'o': 'Ocular', 'F': 'Fire Drake', 'f': 'Flame Cobra',
    'g': 'Golem', 'i': 'Ivy', 'k': 'Marksman', 'h': 'Hurlhorn',
    'shard': 'Dungeon Core Shard', 'V': 'Vortex', 'w': 'Wyrm',
    'W': 'Dread Wyrm', 'm': 'Spore', 'e': 'Erebus', 'E': 'Rare Erebus',
    'X': 'Caltrop Plant', 'p': 'Pegasus', 'H': 'High Elf', 'I': 'Isolated Elf',
    'J': 'Javelin Elf', 'K': 'Collector Elf', 'L': 'Lifebringer Elf',
    'S': 'Sylvan Elf', '?': 'Unidentified Monster',
    '!': 'Unidentified Fairy', '&': 'Unidentified Elf',
}
SPRITE_NAMES.update(dict.fromkeys(
    ('player sword', 'player cursed sword', 'player blessed', 'player collapsed',
     'player kneeling'), 'Player'))
SPRITE_NAMES.update(dict.fromkeys(
    (key for key in SPRITE_FILES
     if any(key.startswith(f'{base} ') for base in PLAYER_SPRITE_FILES)
     and key.endswith((*PLAYER_FACINGS, ' walk-right', ' walk-left'))), 'Player'))
SPRITE_NAMES.update({f'{name}-{skin}': role
                     for role, char in d.MEMBER_GLYPHS.items()
                     for name in MEMBER_SPRITES.get(char, ())
                     for skin in MEMBER_SKINS})
SPRITE_NAMES.update({f'shard{k}': SPRITE_NAMES['shard'] for k in range(1, SHARD_VARIANTS)})
SPRITE_NAMES[CAT_SPRITE] = d.MEMBER_YAWNING_CAT
SPRITE_NAMES.update({f'{WOUNDED_KNIGHT_SPRITE}-{skin}': d.MEMBER_KNIGHT for skin in MEMBER_SKINS})
SPRITE_NAMES[IRIS_SPRITE] = d.MEMBER_IRIS
SPRITE_NAMES[IRIS_V2_SPRITE] = d.MEMBER_IRIS_V2
SPRITE_NAMES[IRIS_V3_SPRITE] = d.MEMBER_IRIS_V3
SPRITE_NAMES.update(dict.fromkeys(
    (RESEARCHER_SPRITE, *(f'{RESEARCHER_SPRITE} {facing}' for facing in RESEARCHER_FACINGS)),
    'Researcher'))
# The camera turns to a Dungeon Core running wild only so far that it is in
# sight, with this many cell widths beside its cell.
CORE_CALAMITY_EDGE_CELLS = 1.5
# How strongly the core's light is added again over it at its full blaze.
CORE_CALAMITY_CORE_BLAZE = 0.55
# An elf the player has met (drawn without bold as text) is shown with its
# sprite and ground disc darkened to this fraction.
MET_ELF_SHADE = 0.6
# A dark translucent backing keeps the elf and treasure progress marks legible
# when the tall field sprites extend behind the bottom status row.
TEXT_PANEL_ALPHA = 112
TEXT_PANEL_PADDING = 4
# Field text kept as text (such as "+" and ".") is raised by this fraction of
# a cell, so it stays within its cell above the flagstone joint.
FIELD_TEXT_RAISE = 0.1
# Width of the strength column's sprite area in field cells. Each entry shows
# its character letter at the left, centred on the row, and once the player
# has identified that type (as on the field), the character's sprite behind
# it, at the same size as on the field (larger ones may overflow their row).
STRENGTH_SPRITE_CELLS = 1.35
STRENGTH_SPRITE_SCALE = 0.9
STRENGTH_SPACING_COMPRESSION = 0.15
STRENGTH_OPACITY = 204
HORIZONTAL_VIEW_SCROLL_CELLS = 3
HOVER_SCALE = 2.0
MOUSE_CURSOR_SECONDS = 3.0
# Character letters: the letter of each monster, fairy, party member
# (waiting or following) and Juggernaut, and of the treasure chest ('T'), the
# Dungeon Core and its shards ('*') and the bridgehead's two cells ('/' and
# '\'), the terminal's brackets left out, white with a black outline in a
# bundled pixel font, drawn at native resolution in front of its sprite (see
# also STRENGTH_SPRITE_CELLS). On the field its lower left is
# LETTER_FIELD_INSET (cell widths east, cell heights north) from that of the
# character's (lower left) cell, so it sits at the sprite's lower left (the
# fairy travelling with the player shows it centred just below itself). Each
# font dot is floor(UI scale) pixels square; the glyphs are read from the
# font at LETTER_SAMPLE_DOT pixels a dot.
LETTER_FONT_NAME = 'Press Start 2P'
LETTER_FONT_FILE = 'PressStart2P-Regular.ttf'
LETTER_SAMPLE_DOT = 8
LETTER_FIELD_INSET = (-0.2, 0.0)
# The terminal's letter for Stage 8's and Stage 9's Juggernauts.
JUGGERNAUT_LETTER = 'N'
# After the idle delay, characters in view hop between two heights every
# IDLE_BOB_INTERVAL seconds, all in step. The hop is whole texels of the
# low-resolution render target (1 window pixel at 100%).
IDLE_BOB_DELAY = 5.0
IDLE_BOB_INTERVAL = 0.7
IDLE_BOB_TEXELS = 2
# When the player's LP runs out, once its last turn has been shown, it sinks
# as far as an idle hop (its knees giving way) for COLLAPSE_SINK_SECONDS, and
# then lies collapsed ('player collapsed') on the final screen.
COLLAPSE_SINK_SECONDS = 0.45
# Empowered-rank marks, rendered as raised apostrophes in near-white resin and
# drawn white whatever the monster's strength color. They float at the upper
# right of the sprite instead of in the next cell: centre offset from the
# ground point in cell widths east and cell heights north.
MARK_FILES = {"'": 'mark-rank2.png', '"': 'mark-rank3.png'}
MARK_OFFSET = (0.6, 0.65)
# The player's LP gauge, drawn just above its head like a fighting game's:
# this fraction of its ground disc's width, this tall and this far above the
# head (both in cell widths), on a dark backing framed in this color.
# The gauge is fully opaque so its values remain legible over any field.
LP_GAUGE_WIDTH = 0.8
LP_GAUGE_HEIGHT = 0.22
LP_GAUGE_GAP = 0.52
LP_GAUGE_BACKING = (0, 0, 0, 255)
LP_GAUGE_FRAME = (235, 235, 235)
LP_GAUGE_OPACITY = 1.0
LP_GAUGE_RATION = (244, 190, 78)
# The gauge narrows while Iris.v2's ration dots sit beside it.
LP_GAUGE_WIDTH_WITH_RATIONS = 0.5
# A respawn cell where no character sprite is drawn (a hidden or text-only
# character) lights its column alone, in this neutral color, so the
# character's strength stays unknown.
RESPAWN_COLUMN_UNSEEN_COLOR = COLOR_MAP['default']
# The fairy travelling with the player floats small at its right shoulder:
# size relative to a normal sprite, and its ground point from the player's
# cell centre (cell widths east, cell heights north).
FAMILIAR_SIZE = 0.6
FAMILIAR_OFFSET = (0.7, 0.15)
# The landing image of the floor transition (see sprite_effects).
LANDING_FILE = 'stairs/stairs-landing.png'
_DIMMED_COLOR_MAP_VALUES = frozenset(
    (r // 2, g // 2, b // 2) for r, g, b in COLOR_MAP.values()
)
_ROW_LAYER_INDEX = {layer: index for index, layer in enumerate(SpriteTerrainMixin.ROW_LAYERS)}
_HOVER_LAYER_ORDER = {'hover': 9500, 'hover-mark': 9501, 'hover-name': 9502}
_RETAINED_DRAWABLES = frozenset({
    'tile', 'floor-copy', 'floor-backdrop', 'terrain-cell',
    'wall-cell', 'wall-rect', 'cage-bars', 'barricade',
    'barrier-cell', 'edge-shade', 'player-light',
    'sprite', 'strength-sprite', 'dungeon-core', 'dungeon-core-light',
    'juggernaut', 'juggernaut-light', 'mini-juggernaut', 'mini-juggernaut-light',
    'lab-device', 'barricade-site', 'juggernaut-route', 'loop_trail',
    'ration_dot', 'lp-gauge', 'sidebar-bg', 'text-panel', 'floor-pair-dim',
    'line', 'party-count', 'hover-name', 'letter',
})


class SpriteUI(SpriteTerrainMixin, SpriteEffectsMixin, PygletUI):
    """Reuse input, menus, visibility and glyph selection without duplicating rules."""

    _map_font_name = None
    _courier_hud_size = None
    supports_horizontal_view = True
    supports_fullscreen_toggle = True
    show_treasure_brackets = False
    show_core_brackets = False
    show_treasure_sparkles = False
    show_confetti_dots = False
    supports_floor_transition = True
    supports_idle_bob = True
    dim_protected_hazards = False

    # Decorations of the floor being drawn (see draw_stage), and the cells to
    # draw fallen rocks on once the characters of this frame are known.
    _decor = None
    _fallen_rock_draws = ()
    _field_text_cells = frozenset()
    # The player's cell this frame (None while viewing another floor), and
    # whether characters next to it are enlarged (off while drawing followers).
    _player_cell = None
    _enlarge_neighbors = True
    # Monster types the player has identified, for the strength column.
    _known_types = frozenset()
    _field_letter_group = None
    _strength_letter_group = None
    # Set while the other floor of the pair is drawn under its dark cover,
    # which does not reach the letters drawn at native resolution.
    _letters_under_cover = False
    # Current view and, while barriers are weakened, the player's cell that
    # cools the barrier stones around it.
    _cur_torched = None
    # The way the player last moved: 'down' (the camera), 'up', 'left' or
    # 'right'. Display only; no rule reads it.
    _player_facing = 'down'
    # The way the player attacked in the fight being shown (see
    # sprite_fx.Presenter); picks the slash image.
    _attack_facing = 'up'
    # The view the turn being presented leads to (see present_turn).
    _next_view = None
    _cooling_center = None
    _cooling_damage = None
    # The field being drawn, for stairs and pits that spread over neighbouring floor.
    _stage_field = None
    _stage_discovered_at = None
    # Terrain look of the stage being drawn (see TERRAIN_THEMES).
    _theme_images = {}
    _terrain_theme = 'ruins'
    _floor_tints = FLOOR_TINTS
    _floor_checker_shade = FLOOR_CHECKER_SHADE
    # Brightness factor of the floor for the floor depth shown (see floor_depth_shade).
    _floor_depth_shade = 1.0
    _wall_tints = TERRAIN_THEMES['ruins'][4]
    _respawn_glows = frozenset()
    _bridgehead_light_images = {}
    _bridgehead_ruins_images = {}
    _bridgehead_ruins_placement = None
    _dungeon_core_light_images = {}
    _juggernaut_images = {}
    _juggernaut_light_images = {}
    # Stage 8's 1x1 Mini-Juggernauts: one image per facing on its cell.
    _mini_juggernaut_images = {}
    _mini_juggernaut_light_images = {}
    # Stage 8's lower partition walls drawn as cage bars (d.DECOR_CAGE_BARS).
    _cage_image = None
    # Stage 8's experimental device in the intro skit: an image per stage,
    # placed over its three cells by lab-device.json.
    _lab_device_images = {}
    _lab_device_placement = None
    # The Juggernaut of the floor drawn: ((x, y) of its upper left cell,
    # facing) or None, Stage 8's AA Mini-Juggernaut glyphs, and its forecast route.
    _juggernaut_body = None
    _juggernaut_glyphs = ()
    _mini_juggernauts = ()
    _juggernaut_route = ()
    # The cells the Mason can build a barricade on, on the floor drawn.
    _barricade_sites = ()
    _wall_torch_images = {}
    # Respawn cells of this frame on known cells, and those whose column a
    # character's sprite has drawn.
    _respawn_draws = ()
    _respawn_columns_drawn = frozenset()
    _show_pit_up_marker = True
    _standing_turn = None
    _player_walk_pose = None
    _idle_bobbing = False
    # The cell of the chest that won the stage, drawn behind the player.
    _won_chest_cell = None
    # The cell the Stage 7 win's confetti centres on (see draw_win_confetti).
    _confetti_cell = None
    # While a turn is being presented the player still stands, even with no
    # LP left; it collapses only after (see present_turn).
    _presenting_turn = False
    # The player sinking just before it collapses (see _show_collapse).
    _player_sinking = False
    # Set while a Hurlhorn's throw draws the next frame without the player.
    _player_hidden = False
    stairs_under_checkpoint = True
    _seam_stairs = False
    # Whether Knights waiting to be met are drawn wounded (Stage 9).
    _wounded_knights = False
    # Stage 9's Knights in the party, drawn as one with this count beside it.
    _party_knights = 0
    # Where Stage 9's Knights joined the party last turn, as (floor, cell):
    # for the turn, a smaller respawn column stands around the Knight drawn
    # in the party, or where it joined when the party shows none.
    _knight_joins = ()
    _knight_join_draws = ()
    _knight_join_drawn = False
    # The window's height before the two-floor view grew it.
    _floor_pair_restore_height = None

    def _initialize_state(self):
        super()._initialize_state()
        self._switching_fullscreen = False
        self._presenter = Presenter()
        self._player_facing = 'down'
        self._player_kneeling = False
        # Sprites that hop while waiting for input, as (sprite, base y).
        self._bobbing = []
        self._bob_raised = False
        self._bob_clock = time.monotonic
        self._last_bob_activity = self._bob_clock()
        # The won stage's treasure glow (see draw_treasure_glow).
        self._treasure_glow = None
        self._treasure_glow_since = None
        self._confetti = None
        self._confetti_since = None
        # Effect images, made on first use.
        self._pillar_image = None
        self._dome_images = None
        self._soft_dome_image = None
        self._uncached_drawables = []
        self._mouse_position = None
        self._mouse_visible_until = None
        self._edge_shade_fields = {}
        self._edge_shade_images = {}
        self._font_line_height_cache = {}
        self._horizontal_scroll_px = 0
        self._floor_tiles = None
        self._floor_backdrops = {}
        self._player_light_image = None
        self._use_floor_backdrop = False
        self._floor_backdrop_pending = False
        self._edge_shade_pending = False
        self._sprite_images = {}
        # Cells that have drawn a character this frame, used for rank marks.
        self._sprite_cells = {}
        self._floor_cells = {}
        self._stage_assets_ready = False
        self._sprite_head_room = {}
        # Image data kept for followers' faded-outline copies, made on first use.
        self._sprite_data = {}
        self._strength_images = {}
        self._follower_images = {}
        # Outlined character letters by (char, dot size), made on first use.
        self._letter_images = {}
        self._letter_font = None
        self._theme_floor_tiles = {}
        self._wall_rect_colors = {}

    def __init__(self, scale=None, key_repeat_interval=None, samurai=False):
        self._member_variants = {char: random.choice(names) for char, names in MEMBER_SPRITES.items()}
        self._member_skins = {char: random.choice(MEMBER_SKINS) for char in MEMBER_SPRITES}
        self._last_stage_draw = None
        self._resize_redraw_pending = False
        self._render_framebuffer = None
        self._render_texture = None
        self._composite_batch = None
        self._composite_sprite = None
        self._render_target_size = None
        self._failed_render_target_size = None
        super().__init__(scale, key_repeat_interval, resizable=True)
        pyglet.font.add_file(str(Path(__file__).parent.parent / 'fonts' / LETTER_FONT_FILE))
        self.window.push_handlers(
            on_key_press=self._on_fullscreen_key_press,
            on_key_release=self._on_fullscreen_key_release,
        )
        self._text_batch = pyglet.graphics.Batch()
        self._hud_row_height = self._menu_cell_size_y
        self._set_scaled_dimensions()
        self.window.set_size(self.window_width, self.window_height)
        self._drawing_hud = False
        self.window.set_caption(self.window.caption.replace('Pyglet mix', 'Sprite mix'))
        self._update_minimum_window_size()
        self._samurai = samurai

    def prepare_stage_display(self, message=None):
        if self._stage_assets_ready:
            return
        if message:
            self._draw_centered_message(message)
        else:
            self._draw_rebuilding_message()
        self._load_stage_assets()
        self._stage_assets_ready = True

    def _load_stage_assets(self):
        directory = Path(__file__).parent.parent / 'assets' / 'characters'
        self._gray_images = {}
        for char, filename in SPRITE_FILES.items():
            if self._samurai and (
                char in ('@', 'player collapsed', 'player kneeling')
                or char.startswith(('player sword', 'player cursed sword', 'player blessed', '@ '))
            ):
                filename = 'samurai-' + filename
            path = directory / filename
            if not path.is_file():
                continue
            data = pyglet.image.load(str(path)).get_image_data()
            self._sprite_images[char] = mipmapped(data)
            self._sprite_data[char] = data
            rgba = data.get_data('RGBA', data.width * 4)
            # Fully transparent rows above the character (rows run bottom
            # to top), so things drawn over its head sit on the head itself.
            row_bytes = data.width * 4
            opaque_rows = [y for y in range(data.height)
                           if any(rgba[y * row_bytes + 3:(y + 1) * row_bytes:4])]
            self._sprite_head_room[char] = data.height - 1 - max(opaque_rows, default=0)
            gray_data = gray_image(data)
            self._gray_images[char] = mipmapped(gray_data)
            if len(char) == 1 and char != '@':
                self._strength_images[(char, False)] = mipmapped(strength_shaded_image(data))
                self._strength_images[(char, True)] = mipmapped(strength_shaded_image(gray_data))
        self._mark_images = {mark: mipmapped(pyglet.image.load(str(directory / filename)))
                             for mark, filename in MARK_FILES.items()
                             if (directory / filename).is_file()}
        self._disc_image = ground_disc_image()
        self._disc_halves = (ground_disc_image('lower-left'), ground_disc_image('upper-right'))
        self._disc_group = pyglet.graphics.Group(order=1)
        self._pillar_images = {side: pillar_image(side) for side in ('back', 'front')}
        self._respawn_column_images = {
            (side, gaps): respawn_column_image(side, gaps)
            for side in ('back', 'front') for gaps in (False, True)
        }
        assets = Path(__file__).parent.parent / 'assets'
        # Per theme: wall parts, floor images and their grayscale copies for
        # the map display. A theme whose images are missing uses the ruins'.
        self._theme_images = {}
        for theme, (floor_prefix, wall_prefix, *_) in TERRAIN_THEMES.items():
            walls = None
            if wall_prefix is not None:
                paths = [assets / 'walls' / (wall_prefix + part + '.png') for part in WALL_PARTS]
                if all(path.is_file() for path in paths):
                    walls = {part: mipmapped(brightened_image(
                                 pyglet.image.load(str(path)).get_image_data(),
                                 WALL_IMAGE_GAIN.get(theme, 1)))
                             for part, path in zip(WALL_PARTS, paths)}
            floor_paths = [assets / 'floor' / (floor_prefix + part + '.png')
                           for part in FLOOR_PARTS]
            floors = grays = None
            if all(path.is_file() for path in floor_paths):
                data = [pyglet.image.load(str(path)).get_image_data() for path in floor_paths]
                floors = [mipmapped(image) for image in data]
                grays = [mipmapped(gray_image(image)) for image in data]
            ruins = self._theme_images.get('ruins', (None, None, None))
            if wall_prefix is not None and walls is None:
                walls = ruins[0]
            self._theme_images[theme] = (walls, floors or ruins[1],
                                         grays if floors else ruins[2])
        self._set_terrain_theme('ruins')
        # Wall torches per side: the bracket and stick, tinted with the wall,
        # and their light (flame and glow), added untinted.
        self._wall_torch_images = {}
        for side in ('east', 'west'):
            paths = (assets / 'walls' / f'wall-torch-{side}.png',
                     assets / 'walls' / f'wall-torch-{side}-light.png')
            if all(path.is_file() for path in paths):
                self._wall_torch_images[side] = tuple(
                    mipmapped(pyglet.image.load(str(path))) for path in paths)
        cage_path = assets / 'walls' / 'cage-bars.png'
        self._cage_image = (mipmapped(pyglet.image.load(str(cage_path)))
                            if cage_path.is_file() else None)
        self._terrain_images = {char: mipmapped(pyglet.image.load(str(assets / filename)))
                                for char, filename in TERRAIN_FILES.items()
                                if (assets / filename).is_file()}
        bridgehead = 'bridgehead-honjin' if self._samurai else 'bridgehead'
        bridgehead_path = assets / 'bridgehead' / f'{bridgehead}.png'
        if bridgehead_path.is_file():
            (self._bridgehead_spans, self._bridgehead_under,
             self._bridgehead_height), halves = self._bridgehead_halves(bridgehead_path)
            self._bridgehead_images = halves(mipmapped(pyglet.image.load(str(bridgehead_path))))
            # The light its fire and crystal give, kept bright out of view.
            light_path = bridgehead_path.with_name(f'{bridgehead}-light.png')
            self._bridgehead_light_images = (
                halves(mipmapped(pyglet.image.load(str(light_path))))
                if light_path.is_file() else {})
        else:
            self._bridgehead_images = {}
            self._bridgehead_light_images = {}
        # Stage 9's ruins of the bridgehead, left where the Juggernaut broke it.
        ruins_path = bridgehead_path.with_name(f'{bridgehead}-ruins.png')
        self._bridgehead_ruins_images = {}
        if ruins_path.is_file():
            self._bridgehead_ruins_placement, halves = self._bridgehead_halves(ruins_path)
            self._bridgehead_ruins_images = halves(
                mipmapped(pyglet.image.load(str(ruins_path))))
        self._terrain_regions = {}
        core_dir = assets / 'dungeon-core'
        core_paths = {growth: core_dir / f'dungeon-core-{growth}.png'
                      for growth in d.DUNGEON_CORE_GROWTHS}
        self._dungeon_core_images = {}
        self._dungeon_core_light_images = {}
        self._dungeon_core_under = self._dungeon_core_overhang = 0.0
        self._dungeon_core_cells = 1.0
        if all(path.is_file() for path in core_paths.values()):
            placement = json.loads((core_dir / 'dungeon-core.json').read_text())
            self._dungeon_core_under = placement['under']
            self._dungeon_core_overhang = placement['overhang']
            self._dungeon_core_cells = placement['cells']
            self._dungeon_core_images = {growth: mipmapped(pyglet.image.load(str(path)))
                                         for growth, path in core_paths.items()}
            # The light its glow gives, kept bright out of view.
            light_paths = {growth: path.with_name(f'{path.stem}-light.png')
                           for growth, path in core_paths.items()}
            if all(path.is_file() for path in light_paths.values()):
                self._dungeon_core_light_images = {
                    growth: mipmapped(pyglet.image.load(str(path)))
                    for growth, path in light_paths.items()}
        self._dungeon_core_growth = 'small'
        juggernaut_dir = assets / 'juggernaut'
        juggernaut_paths = {facing: juggernaut_dir / f'juggernaut-{facing}.png'
                            for facing in JUGGERNAUT_FACINGS}
        (self._juggernaut_placement, self._juggernaut_images,
         self._juggernaut_light_images) = self._load_juggernaut_images(
            juggernaut_dir, 'juggernaut', mipmapped)
        (self._mini_juggernaut_placement, self._mini_juggernaut_images,
         self._mini_juggernaut_light_images) = self._load_juggernaut_images(
            juggernaut_dir, 'mini-juggernaut', mipmapped)
        lab_dir = assets / 'lab-device'
        lab_paths = {stage: lab_dir / f'lab-device-{stage}.png' for stage in LAB_DEVICE_STAGES}
        self._lab_device_images = {}
        if all(path.is_file() for path in lab_paths.values()):
            self._lab_device_placement = json.loads((lab_dir / 'lab-device.json').read_text())
            self._lab_device_images = {stage: mipmapped(pyglet.image.load(str(path)))
                                       for stage, path in lab_paths.items()}
        barricade_dir = assets / 'barricade'
        barricade_paths = {f'{orientation}-{variant}':
                           barricade_dir / f'barricade-{orientation}-{variant}.png'
                           for orientation in ('ew', 'ns') for variant in 'ab'}
        self._barricade_images = {}
        if all(path.is_file() for path in barricade_paths.values()):
            self._barricade_placement = json.loads(
                (barricade_dir / 'barricade.json').read_text())
            self._barricade_images = {look: mipmapped(pyglet.image.load(str(path)))
                                      for look, path in barricade_paths.items()}
        self._landing_image = (mipmapped(pyglet.image.load(str(assets / LANDING_FILE)))
                               if (assets / LANDING_FILE).is_file() else None)
        self._barrier_images = [barrier_image(variant) for variant in (0, 1)]
        self._reduced_barrier_images = [barrier_image(variant, BARRIER_REDUCED_SCALE)
                                        for variant in (0, 1)]
        self._smoke_images = [smoke_image(barrier) for barrier in self._barrier_images]
        self._floor_group = pyglet.graphics.Group(order=-1)
        self._floor_backdrop_group = pyglet.graphics.Group(order=-2)
        # Between the floor and the ground discs.
        self._edge_shade_group = pyglet.graphics.Group(order=0)
        self._edge_shade_image = None
        self._edge_shade_bounds = None
        # Rows are painted north to south: a row's walls, then its characters,
        # so walls overlap characters to their north but not to their south.
        self._row_groups = {}
        self._overlay_group = pyglet.graphics.Group(order=10000)
        # Above every field row, below the HUD panels.
        self._path_group = pyglet.graphics.Group(order=8999)
        self._lp_gauge_group = pyglet.graphics.Group(order=9000)
        self._ration_dot_group = pyglet.graphics.Group(order=9001)
        self._text_panel_group = pyglet.graphics.Group(order=9999)
        # Character letters, at native resolution over the field's characters
        # (below hovered ones and the HUD), and over the strength column.
        self._field_letter_group = pyglet.graphics.Group(order=9400)
        self._strength_letter_group = pyglet.graphics.Group(order=10002)
        self._text_overlay_group = pyglet.graphics.Group(order=10001)
        self._sidebar_bg_group = pyglet.graphics.Group(order=9998)
        self._sidebar_group = pyglet.graphics.Group(order=9999)
        for theme in TERRAIN_THEMES:
            self._set_terrain_theme(theme)
            self._create_floor_tiles()
            self._theme_floor_tiles[theme] = (self._floor_tiles, self._floor_cell_tiles)
        self._set_terrain_theme('ruins')
        self._use_floor_backdrop = True

    def _row_group(self, y, layer):
        order = _HOVER_LAYER_ORDER.get(layer)
        if order is None:
            order = (10 + len(self.ROW_LAYERS) * (y + self._origin_rows)
                     + _ROW_LAYER_INDEX[layer])
        group = self._row_groups.get(order)
        if group is None:
            group = self._row_groups[order] = pyglet.graphics.Group(order=order)
        return group

    def draw_stage(self, *, decor=None, **kwargs):
        self._resize_redraw_pending = False
        self.prepare_stage_display(kwargs.get('message'))
        player = kwargs.get('player')
        final_loss = (kwargs.get('extra_keys', False)
                      and player is not None and not player.stage_won)
        # On the final screen the player kneels when the Stage 6 core ran
        # wild at the time limit, and when Stage 7's search was called off:
        # its only loss that leaves LP, back at the bridgehead.
        self._player_kneeling = final_loss and (
            (kwargs.get('stage_num') == 6
             and (kwargs.get('turn') or 0) >= d.STAGE6_TURN_LIMIT
             and not player.dungeon_core_destroyed)
            or (kwargs.get('stage_num') == 7 and player.lp > 0)
        )
        self._update_strength_column_width()
        self.field_pixel_width = self.window_width
        field = kwargs.get('field')
        if field:
            self._set_edge_shade_field(field)
        self._last_stage_draw = (decor, kwargs.copy())
        turn = kwargs.get('turn')
        self._player_walk_pose = (
            None if not turn or turn == self._standing_turn
            else 'walk-right' if turn % 2 else 'walk-left'
        )
        if turn == 0:
            self._standing_turn = None
            # A stage starts with the player facing the camera.
            self._player_facing = 'down'
        # Stage 7's and 9's stairs in the edge rows two floors share are
        # drawn straight.
        self._seam_stairs = kwargs.get('stage_num') in d.SEAM_STAGES
        self._wounded_knights = kwargs.get('stage_num') == 9
        self._party_knights = (ui_display.stage9_knights(player)
                               if kwargs.get('stage_num') == 9 and player is not None else 0)
        # Knights join beside the player: shown on its floor, not while
        # another floor is viewed.
        self._knight_join_draws = tuple(
            pos for floor, pos in self._knight_joins
            if self._wounded_knights and not kwargs.get('floor_view')
            and player is not None and floor == player.current_floor)
        self._floor_depth_shade = floor_depth_shade(kwargs.get('stage_num'), kwargs.get('view_floor'))
        theme = STAGE_TERRAIN_THEMES.get(kwargs.get('stage_num'), 'ruins')
        if theme != self._terrain_theme and theme in self._theme_images:
            self._set_terrain_theme(theme)
        self._decor = decor
        self._respawn_glows = kwargs.get('respawn_glows') or set()
        self._known_types = kwargs.get('known_types') or set()
        self._cur_torched = kwargs.get('cur_torched')
        self._dungeon_core_growth = d.dungeon_core_growth(kwargs.get('turn') or 0)
        player = kwargs.get('player')
        self._show_pit_up_marker = (
            player is not None and d.has_member(player, d.MEMBER_DUNGEON_EXPLORER)
        )
        if player is not None and not kwargs.get('floor_view'):
            player_pos = (player.x, player.y, player.current_floor)
            if (
                self._last_camera_player_pos is not None
                and player_pos != self._last_camera_player_pos
            ):
                self._camera_follow_player = True
            self._last_camera_player_pos = player_pos
            if self._camera_follow_player:
                self._center_camera_on_player(player.x)
        self._cooling_center = (
            (player.x, player.y)
            if player is not None and not kwargs.get('floor_view') and barrier_lp_damage(player) < d.BARRIER_LP_DAMAGE
            else None
        )
        self._cooling_damage = barrier_lp_damage(player) if self._cooling_center else None
        won = (player is not None and player.treasure_collected and player.stage_won
               and not kwargs.get('floor_view') and not self.map_mode)
        # The game ends on the chest's cell: the taken chest stays in sight
        # there, behind the player, inside its glow (see _draw_player).
        self._won_chest_cell = (player.x, player.y) if won else None
        if not won:
            self._treasure_glow_since = None
        # Stage 7 won: the player turns to face the camera, and confetti
        # falls if Iris.v2 is beside it.
        shards_won = (kwargs.get('extra_keys', False) and kwargs.get('stage_num') == 7
                      and player is not None and player.stage_won
                      and not kwargs.get('floor_view') and not self.map_mode)
        if shards_won:
            self._player_facing = 'down'
            self._player_walk_pose = None
        if shards_won and iris_v2_beside(player, kwargs.get('entities') or ()):
            self._confetti_cell = (player.x, player.y)
        else:
            self._confetti_cell = None
            self._confetti_since = None
        return super().draw_stage(decor=decor, **kwargs)

    def _draw_text(
        self,
        pos,
        text,
        color,
        bold=False,
        x_offset=0,
        size_scale=1.0,
        group=None,
        y_offset=0,
        opacity=255,
        font_override=None,
    ):
        if self._menu_active:
            return super()._draw_text(
                pos, text, color, bold, x_offset, size_scale, group, y_offset, opacity,
                font_override=font_override,
            )
        x = pos[0] * self.cell_size_x + x_offset
        y = self._draw_top - pos[1] * self.cell_size_y + y_offset
        hud_bottom = 2 * self._hud_row_height
        if (
            not self._drawing_hud
            and x < self.field_pixel_width
            and y > hud_bottom
            and group is not self._text_overlay_group
        ):
            return super()._draw_text(
                pos, text, color, bold, x_offset, size_scale, group, y_offset, opacity,
                font_override=font_override,
            )

        scene_batch = self.batch
        self.batch = self._text_batch
        try:
            return super()._draw_text(
                pos, text, color, bold, x_offset, size_scale, group, y_offset, opacity,
                font_override=font_override,
            )
        finally:
            self.batch = scene_batch

    def _flip(self):
        self._draw_and_flip()

    def _bob_offset(self):
        return IDLE_BOB_TEXELS * self.scale / LOW_RESOLUTION_DETAIL_SCALE

    def _idle_bob_active(self):
        return (self.idle_bob_enabled and self._stage_input_active and not self.map_mode
                and self._bob_clock() - self._last_bob_activity >= IDLE_BOB_DELAY)

    def _idle_bob_raised(self):
        hop_seconds = self._bob_clock() - self._last_bob_activity - IDLE_BOB_DELAY
        return self._idle_bob_active() and int(hop_seconds / IDLE_BOB_INTERVAL) % 2 == 0

    def _update_idle_bob(self):
        """Move the hopping sprites when the hop height changes; nothing is
        drawn in between, so waiting stays cheap."""
        if (
            self._menu_active
            or not self._stage_input_active
            or self.map_mode
            or self._key_queue
            or self._held_direction_keys
            or self._gamepad_held_buttons
            or (self.controller and self._controller_direction(self.controller) != (0, 0))
        ):
            self._last_bob_activity = self._bob_clock()
        if self._menu_active:
            return
        active = self._idle_bob_active()
        pose_changed = active != self._idle_bobbing
        self._idle_bobbing = active
        raised = self._idle_bob_raised()
        if pose_changed and self._player_walk_pose and self._last_stage_draw is not None:
            decor, view = self._last_stage_draw
            if view.get('player') is not None and not view.get('floor_view'):
                self._bob_raised = raised
                self.draw_stage(decor=decor, **view)
                return
        if raised == self._bob_raised:
            return
        self._bob_raised = raised
        if not self._bobbing:
            return
        offset = self._bob_offset() if raised else 0
        for sprite, base_y in self._bobbing:
            sprite.y = base_y + offset
        self._flip()

    def _follower_image(self, text):
        """The faded-outline copy of a sprite (gray on the map), made once."""
        key = (text, self.map_mode)
        image = self._follower_images.get(key)
        if image is None:
            data = self._sprite_data.get(text)
            if data is None:
                return (self._gray_images if self.map_mode else self._sprite_images)[text]
            soft = soft_outline_image(data)
            image = mipmapped(gray_image(soft) if self.map_mode else soft)
            self._follower_images[key] = image
        return image

    def _in_view(self, pos):
        grid = self._cur_torched
        x, y = pos
        return (
            grid is not None
            and 0 <= y < len(grid)
            and 0 <= x < len(grid[y])
            and bool(grid[y][x])
        )

    def _framebuffer_size(self):
        get_size = getattr(self.window, 'get_framebuffer_size', None)
        if get_size is not None:
            return get_size()
        return self.window.width, self.window.height

    def _render_target_dimensions(self):
        density = 1 / self._render_target_unit()
        return (
            max(1, math.ceil(self.window.width * density)),
            max(1, math.ceil(self.window.height * density)),
        )

    def _render_target_unit(self):
        unit = self.scale / LOW_RESOLUTION_DETAIL_SCALE
        pixel_ratio = self._framebuffer_size()[1] / max(1, self.window.height)
        return unit / 2 if unit * pixel_ratio >= 1.6 else unit

    def _ensure_render_target(self):
        target_size = self._render_target_dimensions()
        if (target_size == self._render_target_size
                or target_size == self._failed_render_target_size):
            return

        if self._composite_sprite is not None:
            self._composite_sprite.delete()
            self._composite_sprite = None
        self._composite_batch = None
        if self._render_framebuffer is not None:
            self._render_framebuffer.delete()
        if self._render_texture is not None:
            self._render_texture.delete()

        texture = pyglet.image.Texture.create(
            *target_size,
            min_filter=pyglet.gl.GL_LINEAR,
            mag_filter=pyglet.gl.GL_LINEAR,
        )
        framebuffer = pyglet.image.Framebuffer()
        framebuffer.attach_texture(texture, attachment=pyglet.gl.GL_COLOR_ATTACHMENT0)
        framebuffer.bind()
        framebuffer_complete = framebuffer.is_complete
        framebuffer.unbind()
        if not framebuffer_complete:
            framebuffer.delete()
            texture.delete()
            self._render_framebuffer = None
            self._render_texture = None
            self._render_target_size = None
            self._failed_render_target_size = target_size
            return

        self._render_texture = texture
        self._render_framebuffer = framebuffer
        self._render_target_size = target_size
        self._failed_render_target_size = None
        self._composite_batch = pyglet.graphics.Batch()
        # Copy the target as is: its alpha was already blended into the colors,
        # and blending it again would darken translucent parts.
        self._composite_sprite = pyglet.sprite.Sprite(
            texture, x=0, y=0, batch=self._composite_batch,
            blend_src=pyglet.gl.GL_ONE, blend_dest=pyglet.gl.GL_ZERO,
        )
        self._update_composite_scale()

    def _update_composite_scale(self):
        if self._composite_sprite is None:
            return
        unit = self._render_target_unit()
        target_y = self.window.height - self._render_texture.height * unit
        if self._composite_sprite.scale != unit:
            self._composite_sprite.scale = unit
        if self._composite_sprite.y != target_y:
            self._composite_sprite.y = target_y

    def _draw_and_flip(self):
        self.window.switch_to()
        if not self._menu_active:
            self._ensure_render_target()
        self._update_composite_scale()
        use_render_target = self._render_framebuffer is not None and not self._menu_active
        projection = self.window.projection
        if use_render_target:
            self._render_framebuffer.bind()
            pyglet.gl.glViewport(0, 0, *self._render_target_size)
            unit = self._render_target_unit()
            width, height = self._render_target_size
            self.window.projection = pyglet.math.Mat4.orthogonal_projection(
                0, width * unit, self.window_height - height * unit,
                self.window_height, -255, 255,
            )
        try:
            self.window.clear()
            self._finish_drawables()
            self.batch.draw()
        finally:
            if use_render_target:
                self._render_framebuffer.unbind()
                self.window.projection = projection
                pyglet.gl.glViewport(0, 0, *self._framebuffer_size())
        if use_render_target:
            self.window.clear()
            self._composite_batch.draw()
        self._text_batch.draw()
        self.window.flip()

    def input_direction(self):
        move = super().input_direction()
        # The next turn draws the new pose, so end idle hopping without a flip.
        self._last_bob_activity = self._bob_clock()
        self._idle_bobbing = False
        self._bob_raised = False
        return move

    def _refresh_display(self):
        super()._refresh_display()
        self._update_idle_bob()
        self._update_treasure_glow()
        self._update_confetti()
        deadline = self._mouse_visible_until
        if deadline is not None and time.monotonic() >= deadline:
            self.window.set_mouse_visible(False)
            self._mouse_visible_until = None
            self._mouse_position = None
            self._resize_redraw_pending = True
        if not self._resize_redraw_pending or not self._stage_input_active:
            return
        self._resize_redraw_pending = False
        if self._last_stage_draw is not None:
            decor, kwargs = self._last_stage_draw
            self.draw_stage(decor=decor, **kwargs)

    def begin_replay(self):
        super().begin_replay()
        self._mouse_position = None
        self._mouse_visible_until = None

    def _path_mouse_motion(self, x, y, dx, dy):
        if getattr(self, "_replaying", False):
            return
        old_cell = self._hovered_cell()
        self._mouse_position = (x, y)
        self._mouse_visible_until = time.monotonic() + MOUSE_CURSOR_SECONDS
        self.window.set_mouse_visible(True)
        if self._hovered_cell() != old_cell:
            self._resize_redraw_pending = True

    def _path_mouse_leave(self, x, y):
        old_cell = self._hovered_cell()
        self._mouse_position = None
        self._mouse_visible_until = None
        self.window.set_mouse_visible(False)
        if old_cell is not None:
            self._resize_redraw_pending = True

    def _hovered_cell(self):
        mouse = self._mouse_position
        if getattr(self, "_replaying", False) or mouse is None or self._menu_active:
            return None
        return self._path_cell_at(*mouse)

    def _path_hover_target(self):
        return self._hovered_cell()

    def _path_cell_at(self, x, y):
        field_pixel_width = getattr(self, 'field_pixel_width', None)
        if field_pixel_width is None:
            return None
        field_y = self._draw_top - y
        if not (0 <= x < field_pixel_width
                and 0 <= field_y < self.field_height * self.cell_size_y):
            return None
        col = math.floor((x + self._horizontal_scroll_px) / self.cell_size_x)
        row = math.floor(field_y / self.cell_size_y)
        if 0 <= col < self.field_width:
            return col, row
        return None

    def update_turn_state(self, result, view):
        self._update_player_facing(result)
        self._knight_joins = tuple(
            (event.floor, event.at) for event in result.events
            if KNIGHT_JOIN_COLUMN
            and isinstance(event, MemberJoined) and event.role == d.MEMBER_KNIGHT)
        if any(isinstance(event, (FloorChanged, Rewound)) for event in result.events):
            self._standing_turn = view.get('turn')

    def present_turn(self, result, view):
        self.update_turn_state(result, view)
        # A floor transition draws the next view under its fade-in.
        self._next_view = view
        self._presenting_turn = True
        try:
            if not self._presenter.play(self, result, view):
                return False
            # Defeat effects use the destination frame after the immediate step.
            defeats = [event for event in result.events
                       if isinstance(event, Combat) and event.floor == result.floor_after
                       and (event.boss_at is not None or event.core_at is not None)]
            if defeats and not self._closed:
                self.draw_stage(**view)
            for event in defeats:
                if self._closed:
                    break
                if event.boss_at is not None:
                    self.draw_boss_afterglow(event.boss_at)
                if event.core_at is not None:
                    self.draw_core_burst(event.core_at)
            player = view.get('player')
            if player is not None and player.lp <= 0 and not self._closed:
                self._show_collapse(view)
            # Iris hands over her ration over the collapsed player.
            for event in iris_ration_events(result):
                if self._closed:
                    break
                self.draw_stage(**view)
                self.draw_iris_ration(event.at)
            return not self._closed
        finally:
            self._next_view = None
            self._presenting_turn = False

    def _show_collapse(self, view):
        """The player has no LP left: let it sink for a moment before the
        final screen shows it collapsed."""
        if (self.combat_effect_seconds == 0 or self.map_mode or view.get('floor_view')
                or 'player collapsed' not in self._sprite_images):
            return
        self._player_sinking = True
        try:
            self.draw_stage(**view)
            self._presenter.hold(self, COLLAPSE_SINK_SECONDS, lambda: [])
        finally:
            self._player_sinking = False

    def _update_player_facing(self, result):
        """Face the last move, even one that left the player in place; face
        the camera again after stairs, a fall or a Loop rewind."""
        if result.move is not None:
            self._player_facing = PLAYER_FACING_BY_MOVE.get(result.move, self._player_facing)
        if any(isinstance(event, (FloorChanged, Rewound)) for event in result.events):
            self._player_facing = 'down'

    def _draw_player(self, pos, player):
        if self._player_hidden:
            return
        if pos == self._won_chest_cell:
            # Made here, before draw_stage shows the frame, so a redraw never
            # shows the final screen without its glow.
            self.draw_treasure_glow(pos)
        if pos == self._confetti_cell:
            self.draw_win_confetti(pos)
        if '@' not in self._sprite_images:
            return super()._draw_player(pos, player)
        if pos == self._won_chest_cell:
            self._draw_sprite(pos, d.CHAR_TREASURE, COLOR_MAP[CI_YELLOW], disc_scale=0.0,
                              layer='chest-back')
        # Low/warning LP colors the ground disc instead of filling the cell;
        # poison turns the disc's upper-right half purple.
        self._player_cell = pos
        _, background = ui_display.player_appearance(player)
        poison = self._tone_color('magenta') if player.item == d.ITEM_POISONED else None
        sprite = self._player_sprite(player)
        # Sinking or collapsed, the player does not hop.
        top = self._draw_sprite(pos, sprite,
                                self._tone_color(background or 'default'), poison,
                                bob=not self._player_sinking and sprite not in (
                                    'player collapsed', 'player kneeling'),
                                sink=self._bob_offset() if self._player_sinking else 0)
        self._draw_lp_gauge(pos, player, top)

    @staticmethod
    def _ration_dots_width(player, height, frame):
        rations = ui_display.iris_rations_left(player)
        return rations * (height + 3 * frame) if rations else 0

    def _draw_ration_dots(self, player, left, top, height, frame):
        """Iris.v2's rations left, as dots in a row left of the LP gauge.
        A dark rim (drawn in its own lower group) keeps them visible on
        any floor."""
        rations = ui_display.iris_rations_left(player)
        if not rations:
            return
        radius = height / 2 + frame
        pitch = 2 * radius + frame
        cy = self._draw_top - top - height / 2
        rim = self._display_color(LP_GAUGE_BACKING)
        fill = self._display_color(LP_GAUGE_RATION)
        for index in range(rations):
            cx = left + radius + pitch * index
            for r, color, group in ((radius, rim, self._lp_gauge_group),
                                    (radius - frame, fill, self._ration_dot_group)):
                self._draw_bounded_object(
                    round(cx - r), round(2 * r),
                    ('ration_dot', cx, cy, r, color, id(group)),
                    partial(pyglet.shapes.Circle, cx, cy, r, color=color,
                            batch=self.batch, group=group),
                )

    def _draw_player_wall_break_glyph(self, player):
        return

    def _status_shows_lp_gauge(self):
        # The gauge is drawn over the player instead (see _draw_lp_gauge).
        return '@' not in self._sprite_images

    def _draw_lp_gauge(self, pos, player, head_top):
        """The LP gauge centred just above the player's head (field pixel
        `head_top`), a little narrower than the player's ground disc."""
        unit = self._sprite_unit()
        height = max(2, round(LP_GAUGE_HEIGHT * unit))
        frame = max(1, round(self.scale))
        # Iris.v2's rations sit left of the gauge; centre the pair together.
        dots_width = self._ration_dots_width(player, height, frame)
        width_scale = LP_GAUGE_WIDTH * (LP_GAUGE_WIDTH_WITH_RATIONS if dots_width else 1)
        width = round(width_scale * 2 * GROUND_DISC_RADIUS * unit)
        cx = self._field_col_x(pos[0]) + self.cell_size_x / 2
        left = round(cx - width / 2)
        top = max(frame, round(head_top - LP_GAUGE_GAP * unit) - height)
        left += round(dots_width / 2)
        self._draw_ration_dots(player, left - frame - dots_width, top, height, frame)
        # The frame is four strips, and the fill and empty backing sit side
        # by side so the opaque gauge does not cover any part of itself.
        outer_w = width + 2 * frame
        rects = [
            (left - frame, top - frame, outer_w, frame, LP_GAUGE_FRAME),
            (left - frame, top + height, outer_w, frame, LP_GAUGE_FRAME),
            (left - frame, top, frame, height, LP_GAUGE_FRAME),
            (left + width, top, frame, height, LP_GAUGE_FRAME),
        ]
        fill = round(width * self._lp_gauge_ratio(player))
        rects += [(left, top, fill, height, self._lp_gauge_color(player)),
                  (left + fill, top, width - fill, height, LP_GAUGE_BACKING)]
        for x, y, w, h, color in rects:
            if w <= 0:
                continue
            bottom = self._draw_top - y - h
            alpha = color[3] if len(color) == 4 else 255
            draw_color = self._display_color((*color[:3], round(alpha * LP_GAUGE_OPACITY)))
            signature = ('lp-gauge', x, bottom, w, h, draw_color, id(self._lp_gauge_group))
            self._draw_bounded_object(
                x, w, signature,
                partial(pyglet.shapes.Rectangle, x, bottom, w, h, color=draw_color,
                        batch=self.batch, group=self._lp_gauge_group),
            )

    def _player_sprite(self, player):
        pose = None if self._idle_bobbing else self._player_walk_pose
        return self._player_pose_sprite(player, self._player_facing, pose)

    def _player_pose_sprite(self, player, facing, pose):
        """The player's image for its sword: a chimera's sword it holds, else
        its own sword, glowing after the Collector Elf's blessing. With no LP
        left, once its last turn has been shown, it lies collapsed."""
        if (self._player_kneeling and not self._presenting_turn
                and 'player kneeling' in self._sprite_images):
            return 'player kneeling'
        if (player.lp <= 0 and not self._presenting_turn
                and 'player collapsed' in self._sprite_images):
            return 'player collapsed'
        if player.item == d.ITEM_SWORD_X1_5:
            sprite = 'player sword'
        elif player.item == d.ITEM_SWORD_CURSED:
            sprite = 'player cursed sword'
        elif player.elf_stage_flags & d.ELF_STAGE_K_FLAG:
            sprite = 'player blessed'
        else:
            sprite = '@'
        if sprite not in self._sprite_images:
            sprite = '@'
        turned = f'{sprite} {facing}'
        if pose:
            walking = f'{turned} {pose}'
            if walking in self._sprite_images:
                return walking
        return turned if turned in self._sprite_images else sprite

    def _set_scaled_dimensions(self):
        super()._set_scaled_dimensions()
        self.cell_size_x = max(1, round(SPRITE_CELL_SIZE_X * self.scale))
        self.field_pixel_width = self.field_width * self.cell_size_x
        self._select_font_size()
        self._update_strength_column_width()
        self._map_pixel_width = self.field_pixel_width
        if hasattr(self, '_hud_row_height'):
            self._hud_row_height = self._row_height_for_width(self.window_width)
            self.window_height = round(
                self.field_height * self.cell_size_y + 2 * self._hud_row_height
            )
        self.window_width = self._map_pixel_width
        self.field_pixel_width = self.window_width
        self._horizontal_scroll_px = 0
        self._camera_follow_player = True
        self._last_camera_player_pos = None

    def _sprite_unit(self):
        """Width that sizes characters, discs and the sidebar (not field cells)."""
        return CELL_SIZE_X * self.scale

    def _select_font_size(self):
        self.font_size = self._font_size_for_cells(self._sprite_unit(), self.cell_size_y)
        self._map_font = self._courier_font_name, self._font_size_for_cells(
            self._sprite_unit(), self.cell_size_y, font_name=self._courier_font_name
        )

    def _update_menu_metrics(self):
        super()._update_menu_metrics()
        self._courier_hud_size = self._font_size_for_cells(
            None, self._menu_cell_size_y, font_name=self._courier_font_name
        )

    @property
    def _hud_font(self):
        if self._courier_hud_size is None:
            return self._courier_font_name, self.font_size
        # HUD rows keep the menu scale while the map follows the window height.
        return self._courier_font_name, self._courier_hud_size / self._status_font_scale()

    def _row_height_for_width(self, width):
        return self._menu_cell_size_y

    def _status_font_scale(self):
        return self._menu_font_size / self.font_size

    def _update_strength_column_width(self):
        # The letters are drawn over the sprite area (see
        # _draw_strength_entry_content).
        self.strength_column_width = math.ceil(
            STRENGTH_SPRITE_CELLS * self._sprite_unit() + 2 * self.strength_column_padding
        )

    def _status_uses_window_width(self):
        return True

    def _status_row_height(self):
        return self._hud_row_height

    def _status_row_y_offset(self, row):
        return -row * self._hud_row_height

    def _update_minimum_window_size(self):
        max_cell_width = CELL_SIZE_X * MAX_UI_SCALE
        max_padding = max(1, round(STRENGTH_COLUMN_PADDING * MAX_UI_SCALE))
        max_strength_width = (
            STRENGTH_SPRITE_CELLS * max_cell_width
            + 2 * max_padding
        )
        minimum_width = math.ceil(max_strength_width + SPRITE_CELL_SIZE_X * MAX_UI_SCALE)
        self.window.set_minimum_size(
            minimum_width,
            self._minimum_window_height(),
        )

    def _minimum_window_height(self):
        return math.ceil(
            self.field_height * CELL_SIZE_Y * MIN_UI_SCALE
            + 2 * self._menu_cell_size_y
        )

    def _draw_rect(self, x, y, width, height, color, group=None):
        if not self._drawing_hud:
            if (
                x == self.field_pixel_width
                and y == 0
                and width == self.strength_column_width
                and height == self.field_height * self.cell_size_y
            ):
                x = self.window_width - width
                y_bottom = self.window_height - y - height
                panel_color = self._display_color((0, 0, 0, TEXT_PANEL_ALPHA))
                signature = ('sidebar-bg', x, y_bottom, width, height,
                             panel_color, id(self._sidebar_group))
                self._draw_object(
                    signature,
                    lambda: pyglet.shapes.Rectangle(
                        x, y_bottom, width, height, color=panel_color,
                        batch=self._text_batch, group=self._sidebar_group,
                    ),
                )
                return
            if not self._menu_active and not self._intersects_window(x, width):
                return
            return super()._draw_rect(x, y, width, height, color, group=group)
        scene_batch = self.batch
        self.batch = self._text_batch
        try:
            return super()._draw_rect(x, y, width, height, color, group=group)
        finally:
            self.batch = scene_batch

    def _draw_line(self, x1, y1, x2, y2, color, thickness=1):
        if self._drawing_hud:
            scene_batch = self.batch
            self.batch = self._text_batch
            try:
                return super()._draw_line(x1, y1, x2, y2, color, thickness)
            finally:
                self.batch = scene_batch

        if not self._intersects_window(min(x1, x2) - thickness,
                                       abs(x2 - x1) + 2 * thickness):
            return

        # Visibility boundaries and other field lines stay above sprites.
        y1, y2 = self._draw_top - y1, self._draw_top - y2
        draw_color = self._display_color(color)
        signature = ('line', x1, y1, x2, y2, thickness, draw_color,
                     id(self._overlay_group))
        return self._draw_object(
            signature,
            lambda: pyglet.shapes.Line(
                x1, y1, x2, y2, thickness=thickness, color=draw_color,
                batch=self.batch, group=self._overlay_group,
            ),
        )

    def draw_status_bar(self, turn, player, stage_num, message, extra_keys, game_start_turn=None):
        self._drawing_hud = True
        try:
            result = super().draw_status_bar(
                turn, player, stage_num, message, extra_keys, game_start_turn,
            )
            return result
        finally:
            self._drawing_hud = False

    def _on_fullscreen_key_press(self, symbol, modifiers):
        if symbol == pgkey.F11:
            return pyglet.event.EVENT_HANDLED

    def _on_fullscreen_key_release(self, symbol, modifiers):
        if symbol == pgkey.F11:
            self._draw_rebuilding_message()
            self._switching_fullscreen = True
            try:
                if self.window.fullscreen:
                    self.window.set_fullscreen(False)
                else:
                    self.window.set_fullscreen(True, screen=self._windowed_screen())
            finally:
                self._switching_fullscreen = False
            self._draw_rebuilding_message()
            self._on_window_resize(*self.window.get_size())
            if not self._menu_active and not self._stage_input_active:
                self._flip()
            return pyglet.event.EVENT_HANDLED

    def _draw_rebuilding_message(self):
        self._draw_centered_message(tr("[Preparing display...]"))

    def _draw_centered_message(self, message):
        self.window.switch_to()
        width, height = self.window.get_size()
        label = pyglet.text.Label(
            message, font_name=self.font_name, font_size=self._menu_font_size,
            x=width / 2, y=height / 2, anchor_x="center", anchor_y="center",
            width=max(1, width - 2 * self._menu_cell_size_x), multiline=True, align="center",
        )
        try:
            self.window.clear()
            label.draw()
            self.window.flip()
        finally:
            label.delete()

    def _windowed_screen(self):
        window = self.window
        screens = window.display.get_screens()
        if pyglet.compat_platform == "darwin" and not pyglet.options.headless:
            # Cocoa's window location uses the current screen's height.
            native_screen = window._nswindow.screen()
            return next(
                (screen for screen in screens if native_screen
                 and native_screen.isEqual_(screen.get_nsscreen())),
                window.screen,
            )

        location = window.get_location()
        if location is None:
            return window.screen
        x, y = location
        width, height = window.get_framebuffer_size()

        def overlap(screen):
            overlap_width = min(x + width, screen.x + screen.width) - max(x, screen.x)
            overlap_height = min(y + height, screen.y + screen.height) - max(y, screen.y)
            return max(0, overlap_width) * max(0, overlap_height)

        screen = max(screens, key=overlap, default=window.screen)
        return screen if overlap(screen) > 0 else window.screen

    def _on_window_resize(self, width, height, relayout=False):
        if self._switching_fullscreen:
            return
        if (width, height) != (self.window_width, self.window_height):
            # Rebuilding the field for a new size takes a moment.
            self._draw_rebuilding_message()
        old_cell_width = self.cell_size_x
        old_scroll_cells = self._horizontal_scroll_px / old_cell_width
        follow_player = self._camera_follow_player
        last_player_pos = self._last_camera_player_pos
        height_changed = relayout or height != self.window_height
        hud_row_height = self._row_height_for_width(width)
        if height_changed:
            self._set_resized_dimensions(width, height, hud_row_height)
            if self._menu_active:
                self._menu_font_resize_pending = True
            else:
                self._select_font_size()
            self._camera_follow_player = follow_player
            self._last_camera_player_pos = last_player_pos
            self._horizontal_scroll_px = old_scroll_cells * self.cell_size_x
        else:
            self.window_width = width
            self.window_height = height
        self._update_strength_column_width()
        self.field_pixel_width = width
        if self.field_pixel_width >= self._map_pixel_width:
            self._horizontal_scroll_px = 0
            self._camera_follow_player = True
        else:
            min_scroll, max_scroll = self._horizontal_scroll_bounds()
            self._horizontal_scroll_px = min(
                max_scroll,
                max(min_scroll, self._horizontal_scroll_px),
            )
        if self._camera_follow_player and self._last_camera_player_pos is not None:
            self._center_camera_on_player(self._last_camera_player_pos[0])
        self._resize_redraw_pending = True
        if self._menu_active:
            self._redraw_menu_text()

    def _set_resized_dimensions(self, width, height, hud_row_height):
        field_pixel_height = height - 2 * hud_row_height
        self.scale = max(
            MIN_UI_SCALE, field_pixel_height / (self._shown_field_rows() * CELL_SIZE_Y)
        )
        self.cell_size_x = SPRITE_CELL_SIZE_X * self.scale
        self.cell_size_y = self.scale * CELL_SIZE_Y
        self.font_size = max(1, round(self.cell_size_y * FONT_HEIGHT_RATIO))
        self.strength_column_padding = max(
            1, round(STRENGTH_COLUMN_PADDING * self.scale)
        )
        self._map_pixel_width = self.field_width * self.cell_size_x
        self.window_width = width
        self._hud_row_height = hud_row_height
        # Keep the WM's actual size even below the minimum drawing scale.
        # Requesting another size here can overwrite its restore geometry.
        self.window_height = height

    @property
    def supports_floor_pair_view(self):
        # Whether both floors fit depends on the window, which can be resized
        # during play: each frame decides (see _floor_pair_fits).
        return self.two_floor_view_enabled

    def _floor_pair_fits(self):
        # The scale follows the window's height: from twice the smallest
        # window up, two floors are still drawn at least at the smallest scale.
        height = max(self.window_height, self._floor_pair_grown_height() or 0)
        return height >= 2 * self._minimum_window_height()

    def _floor_pair_grown_height(self):
        """The height the window grows to for two floors at the current
        scale, as the text GUI's window does, within the screen; None when
        it does not grow (full screen, or grown already this stage)."""
        if self.window.fullscreen or self._floor_pair_restore_height is not None:
            return None
        height = round(FLOOR_PAIR_FIELD_ROWS * self.cell_size_y + 2 * self._hud_row_height)
        screen = getattr(self.window, 'screen', None)
        if screen is not None:
            height = min(height, int(screen.height * FLOOR_PAIR_SCREEN_SHARE))
        return height if height > self.window_height else None

    def _set_floor_pair_window(self, enabled):
        """Two floors (or one) in the window. The first two-floor frame
        grows the window to two floors' height; two floors then fit into it
        by scale, also after the player resizes it."""
        if enabled == self._floor_pair_window:
            return
        height = self._floor_pair_grown_height() if enabled else None
        # Set first: the resize below lays the field out for these rows.
        self._floor_pair_window = enabled
        self._origin_rows = 0
        if height is not None:
            self._floor_pair_restore_height = self.window_height
            self.window.set_size(self.window_width, height)
            self.window.dispatch_events()
        self._on_window_resize(*self.window.get_size(), relayout=True)

    def _leave_floor_pair_view(self):
        restore = self._floor_pair_restore_height
        self._floor_pair_restore_height = None
        self._set_floor_pair_window(False)
        if restore is not None and not self.window.fullscreen:
            self.window.set_size(self.window_width, restore)
            self.window.dispatch_events()
            self._on_window_resize(*self.window.get_size())

    def _draw_floor_overlays(self, kwargs):
        self._draw_juggernaut_route(kwargs.get('field'), kwargs.get('skip_row'))
        self._draw_barricade_sites(kwargs.get('torched'), kwargs.get('show_entities'),
                                   kwargs.get('skip_row'))
        if self._juggernaut_body is not None and self._juggernaut_images:
            # The shared row also belongs to the main floor. Draw the body once.
            if not any(pos[1] == kwargs.get('skip_row') for pos, _ in self._juggernaut_glyphs):
                self._draw_juggernaut(*self._juggernaut_body)
        elif self._mini_juggernauts and self._mini_juggernaut_images:
            for pos, facing in self._mini_juggernauts:
                if pos[1] != kwargs.get('skip_row'):
                    self._draw_mini_juggernaut(pos, facing)
        elif self._juggernaut_glyphs:
            self._draw_juggernaut_glyphs(kwargs.get('skip_row'))

    def _draw_floor_view(self, **kwargs):
        # Stage 9's Juggernaut and its route are drawn here, after the floor.
        stage9_draw = {key: kwargs.pop(key) for key in STAGE9_DRAW_KEYS if key in kwargs}
        self._juggernaut_body = stage9_draw.get('juggernaut_body')
        self._juggernaut_glyphs = stage9_draw.get('juggernaut_glyphs') or ()
        self._mini_juggernauts = stage9_draw.get('mini_juggernauts') or ()
        self._juggernaut_route = stage9_draw.get('juggernaut_route') or ()
        self._barricade_sites = tuple(
            point for point, glyph in stage9_draw.get('barricade_glyphs') or ()
            if glyph == '.')
        if not self._drawing_companion:
            result = super()._draw_floor_view(**kwargs)
            self._draw_floor_overlays(kwargs)
            return result
        # The other floor of the pair: its own terrain decorations, view and
        # depth, and none of the player's surroundings. Its deferred floor
        # layers are drawn now, at its place on screen.
        saved = (self._decor, self._respawn_glows, self._cur_torched,
                 self._floor_depth_shade, self._cooling_center, self._cooling_damage,
                 self._won_chest_cell, self._confetti_cell, self._edge_shade_bounds,
                 self._edge_shade_image, self._dimmed_drawing)
        dimmed = self._dimmed_drawing
        self._decor = kwargs.get('decor')
        self._respawn_glows = kwargs.get('respawn_glows') or set()
        self._cur_torched = kwargs.get('cur_torched')
        self._floor_depth_shade = floor_depth_shade(kwargs.get('stage_num'),
                                                    kwargs.get('view_floor'))
        self._cooling_center = self._cooling_damage = None
        self._won_chest_cell = self._confetti_cell = None
        # Dimmed by a dark cover instead of per color, so sprites dim too.
        self._dimmed_drawing = False
        if kwargs.get('field'):
            self._set_edge_shade_field(kwargs['field'])
        self._letters_under_cover = dimmed
        try:
            result = super()._draw_floor_view(**kwargs)
            self._draw_floor_overlays(kwargs)
            self._draw_field_layers()
            if dimmed:
                self._draw_floor_pair_dim(kwargs.get('skip_row'))
        finally:
            (self._decor, self._respawn_glows, self._cur_torched,
             self._floor_depth_shade, self._cooling_center, self._cooling_damage,
             self._won_chest_cell, self._confetti_cell, self._edge_shade_bounds,
             self._edge_shade_image, self._dimmed_drawing) = saved
            self._letters_under_cover = False
            self._sprite_cells.clear()
            self._field_text_cells = frozenset()
            self._respawn_columns_drawn = frozenset()
            self._fallen_rock_draws = ()
            self._respawn_draws = ()
        return result

    def _draw_floor_pair_dim(self, skip_row):
        """Cover the other floor's rows (not the shared one) with black,
        above its own rows and below the player's floor's."""
        rows = range(self.field_height)
        first = min(y for y in rows if y != skip_row)
        last = max(y for y in rows if y != skip_row)
        top = self._draw_top - first * self.cell_size_y
        height = (last - first + 1) * self.cell_size_y
        order = 10 + len(self.ROW_LAYERS) * (last + self._origin_rows + 1) - 1
        group = self._row_groups.get(order)
        if group is None:
            group = self._row_groups[order] = pyglet.graphics.Group(order=order)
        width = max(self.field_pixel_width, self.window_width or 0)
        self._draw_object(
            ('floor-pair-dim', top, height, width),
            lambda: pyglet.shapes.Rectangle(
                0, top - height, width, height,
                color=self._display_color((0, 0, 0, FLOOR_PAIR_DIM_ALPHA)),
                batch=self.batch, group=group,
            ),
        )

    def _intersects_window(self, left, width):
        # The translucent sidebar still reveals the scene behind it.
        window_width = self.window_width
        # Linear enlargement can sample the adjacent render-target texel.
        guard = self.scale / LOW_RESOLUTION_DETAIL_SCALE
        return window_width is None or (left <= window_width + guard
                                        and left + width >= -guard)

    def _draw_bounded_object(self, left, width, signature, factory):
        if not self._intersects_window(left, width):
            return None
        return self._draw_object(signature, factory)

    def _field_draw_columns(self, width):
        window_width = self.window_width
        if window_width is None:
            return range(width)
        scroll = self._horizontal_scroll_px
        # Include terrain overhang, stair discs and the one-pixel seam overlap.
        margin = max(TERRAIN_SIDE, GROUND_DISC_RADIUS) * self.cell_size_x + 1
        rock = self._sprite_images.get(ROCK_SPRITE)
        if rock is not None:
            padding = max(1, round(self.scale))
            rock_scale = 1.8 * max(1, self._sprite_unit() - 2 * padding) / SPRITE_REFERENCE_PIXELS
            margin = max(margin, rock.width * rock_scale / 2 + 1)
        first = math.floor((scroll - margin) / self.cell_size_x)
        stop = math.ceil((scroll + window_width + margin) / self.cell_size_x)
        return range(max(0, first // 2 * 2), min(width, (stop + 1) // 2 * 2))

    def _field_col_x(self, col):
        return col * self.cell_size_x - self._horizontal_scroll_px

    def _field_text_x_offset(self):
        # Text is sized for a CELL_SIZE_X-wide cell; center it in the wider one.
        return ((self.cell_size_x - self._sprite_unit()) / 2
                - self._horizontal_scroll_px)

    def _horizontal_scroll_bounds(self):
        if self.field_pixel_width >= self._map_pixel_width:
            return (0, 0)
        return (0, max(0, self._map_pixel_width - self.field_pixel_width))

    def _center_camera_on_player(self, player_x):
        min_scroll, max_scroll = self._horizontal_scroll_bounds()
        player_center = (player_x + 0.5) * self.cell_size_x
        self._horizontal_scroll_px = min(
            max_scroll,
            max(min_scroll, round(player_center - self.field_pixel_width / 2)),
        )

    def _handle_horizontal_view_key(self, symbol):
        if self.field_pixel_width >= self._map_pixel_width:
            return (0, 0)
        min_scroll, max_scroll = self._horizontal_scroll_bounds()
        direction = -1 if symbol == pyglet.window.key.LEFT else 1
        self._horizontal_scroll_px = min(
            max_scroll,
            max(min_scroll, self._horizontal_scroll_px
                + direction * HORIZONTAL_VIEW_SCROLL_CELLS * self.cell_size_x),
        )
        self._camera_follow_player = False
        return (direction, 0)

    def _draw_strength_entry(self, row, label, is_player):
        # Keep the sidebar at native resolution on top of the composited field.
        scene_batch = self.batch
        self.batch = self._text_batch
        try:
            return self._draw_strength_entry_content(row, label, is_player)
        finally:
            self.batch = scene_batch

    def _strength_distance(self, distance):
        center = self.field_height // 2
        extent = max(center, self.field_height - 1 - center, 1)
        near = min(distance, extent)
        compression = STRENGTH_SPACING_COMPRESSION
        return (near - compression * near * near / (2 * extent)
                + (1 - compression) * (distance - near))

    def _strength_column_rows(self):
        center_y = (self.field_height // 2 + 0.5) * STRENGTH_SPRITE_SCALE
        margin = STRENGTH_SPRITE_SCALE / 2
        available = min(center_y - margin, self.field_height - margin - center_y)
        distance = 0
        while self._strength_distance(distance + 1) * STRENGTH_SPRITE_SCALE <= available:
            distance += 1
        return 2 * distance + 1

    def _prepare_strength_column(self, entries):
        self._strength_entry_count = len(entries)
        self._strength_player_row = next((i for i, (_, player) in enumerate(entries) if player),
                                         len(entries) // 2)

    def _build_strength_column(self, tribes, player_attack):
        entries = ui_display.build_strength_column(tribes, player_attack, len(tribes) + 3)
        player = next(i for i, (_, is_player) in enumerate(entries) if is_player)
        unit = self.cell_size_y * STRENGTH_SPRITE_SCALE
        available = self.field_height * self.cell_size_y - unit
        dists = [self._strength_distance(i) for i in range(len(entries))]
        best = (0, 0, 0, 0)
        for start in range(player + 1):
            above = player - start
            above_dist = dists[above]
            for end in range(player + 1, len(entries) + 1):
                below = end - 1 - player
                if (above_dist + dists[below]) * unit > available:
                    continue
                candidate = (end - start, -abs(above - below), -start, end)
                if candidate > best:
                    best = candidate
        return entries[-best[2]:best[3]]

    def _strength_row_center(self, row):
        rows = getattr(self, '_strength_entry_count', self._strength_column_rows())
        center = getattr(self, '_strength_player_row', rows // 2)
        unit = self.cell_size_y * STRENGTH_SPRITE_SCALE
        above = self._strength_distance(center) * unit
        below = self._strength_distance(rows - 1 - center) * unit
        height = self.field_height * self.cell_size_y
        margin = unit / 2
        factor = min(1, (height - 2 * margin) / max(above + below, 1))
        above *= factor
        below *= factor
        if center < rows - 1 - center:
            player_y = height - margin - below
        elif center > rows - 1 - center:
            player_y = margin + above
        else:
            player_y = max(margin + above, min(height / 2, height - margin - below))
        distance = abs(row - center)
        compressed = self._strength_distance(distance)
        direction = 1 if row >= center else -1
        return player_y + direction * compressed * unit * factor

    def _draw_strength_entry_content(self, row, label, is_player):
        """The character's letter at the left, and its sprite behind it.

        Labels such as "b'" show the base character with its rank mark. A
        monster type shows its sprite only once identified, as on the field;
        its rank mark is shown either way.
        """
        box_width = STRENGTH_SPRITE_CELLS * self._sprite_unit()
        box_left = self.window_width - self.strength_column_padding - box_width
        center_y = self._strength_row_center(row)
        cx = box_left + box_width / 2
        cy = self.window_height - center_y
        base, mark = label[0], label[1:]
        letter = self._letter_image(base)
        self._draw_letter(letter, box_left, cy - letter.height / 2, self._strength_letter_group)
        type_key = base + {"'": '2', '"': '3'}.get(mark, '')
        known = is_player or type_key in self._known_types
        padding = max(1, round(self.scale))
        scale = (STRENGTH_SPRITE_SCALE * 1.8 * max(1, self._sprite_unit() - 2 * padding)
                 / SPRITE_REFERENCE_PIXELS)
        picture = None
        if base in self._sprite_images and known:
            images = self._gray_images if self.map_mode else self._sprite_images
            picture = images[base]
            if not is_player:
                picture = self._strength_images[(base, self.map_mode)]
            self._draw_strength_picture(picture, cx, cy, scale)
        if mark in self._mark_images:
            # The rank mark at the sprite's right, at the field's scale, kept
            # within the entry's own row.
            image = self._mark_images[mark]
            sprite_width = picture.width * scale if picture is not None else box_width
            self._draw_strength_picture(image, cx + min(box_width, sprite_width) / 2, cy, scale,
                                        self._display_color(COLOR_MAP['default']))

    def _draw_strength_picture(self, picture, cx, cy, scale, tint=None):
        left, bottom = cx - picture.width * scale / 2, cy - picture.height * scale / 2
        if tint is None:
            tint = self._display_color((255, 255, 255))
        signature = ('strength-sprite', id(picture), left, bottom, scale, scale,
                     id(self._overlay_group), tint, id(self.batch))
        sprite = self._draw_object(
            signature,
            lambda: pyglet.sprite.Sprite(
                picture, x=left, y=bottom, batch=self.batch, group=self._overlay_group,
            ),
        )
        self._set_drawable_attribute(sprite, 'scale', scale)
        self._set_drawable_attribute(sprite, 'color', tint)
        self._set_drawable_attribute(sprite, 'opacity', STRENGTH_OPACITY)

    def _clear_drawables(self):
        for drawable in self._uncached_drawables:
            drawable.delete()
        self._uncached_drawables = []
        self._treasure_glow = None
        self._confetti = None
        self._bobbing = []
        super()._clear_drawables()
        self._sprite_cells.clear()
        self._player_cell = None
        self._fallen_rock_draws = ()
        self._respawn_draws = ()
        self._knight_join_drawn = False
        self._respawn_columns_drawn = frozenset()
        self._field_text_cells = frozenset()
        self._floor_cells = {}
        self._edge_shade_pending = False
        self._floor_backdrop_pending = False

    def _retain_drawable(self, signature):
        kind = signature[0]
        if kind == 'label':
            return not self._menu_active
        return kind in _RETAINED_DRAWABLES

    def _set_drawable_x(self, drawable, x):
        if drawable is not None and id(drawable) in self._reused_drawable_ids and getattr(drawable, 'x', x) != x:
            drawable.x = x

    def _set_drawable_color(self, drawable, color):
        if drawable is None:
            return
        if id(drawable) not in self._reused_drawable_ids:
            drawable.color = color
            return
        current = getattr(drawable, 'color', None)
        if current is None or current[:len(color)] != color:
            drawable.color = color

    def _draw_cached_sprite(
        self, left, width, signature, image, bottom, scale_x, scale_y,
        group, color=None, *, opacity=None, blend_src=None, blend_dest=None,
        bounded=True,
    ):
        """Fast path for retained sprites, avoiding closure and setter overhead on hits."""
        frame_cache = self._frame_drawable_cache
        if frame_cache is None:
            def factory():
                if blend_src is not None:
                    return pyglet.sprite.Sprite(
                        image, x=left, y=bottom, batch=self.batch, group=group,
                        blend_src=blend_src, blend_dest=blend_dest,
                    )
                return pyglet.sprite.Sprite(
                    image, x=left, y=bottom, batch=self.batch, group=group,
                )
            sprite = (
                self._draw_bounded_object(left, width, signature, factory)
                if bounded else self._draw_object(signature, factory)
            )
            if sprite is not None:
                if scale_y is None:
                    self._set_drawable_attribute(sprite, 'scale', scale_x)
                else:
                    self._set_drawable_attribute(sprite, 'scale_x', scale_x)
                    self._set_drawable_attribute(sprite, 'scale_y', scale_y)
                if color is not None:
                    self._set_drawable_attribute(sprite, 'color', color)
                if opacity is not None:
                    self._set_drawable_attribute(sprite, 'opacity', opacity)
            return sprite
        if bounded:
            window_width = self.window_width
            if window_width is not None:
                guard = self.scale / LOW_RESOLUTION_DETAIL_SCALE
                if left > window_width + guard or left + width < -guard:
                    return None
        counts = self._drawable_use_counts
        index = counts.get(signature, 0)
        counts[signature] = index + 1
        old_objects = self._drawable_cache.get(signature)
        if old_objects is not None and index < len(old_objects):
            sprite = old_objects[index]
            frame_cache.setdefault(signature, []).append(sprite)
            self._drawables.append(sprite)
            if getattr(sprite, 'x', left) != left:
                sprite.x = left
            if color is not None:
                current = getattr(sprite, 'color', None)
                if current is None or current[:len(color)] != color:
                    sprite.color = color
            return sprite
        if blend_src is not None:
            sprite = pyglet.sprite.Sprite(
                image, x=left, y=bottom, batch=self.batch, group=group,
                blend_src=blend_src, blend_dest=blend_dest,
            )
        else:
            sprite = pyglet.sprite.Sprite(
                image, x=left, y=bottom, batch=self.batch, group=group,
            )
        if scale_y is None:
            sprite.scale = scale_x
        else:
            sprite.scale_x = scale_x
            sprite.scale_y = scale_y
        if color is not None:
            sprite.color = color
        if opacity is not None:
            sprite.opacity = opacity
        frame_cache.setdefault(signature, []).append(sprite)
        self._drawables.append(sprite)
        return sprite

    def _draw_object(self, signature, factory):
        if self._retain_drawable(signature):
            return super()._draw_object(signature, factory)
        drawable = factory()
        self._uncached_drawables.append(drawable)
        self._drawables.append(drawable)
        return drawable

    def _finish_drawables(self):
        if self._frame_drawable_cache is None:
            return
        self._draw_field_layers()
        super()._finish_drawables()

    def _draw_field_layers(self):
        """Draw the floor layers and decorations put off until the field's
        characters are known."""
        occupied = set(self._sprite_cells) | self._field_text_cells | {self._player_cell}
        for pos in self._fallen_rock_draws:
            if pos not in occupied:
                self._draw_terrain(pos, d.DECOR_FALLEN_ROCKS, 'wall')
        for x, y in self._respawn_draws:
            if (x, y) not in self._respawn_columns_drawn:
                self._draw_respawn_column(self._field_col_x(x) + self.cell_size_x / 2,
                                          (y + 0.5) * self.cell_size_y, 1.0, y,
                                          RESPAWN_COLUMN_UNSEEN_COLOR)
        if not self._knight_join_drawn:
            for pos in self._knight_join_draws:
                self._draw_knight_join(pos)
        if self._floor_backdrop_pending:
            self._draw_floor_backdrop()
        if self._floor_cells:
            self._draw_floor_tiles()
        if self._edge_shade_pending:
            self._edge_shade_pending = False
            self._draw_edge_shade()
            self._draw_player_light()

    def _progress_mark_group(self):
        return self._text_overlay_group

    def _progress_mark_x_offset(self):
        return max(1, round(TEXT_PANEL_PADDING * self._menu_scale))

    def _field_overlay_font_scale(self):
        return self._status_font_scale()

    def _field_overlay_cell_width(self):
        return self._menu_cell_size_x

    def _field_overlay_y_offset(self):
        return self._menu_cell_size_y - self.cell_size_y

    def _draw_progress_panel(self, width):
        self._draw_text_panel('progress', self._progress_mark_x_offset(), width)

    def _floor_label_group(self):
        return self._text_overlay_group

    def _floor_label_x(self, label_width, overlay_cell_width):
        padding = max(1, round(TEXT_PANEL_PADDING * self._menu_scale))
        return max(0, self.window_width - self.strength_column_width - padding - label_width)

    def _draw_floor_label_panel(self, label, x, width):
        self._draw_text_panel('floor', x, width)

    def _draw_dialogue_panel(self, x, y, width, height):
        if width > 0 and height > 0:
            # Drawn with the HUD, under its text.
            drawing_hud, self._drawing_hud = self._drawing_hud, True
            try:
                self._draw_rect(
                    x,
                    y,
                    width,
                    height,
                    (0, 0, 0, TEXT_PANEL_ALPHA),
                    group=self._overlay_group,
                )
            finally:
                self._drawing_hud = drawing_hud

    def _draw_text_panel(self, kind, x, width):
        padding = max(1, round(TEXT_PANEL_PADDING * self._menu_scale))
        left = max(0, x - padding)
        row = self._floor_label_row if kind == 'floor' else self.field_height - 1
        top = (self._draw_top - row * self.cell_size_y
               + self._field_overlay_y_offset())
        bottom = top - self._menu_cell_size_y - padding
        panel_width = width + 2 * padding
        height = self._menu_cell_size_y + 2 * padding
        color = (0, 0, 0, TEXT_PANEL_ALPHA)
        signature = ('text-panel', kind, left, bottom, panel_width, height, color,
                     id(self._text_panel_group))
        batch = self._text_batch
        self._draw_object(
            signature,
            lambda: pyglet.shapes.Rectangle(
                left, bottom, panel_width, height, color=color, batch=batch,
                group=self._text_panel_group,
            ),
        )

    def _draw_golem_rubble(self, pos, visible):
        pass

    def _draw_member(self, glyph):
        name = (None if glyph.member_role == d.MEMBER_JAVELIN_ELF
                else self._member_variants.get(glyph.char))
        key = ("J" if glyph.member_role == d.MEMBER_JAVELIN_ELF else
               CAT_SPRITE if glyph.char == 'Y' else
               IRIS_V2_SPRITE if glyph.member_role == d.MEMBER_IRIS_V2 else
               IRIS_V3_SPRITE if glyph.member_role == d.MEMBER_IRIS_V3 else
               IRIS_SPRITE if glyph.char == 'I' else
               f'{name}-{self._member_skins[glyph.char]}' if name else None)
        waiting = glyph.tone == 'member_waiting'
        wounded = (f'{WOUNDED_KNIGHT_SPRITE}-{self._member_skins[glyph.char]}'
                   if self._wounded_knights and waiting
                   and glyph.member_role == d.MEMBER_KNIGHT else None)
        if wounded in self._sprite_images:
            key = wounded
        if key not in self._sprite_images:
            return super()._draw_member(glyph)
        color = self._tone_color('default')
        if glyph.member_role == d.MEMBER_JAVELIN_ELF:
            self._enlarge_neighbors = False
        try:
            # Followers stay still, smaller and with a faded outline; members
            # waiting to be met hop, but for wounded Knights lying down.
            self._draw_sprite((glyph.x, glyph.y), key, color,
                              disc_scale=0.0 if glyph.tone == 'member' else 1.0,
                              bob=waiting and key != wounded,
                              follower=glyph.tone == 'member', letter=glyph.char)
        finally:
            self._enlarge_neighbors = True
        if glyph.tone == 'member' and glyph.member_role == d.MEMBER_KNIGHT:
            if self._party_knights >= 2:
                self._draw_party_count((glyph.x, glyph.y), self._party_knights)
            if self._knight_join_draws:
                self._draw_knight_join((glyph.x, glyph.y))
                self._knight_join_drawn = True

    def _draw_knight_join(self, pos):
        """The healed Knight rises in a smaller respawn column."""
        x, y = pos
        self._draw_respawn_column(self._field_col_x(x) + self.cell_size_x / 2,
                                  (y + 0.5) * self.cell_size_y, KNIGHT_JOIN_COLUMN_SIZE,
                                  y, COLOR_MAP['default'], height=KNIGHT_JOIN_COLUMN_HEIGHT)

    def _party_count_font(self):
        """The font of the messages shown beside the player (see
        _draw_player_status_popup()), as (name, size)."""
        scale = self._status_font_scale() * MESSAGE_FONT_SIZE_SCALE
        if self._hud_font is not None:
            name, size = self._hud_font
            return name, size * scale
        return self.font_name, self._scaled_text_size(scale)

    def _draw_party_count(self, pos, count):
        """How many Knights the one following stands for: a number like the
        messages beside the player, from the lower right of its cell, like
        the terminal's digit after the K."""
        x, y = pos
        font_name, font_size = self._party_count_font()
        left = self._field_col_x(x) + self.cell_size_x * PARTY_COUNT_X
        bottom = self._draw_top - (y + 1) * self.cell_size_y
        group = self._row_group(y, 'familiar-front')
        text = str(count)
        text_color = (*self._display_color(COLOR_MAP['default']), 255)
        self._draw_object(
            ('party-count', text, font_name, font_size, left, bottom, text_color, id(group)),
            lambda: pyglet.text.Label(
                text, font_name=font_name, font_size=font_size, weight='bold',
                x=left, y=bottom, anchor_x='left', anchor_y='bottom',
                color=text_color, batch=self._text_batch, group=group,
            ),
        )

    def _loop_trail_group(self, y):
        return self._row_group(y, 'mark')

    def _stage9_party_glyphs(self, player):
        # One Knight drawn for all, with their count beside it.
        return ui_display.stage9_party_members(player)

    def _draw_stage9_terrain(self, *args):
        # Drawn as images and dots instead (see _draw_floor_view).
        pass

    def _draw_field_text(self, pos, text, color, bold=False):
        x, y = pos
        if text == d.CHAR_DUNGEON_CORE and self._dungeon_core_images:
            self._draw_dungeon_core(pos)
            return
        if text == d.CHAR_BARRIER and self._floor_images is not None:
            return  # shown by the barrier light itself
        if text in self._mark_images and (x - 1, y) in self._sprite_cells:
            return self._draw_rank_mark((x - 1, y), text, color)
        self._field_text_cells = self._field_text_cells | {pos}
        if text not in self._sprite_images:
            if self.window_width is not None:
                left = x * self.cell_size_x + self._field_text_x_offset()
                padding = self.cell_size_x
                font = self._map_font if text.isascii() else None
                width = self._text_width(text, bold, font_override=font)
                if not self._intersects_window(left - padding, width + 2 * padding):
                    return
            if text == '+':
                # The respawn mark stands over a Stage 7 stair drawn on its cell.
                return super()._draw_field_text((x, y - FIELD_TEXT_RAISE), text, color, bold,
                                                group=self._row_group(y, 'mark'))
            return super()._draw_field_text((x, y - FIELD_TEXT_RAISE), text, color, bold)
        tribe = d.CHAR_TO_MONSTER_TRIBE.get(text)
        met_elf = tribe is not None and tribe.is_elf and not bold
        # Monsters (elves included), fairies, and unidentified characters hop;
        # treasure chests stay still.
        bob = (text in d.CHAR_TO_MONSTER_TRIBE or text in d.CHAR_TO_FAIRY_TRIBE
               or text in UNKNOWN_SPRITES)
        # Monsters, fairies and chests carry their letter in front (not the
        # stand-ins for unidentified characters).
        letter = (text if text in d.CHAR_TO_MONSTER_TRIBE or text in d.CHAR_TO_FAIRY_TRIBE
                  or text == d.CHAR_TREASURE else None)
        self._draw_sprite(pos, text, color, shade=MET_ELF_SHADE if met_elf else 1.0,
                          bob=bob, letter=letter)

    def _dungeon_core_placement(self, pos, image):
        """The core image's width, left, bottom and scales on `pos`."""
        x, y = pos
        cells = self._dungeon_core_cells
        width = (cells * DUNGEON_CORE_CELL_UNITS
                 * max(1, self._sprite_unit() - 2 * max(1, round(self.scale))))
        factor = width / (cells * self.cell_size_x)
        left = self._field_col_x(x) + (self.cell_size_x - width) / 2
        bottom = self._draw_top - (
            y + 0.5 + (0.5 + self._dungeon_core_under) * factor
        ) * self.cell_size_y
        scale_x = width / image.width
        scale_y = (
            (1 + self._dungeon_core_under + self._dungeon_core_overhang)
            * self.cell_size_y * factor
            / image.height
        )
        return width, left, bottom, scale_x, scale_y

    def _core_calamity_core_sprites(self, pos, group):
        """The core over its calamity's smoke, lit, with its light layer
        (or the image itself) added again as it blazes up."""
        image = self._dungeon_core_images.get(self._dungeon_core_growth)
        if image is None:
            return []
        _, left, bottom, scale_x, scale_y = self._dungeon_core_placement(pos, image)
        light = self._dungeon_core_light_images.get(self._dungeon_core_growth, image)
        sprites = []
        for picture, blend, strength in (
            (image, {}, None),
            (light, {"blend_src": pyglet.gl.GL_SRC_ALPHA,
                     "blend_dest": pyglet.gl.GL_ONE}, CORE_CALAMITY_CORE_BLAZE),
        ):
            sprite = pyglet.sprite.Sprite(picture, x=left, y=bottom, batch=self.batch,
                                          group=group, **blend)
            sprite.update(scale_x=scale_x, scale_y=scale_y)
            sprite.color = self._display_color((255, 255, 255))
            sprites.append((sprite, strength))
        return sprites

    def present_core_calamity(self, at, view):
        """The core ran wild at the time limit: cut to it (its floor, and
        the camera only far enough that it is in sight) and play its
        calamity, the player kneeling as it starts; then leave the camera as
        it was for the final screen."""
        if self.combat_effect_seconds == 0 or self._closed:
            return
        scroll = self._horizontal_scroll_px
        follow = self._camera_follow_player
        x = at[0]
        min_scroll, max_scroll = self._horizontal_scroll_bounds()
        margin = CORE_CALAMITY_EDGE_CELLS * self.cell_size_x
        left = x * self.cell_size_x - margin
        right = (x + 1) * self.cell_size_x + margin
        # The strength column covers the right of the field.
        visible = self.field_pixel_width - self.strength_column_width
        if left < scroll:
            self._horizontal_scroll_px = max(min_scroll, left)
        elif right > scroll + visible:
            self._horizontal_scroll_px = min(max_scroll, right - visible)
        self._camera_follow_player = False
        try:
            self.draw_stage(**view)
            self.draw_core_calamity(at)
        finally:
            self._horizontal_scroll_px = scroll
            self._camera_follow_player = follow

    def _draw_aa_overlay_glyph(self, pos, glyph, color, group):
        """Draw a plain ASCII glyph directly on the field (bypassing sprite lookups
        such as '*' -> Dungeon Core) while respecting horizontal scroll."""
        x, y = pos
        if self.window_width is not None:
            left = x * self.cell_size_x + self._field_text_x_offset()
            padding = self.cell_size_x
            font = self._map_font if glyph.isascii() else None
            width = self._text_width(glyph, True, font_override=font)
            if not self._intersects_window(left - padding, width + 2 * padding):
                return
        PygletUI._draw_field_text(
            self, (x, max(0.0, y - FIELD_TEXT_RAISE)), glyph, color, bold=True, group=group,
        )

    def _draw_stage8_intro_cell(self, pos, glyph, tone, bg_group, fg_group):
        """One cell of Stage 8's intro skit (see stage8.intro_phases): the
        experimental device's '[' draws its image over the three cells (its
        core and ']' then draw nothing), and the researcher 'R' is his
        sprite, facing the device until he flees west and then north. The
        explosion's '*'s, and anything without its images, stay ASCII."""
        device = self._intro_device()
        if device is not None and self._lab_device_images:
            (left_x, device_y), stage = device
            if pos == (left_x, device_y):
                self._draw_lab_device(pos, stage)
                return
            if pos in ((left_x + 1, device_y), (left_x + 2, device_y)):
                return
        if glyph == 'R' and RESEARCHER_SPRITE in self._sprite_images:
            facing = self._researcher_facing(pos)
            key = RESEARCHER_SPRITE if facing == 'down' else f'{RESEARCHER_SPRITE} {facing}'
            if key not in self._sprite_images:
                key = RESEARCHER_SPRITE
            self._draw_sprite(pos, key, self._tone_color('default'), disc_scale=0)
            return
        self._draw_aa_overlay_glyph(pos, glyph, self._tone_color(tone), fg_group)

    def _intro_device(self):
        """((x, y) of its '[', stage) of the experimental device in the
        intro skit's frame being drawn, or None once it has blown up."""
        cells = {pos: (glyph, tone) for pos, glyph, tone in self._stage8_intro_cells}
        for (x, y), (glyph, _) in cells.items():
            if glyph != '[':
                continue
            core, core_tone = cells.get((x + 1, y), ('=', 'yellow'))
            stage = LAB_DEVICE_STAGE_BY_CORE.get(core, 'critical')
            if core_tone == 'red':
                stage = 'critical'
            return (x, y), stage
        return None

    @staticmethod
    def _researcher_facing(pos):
        """The researcher faces the device (east of him) at his post, west
        as he runs from it, and north once he turns up toward the exit."""
        from .. import stage8

        start_x, start_y = stage8.RESEARCHER_START
        if pos[1] < start_y:
            return 'up'
        return 'left' if pos[0] < start_x else 'right'

    def _draw_lab_device(self, pos, stage):
        """Stage 8's experimental device at `stage` over its three cells
        from `pos` (its left cell), placed by lab-device.json: centred on
        them, reaching `left` and `right` past their sides, from `under`
        below them to `overhang` above."""
        x, y = pos
        image = self._lab_device_images[stage]
        placement = self._lab_device_placement
        cells = placement['cells']
        reach_left, reach_right = placement.get('left', 0.0), placement.get('right', 0.0)
        under, overhang = placement['under'], placement['overhang']
        width = (reach_left + cells + reach_right) * self.cell_size_x
        left = self._field_col_x(x) + (3 - cells) * self.cell_size_x / 2 - reach_left * self.cell_size_x
        bottom = self._draw_top - (y + 1 + under) * self.cell_size_y
        height = (under + 1 + overhang) * self.cell_size_y
        scale_x, scale_y = width / image.width, height / image.height
        group = self._row_group(y, 'sprite')
        world_left = left + self._horizontal_scroll_px
        signature = ('lab-device', id(image), world_left, bottom, scale_x, scale_y, id(group))
        self._draw_cached_sprite(
            left, width, signature, image, bottom, scale_x, scale_y, group,
        )

    def _draw_juggernaut_glyphs(self, skip_row=None):
        """Stage 8's 1x1 Mini-Juggernauts drawn as ASCII 'N' until dedicated sprites exist."""
        for (x, y), glyph in self._juggernaut_glyphs:
            if y == skip_row:
                continue
            self._draw_aa_overlay_glyph(
                (x, y), glyph, self._tone_color('magenta'), self._row_group(y, 'mark'),
            )

    def _draw_core_shard(self, entity, glyph):
        """A shard is its own sprite on the cell of its "*"; its brackets
        are not drawn."""
        if 'shard' not in self._sprite_images:
            return False
        if glyph.char == d.CHAR_DUNGEON_CORE:
            color = self._dim_color(CORE_DISC_COLOR) if glyph.dim else CORE_DISC_COLOR
            self._draw_sprite((glyph.x, glyph.y), self._shard_sprite(entity.uid), color,
                              letter=d.CHAR_DUNGEON_CORE)
        return True

    def _shard_sprite(self, uid):
        """The shard's sprite key. The shards are made one after another,
        so their uids pick different variants."""
        variant = uid % SHARD_VARIANTS
        key = f'shard{variant}' if variant else 'shard'
        return key if key in self._sprite_images else 'shard'

    def _draw_dungeon_core(self, pos):
        x, y = pos
        image = self._dungeon_core_images[self._dungeon_core_growth]
        cx = self._field_col_x(x) + self.cell_size_x / 2
        cy = (y + 0.5) * self.cell_size_y
        shade = 1.0 if self._cur_torched is not None and self._cur_torched[y][x] else TERRAIN_EXPLORED_SHADE
        self._draw_field_letter(pos, d.CHAR_DUNGEON_CORE, shade != 1.0)
        glow = self._display_color(tuple(round(c * shade) for c in CORE_DISC_COLOR))
        self._draw_ground_disc(cx, cy, GROUND_DISC_RADIUS * self._sprite_unit(), glow)
        width, left, bottom, scale_x, scale_y = self._dungeon_core_placement(pos, image)
        light = self._dungeon_core_light_images.get(self._dungeon_core_growth)
        # Without its light layer, the core is not dimmed out of view, so its
        # glow does not go dark.
        if light is None:
            shade = 1.0
        tint = self._display_color((round(255 * shade),) * 3)
        group = self._row_group(y, 'wall')
        world_left = left + self._horizontal_scroll_px
        signature = ('dungeon-core', id(image), world_left, bottom, scale_x, scale_y, id(group))
        self._draw_cached_sprite(
            left, width, signature, image, bottom, scale_x, scale_y, group, tint,
        )
        if shade == 1.0:
            return
        # Out of view, the glow is added back over the dimmed image.
        light_tint = self._display_color((round(255 * (1 - shade)),) * 3)
        light_group = self._row_group(y, 'column')
        signature = ('dungeon-core-light', id(light), world_left, bottom, scale_x, scale_y,
                     id(light_group))
        self._draw_cached_sprite(
            left, width, signature, light, bottom, scale_x, scale_y, light_group, light_tint,
            blend_src=pyglet.gl.GL_SRC_ALPHA, blend_dest=pyglet.gl.GL_ONE,
        )

    @staticmethod
    def _load_juggernaut_images(folder, name, load):
        """The placement, images and light layers by facing of `name`'s
        images in `folder` (see build-juggernaut.py), or (None, {}, {}) when
        any facing is missing; no light layers unless all four are there."""
        paths = {facing: folder / f'{name}-{facing}.png' for facing in JUGGERNAUT_FACINGS}
        if not all(path.is_file() for path in paths.values()):
            return None, {}, {}
        placement = json.loads((folder / f'{name}.json').read_text())
        images = {facing: load(pyglet.image.load(str(path))) for facing, path in paths.items()}
        light_paths = {facing: path.with_name(f'{path.stem}-light.png')
                       for facing, path in paths.items()}
        lights = {}
        if all(path.is_file() for path in light_paths.values()):
            lights = {facing: load(pyglet.image.load(str(path)))
                      for facing, path in light_paths.items()}
        return placement, images, lights

    def _juggernaut_cells_in_view(self, pos, footprint=2):
        x, y = pos
        torched = self._cur_torched
        return torched is not None and any(
            0 <= cy < len(torched) and 0 <= cx < len(torched[cy]) and torched[cy][cx]
            for cx in range(x, x + footprint) for cy in range(y, y + footprint))

    def _juggernaut_placement_on(self, pos, image, placement=None, footprint=2):
        """The Juggernaut image's width, left, bottom and scales with the
        upper left of its `footprint` x `footprint` cells at `pos`: `cells`
        cells wide, centred on them, from `under` below them to `overhang`
        above."""
        x, y = pos
        placement = placement or self._juggernaut_placement
        cells, under, overhang = placement['cells'], placement['under'], placement['overhang']
        width = cells * self.cell_size_x
        left = self._field_col_x(x) + (footprint - cells) * self.cell_size_x / 2
        bottom = self._draw_top - (y + footprint + under) * self.cell_size_y
        height = (under + footprint + overhang) * self.cell_size_y
        return width, left, bottom, width / image.width, height / image.height

    def _draw_mini_juggernaut(self, pos, facing):
        """One of Stage 8's Mini-Juggernauts on its cell, turned to `facing`."""
        self._draw_juggernaut(pos, facing, mini=True)

    def _draw_juggernaut(self, pos, facing, mini=False):
        """Stage 9's Juggernaut on its 2x2 cells (with `mini`, a Stage 8
        Mini-Juggernaut on its one cell), turned to `facing`. Out of view it
        is dimmed like the explored terrain, and the light of its glow is
        added back over it, so the glow stays bright."""
        x, y = pos
        if mini:
            images, lights = self._mini_juggernaut_images, self._mini_juggernaut_light_images
            placement, footprint, kind = self._mini_juggernaut_placement, 1, 'mini-juggernaut'
        else:
            images, lights = self._juggernaut_images, self._juggernaut_light_images
            placement, footprint, kind = self._juggernaut_placement, 2, 'juggernaut'
        image = images.get(facing) or images['down']
        light = lights.get(facing)
        width, left, bottom, scale_x, scale_y = self._juggernaut_placement_on(
            pos, image, placement, footprint)
        shade = (1.0 if light is None or self._juggernaut_cells_in_view(pos, footprint)
                 else TERRAIN_EXPLORED_SHADE)
        tint = self._display_color((round(255 * shade),) * 3)
        # In the row of its lower cells, among the characters.
        group = self._row_group(y + footprint - 1, 'sprite')
        world_left = left + self._horizontal_scroll_px
        signature = (kind, id(image), world_left, bottom, scale_x, scale_y, id(group))
        self._draw_cached_sprite(
            left, width, signature, image, bottom, scale_x, scale_y, group, tint,
        )
        # Its letter, as the terminal shows it, at the lower left of its cells.
        self._draw_field_letter((x, y + footprint - 1), JUGGERNAUT_LETTER, shade != 1.0)
        if shade == 1.0:
            return
        light_tint = self._display_color((round(255 * (1 - shade)),) * 3)
        light_group = self._row_group(y + footprint - 1, 'pillar-front')
        signature = (f'{kind}-light', id(light), world_left, bottom, scale_x, scale_y,
                     id(light_group))
        self._draw_cached_sprite(
            left, width, signature, light, bottom, scale_x, scale_y, light_group, light_tint,
            blend_src=pyglet.gl.GL_SRC_ALPHA, blend_dest=pyglet.gl.GL_ONE,
        )

    @staticmethod
    def _bridgehead_halves(path):
        """The placement of a bridgehead image by its json beside it (spans
        of '/' and '\\' as (reach west, width), under, height, in cells) and
        a function splitting such an image into its two cells' parts."""
        placement = json.loads(path.with_suffix('.json').read_text())
        # The image may reach past the two cells' sides; it is split at the
        # line between them, and each part keeps its overhang.
        left, right = placement.get('left', 0.0), placement.get('right', 0.0)
        spans = {'/': (left, left + 1), '\\': (0.0, 1 + right)}

        def halves(image):
            split = round(image.width * (left + 1) / (left + 2 + right))
            return {'/': image.get_region(0, 0, split, image.height),
                    '\\': image.get_region(split, 0, image.width - split, image.height)}

        return ((spans, placement['under'], 1 + placement['under'] + placement['overhang']),
                halves)

    def _draw_barricade_sites(self, torched, show_all, skip_row=None):
        """The sites the Mason can build a barricade on: a yellow dot in the
        middle of each explored site (each site when entities are all
        shown), like Stage 7's trail dots and the terminal's dots."""
        radius = max(1, min(self.cell_size_x, self.cell_size_y) / 8)
        color = self._display_color(COLOR_MAP[CI_YELLOW])
        hidden = {pos for pos, _ in self._juggernaut_glyphs} if self._juggernaut_body is None else ()
        for x, y in self._barricade_sites:
            if y == skip_row or (x, y) in hidden or not (show_all or (torched and torched[y][x])):
                continue
            center_x = self._field_col_x(x) + self._field_col_width(x) / 2
            center_y = self._draw_top - (y + 0.5) * self.cell_size_y
            group = self._loop_trail_group(y)
            self._draw_bounded_object(
                center_x - radius, 2 * radius,
                ('barricade-site', center_x, center_y, radius, color, id(group)),
                lambda: pyglet.shapes.Circle(center_x, center_y, radius, color=color,
                                             batch=self.batch, group=group),
            )

    def _draw_juggernaut_route(self, field, skip_row=None):
        """The Juggernaut's forecast route as red dots on the floor and
        stairs, like the terminal's; dimmed out of view."""
        if not field:
            return
        torched = self._cur_torched
        radius = max(1, min(self.cell_size_x, self.cell_size_y) / 8)
        for x, y in self._juggernaut_route:
            if (y == skip_row or not 0 <= y < len(field) or not 0 <= x < len(field[y])
                    or field[y][x] not in (d.CHAR_FLOOR, d.CHAR_STAIRS_UP, d.CHAR_STAIRS_DOWN)):
                continue
            seen = torched is not None and torched[y][x]
            color = self._display_color(
                COLOR_MAP[CI_RED] if seen else self._dim_color(COLOR_MAP[CI_RED]))
            center_x = self._field_col_x(x) + self.cell_size_x / 2
            center_y = self._draw_top - (y + 0.5) * self.cell_size_y
            # Under the characters of its row.
            group = self._row_group(y, 'wall')
            self._draw_bounded_object(
                center_x - radius, 2 * radius,
                ('juggernaut-route', center_x, center_y, radius, color, id(group)),
                lambda: pyglet.shapes.Circle(center_x, center_y, radius, color=color,
                                             batch=self.batch, group=group),
            )

    def _letter_image(self, char):
        """The outlined letter of `char` (see LETTER_FONT_NAME), made once per
        dot size."""
        dot = max(1, math.floor(self.scale))
        image = self._letter_images.get((char, dot))
        if image is None:
            if self._letter_font is None:
                self._letter_font = pyglet.font.load(
                    LETTER_FONT_NAME, size=LETTER_EM_DOTS * LETTER_SAMPLE_DOT, dpi=72)
            mask = pixel_glyph_mask(self._letter_font, char, LETTER_SAMPLE_DOT)
            image = self._letter_images[(char, dot)] = outlined_letter_image(mask, dot)
        return image

    def _draw_letter(self, image, left, bottom, group, dimmed=False, bounded=False):
        """A letter image with its lower left at window pixel (left, bottom),
        snapped to whole pixels so its dots stay sharp."""
        left, bottom = round(left), round(bottom)
        white = COLOR_MAP['default']
        tint = self._display_color(self._dim_color(white) if dimmed else white)
        signature = ('letter', id(image), left + self._horizontal_scroll_px, bottom, id(group))
        scene_batch = self.batch
        self.batch = self._text_batch
        try:
            self._draw_cached_sprite(left, image.width, signature, image, bottom, 1, None,
                                     group, tint, bounded=bounded)
        finally:
            self.batch = scene_batch

    def _draw_field_letter(self, pos, char, dimmed):
        x, y = pos
        image = self._letter_image(char)
        dx, dy = LETTER_FIELD_INSET
        left = self._field_col_x(x) + dx * self.cell_size_x
        bottom = self._draw_top - (y + 1 - dy) * self.cell_size_y
        self._draw_letter(image, left, bottom, self._field_letter_group,
                          dimmed or self._letters_under_cover, bounded=True)

    def _draw_rank_mark(self, pos, mark, color):
        """Tinted 3D apostrophe(s) at the upper right of the sprite in `pos`."""
        x, y = pos
        image = self._mark_images[mark]
        size = self._sprite_cells[pos]
        padding = max(1, round(self.scale))
        scale = size * 1.8 * max(1, self._sprite_unit() - 2 * padding) / SPRITE_REFERENCE_PIXELS
        dx, dy = (size * offset for offset in MARK_OFFSET)
        left = (self._field_col_x(x) + 0.5 * self.cell_size_x + dx * self._sprite_unit()
                - image.width * scale / 2)
        bottom = self._draw_top - (y + 0.5 - dy) * self.cell_size_y - image.height * scale / 2
        group = self._row_group(y, 'hover-mark' if pos == self._hovered_cell() else 'mark')
        # White like the strength column, not the strength color; only the
        # half-bright dimming of the glyph is kept.
        white = COLOR_MAP['default']
        dimmed = color in _DIMMED_COLOR_MAP_VALUES
        tint = self._display_color(self._dim_color(white) if dimmed else white)
        world_left = left + self._horizontal_scroll_px
        signature = ('sprite', id(image), world_left, bottom, scale, scale, id(group))
        self._draw_cached_sprite(
            left, image.width * scale, signature, image, bottom, scale, None, group, tint,
        )

    def _draw_fairy_slot(self, pos, char):
        if char not in self._sprite_images:
            return super()._draw_fairy_slot(pos, char)
        x, y = pos
        dx, dy = FAMILIAR_OFFSET
        cx = self._field_col_x(x - 1) + 0.5 * self.cell_size_x + dx * self._sprite_unit()
        cy = (y + 0.5 - dy) * self.cell_size_y
        self._place_sprite(char, cx, cy, FAMILIAR_SIZE, y, 'familiar', dimmed=False)
        self._draw_pillar(cx, cy, FAMILIAR_SIZE, y, COLOR_MAP[CI_GREEN], familiar=True)
        # Its letter centred just below its feet.
        image = self._letter_image(char)
        self._draw_letter(image, cx - image.width / 2, self._draw_top - cy - image.height,
                          self._field_letter_group, self._letters_under_cover, bounded=True)

    def _neighbor_of_player(self, pos):
        if not self._enlarge_neighbors or self._player_cell is None:
            return False
        px, py = self._player_cell
        return abs(pos[0] - px) + abs(pos[1] - py) == 1

    def _draw_sprite(self, pos, text, color, upper_right_color=None, shade=1.0, disc_scale=1.0,
                     bob=False, follower=False, layer=None, sink=0, letter=None):
        x, y = pos
        cx, cy = self._field_col_x(x) + self.cell_size_x / 2, (y + 0.5) * self.cell_size_y
        dimmed = color in _DIMMED_COLOR_MAP_VALUES
        if self.map_mode and max(color) <= 128 and max(color) - min(color) <= 16:
            # Map sprites use a grey texture. Preserve the half-bright marker
            # for dim neutral colors supplied by callers outside COLOR_MAP.
            dimmed = True
        if follower:
            size = FOLLOWER_SCALE
        else:
            size = NEIGHBOR_SCALE if self._neighbor_of_player(pos) else 1.0
        hovered = pos == self._hovered_cell()
        if hovered:
            size *= HOVER_SCALE
        glow = color if text in UNKNOWN_SPRITES else None
        top = self._place_sprite(text, cx, cy, size, y,
                                 layer or ('hover' if hovered else 'sprite'), dimmed, shade, glow,
                                 bob=bob and not self.map_mode and self._in_view(pos),
                                 follower=follower, sink=sink)
        if hovered:
            self._draw_hover_name(pos, text, top)
        elif letter is not None:
            self._draw_field_letter(pos, letter, dimmed)
        self._sprite_cells[pos] = size
        if text in d.CHAR_TO_FAIRY_TRIBE:
            green = COLOR_MAP[CI_GREEN]
            self._draw_pillar(cx, cy, size, y, self._dim_color(green) if dimmed else green)
        elif text in UNKNOWN_SPRITES:
            self._draw_pillar(cx, cy, size, y,
                              tuple(round(c * shade * UNKNOWN_PILLAR) for c in color))
        tribe = d.CHAR_TO_MONSTER_TRIBE.get(text)
        if (upper_right_color is None and tribe is not None
                and tribe.effect == d.EFFECT_UNLOCK_TREASURE
                and color in (COLOR_MAP[CI_YELLOW], self._dim_color(COLOR_MAP[CI_YELLOW]))):
            # A beatable boss: blue like any beatable monster, with the
            # upper-right half yellow for the treasure it unlocks.
            blue = COLOR_MAP[CI_BLUE]
            color, upper_right_color = self._dim_color(blue) if dimmed else blue, color
        # Keep the original semantic color (strength, poison, etc.) readable
        # as a glowing disc on the ground the character stands on.
        if text in UNKNOWN_SPRITES:
            reference = COLOR_MAP[UNKNOWN_DISC_REFERENCE]
            if dimmed:
                reference = self._dim_color(reference)
            shade *= min(1.0, _luminance(reference) / max(_luminance(color), 1))
        color = tuple(round(c * shade) for c in color)
        if disc_scale:
            self._draw_ground_disc(cx, cy, disc_scale * GROUND_DISC_RADIUS * self._sprite_unit(),
                                   color, upper_right_color)
            if pos in self._respawn_draws:
                self._draw_respawn_column(cx, cy, size, y, color)
                self._respawn_columns_drawn = self._respawn_columns_drawn | {pos}
        return top

    def _draw_hover_name(self, pos, text, head_top):
        if text in UNKNOWN_SPRITES:
            return
        name = tr(SPRITE_NAMES[text]) if text in SPRITE_NAMES else text
        size_scale = self._status_font_scale() * MESSAGE_FONT_SIZE_SCALE
        font_size = self.font_size * size_scale
        font_name = self.font_name
        cx = self._field_col_x(pos[0]) + self.cell_size_x / 2
        bottom = self._draw_top - head_top + LP_GAUGE_GAP * self._sprite_unit()
        anchor_y = 'bottom'
        # The first walkable row sits just below the dungeon's top wall.
        if pos[1] <= 1:
            bottom = (self._draw_top - (pos[1] + 0.5) * self.cell_size_y
                      - LP_GAUGE_GAP * self._sprite_unit())
            anchor_y = 'top'
        group = self._row_group(pos[1], 'hover-name')
        color = (*self._display_color(COLOR_MAP['default']), 255)
        signature = ('hover-name', name, font_name, font_size, cx, bottom,
                     anchor_y, color, id(group))
        self._draw_object(
            signature,
            lambda: pyglet.text.Label(
                name, font_name=font_name, font_size=font_size,
                weight='bold',
                x=cx, y=bottom, anchor_x='center', anchor_y=anchor_y,
                color=color, batch=self._text_batch, group=group,
            ),
        )

    def _place_sprite(self, text, cx, cy, size, row, layer, dimmed, shade=1.0, glow=None,
                      bob=False, follower=False, sink=0):
        """Draw a character image with its feet at field pixel (cx, cy); returns
        the field pixel y of the top of the character in it. `sink` lowers the
        image alone by that many pixels; the returned top stays put.

        With `glow`, the image is tinted slightly (UNKNOWN_TINT) toward that color.
        """
        images = self._gray_images if self.map_mode else self._sprite_images
        swapped = THEME_SPRITES.get(self._terrain_theme, {}).get(text)
        if swapped in images:
            text = swapped
        picture = self._follower_image(text) if follower else images[text]
        padding = max(1, round(self.scale))
        width = max(1, self._sprite_unit() - 2 * padding)
        scale = size * 1.8 * width / SPRITE_REFERENCE_PIXELS
        left = cx - picture.width * scale / 2
        bottom = (self._draw_top - cy - (picture.height / 2 - SPRITE_GROUND_OFFSET_PIXELS) * scale
                  - sink)
        group = self._row_group(row, layer)
        tint = ((128, 128, 128) if dimmed else
                (round(255 * shade),) * 3 if shade < 1 else (255, 255, 255))
        if glow is not None:
            peak = max(max(glow), 1)
            tint = tuple(round(t * (1 - UNKNOWN_TINT + UNKNOWN_TINT * g / peak))
                         for t, g in zip(tint, glow))
        tint = self._display_color(tint)
        world_left = left + self._horizontal_scroll_px
        signature = ('sprite', id(picture), world_left, bottom, scale, scale, id(group))
        sprite = self._draw_cached_sprite(
            left, picture.width * scale, signature, picture, bottom, scale, None, group, tint,
        )
        if sprite is not None:
            target_y = bottom + (self._bob_offset() if (bob and self._bob_raised) else 0)
            if getattr(sprite, 'y', target_y) != target_y:
                sprite.y = target_y
            if bob:
                # Only the character hops; its disc and pillar stay on the ground.
                self._bobbing.append((sprite, bottom))
        head_room = self._sprite_head_room.get(text, 0)
        return cy - (picture.height / 2 + SPRITE_GROUND_OFFSET_PIXELS - head_room) * scale

    def _draw_pillar(self, cx, cy, size, row, color, familiar=False):
        """Additive light cylinder around a fairy: far wall behind, near wall over it."""
        for side in ('back', 'front'):
            self._draw_light_wall(self._pillar_images[side], side, cx, cy,
                                  size * PILLAR_RADIUS, size * PILLAR_HEIGHT, row, color,
                                  familiar)

    def _draw_respawn_column(self, cx, cy, size, row, color, height=1.0):
        """Swirled light column of a respawned character, in its ground disc's main color.

        The space between the bands takes a dimmer copy of that color.
        `height` scales the column's height alone.
        """
        gap_color = tuple(round(c * RESPAWN_COLUMN_GAP_SHADE) for c in color)
        for side in ('back', 'front'):
            for gaps, tint in ((False, color), (True, gap_color)):
                self._draw_light_wall(self._respawn_column_images[side, gaps], side, cx, cy,
                                      size * RESPAWN_COLUMN_RADIUS,
                                      size * RESPAWN_COLUMN_HEIGHT * height, row, tint)

    def _draw_light_wall(self, image, side, cx, cy, radius, height, row, color,
                         familiar=False):
        """One additive wall of a light cylinder; radius and height in cell widths."""
        unit = self._sprite_unit()
        radius *= unit
        layer = 'pillar-back' if side == 'back' else 'pillar-front'
        left = cx - radius
        bottom = self._draw_top - cy - radius * GROUND_DISC_FLATTEN
        scale_x = 2 * radius / image.width
        scale_y = (height * unit + 2 * radius * GROUND_DISC_FLATTEN) / image.height
        group = self._row_group(row, 'familiar-front' if familiar and side == 'front'
                                else layer)
        tint = self._display_color(color)
        world_left = left + self._horizontal_scroll_px
        signature = ('sprite', id(image), world_left, bottom, scale_x, scale_y,
                     id(group), pyglet.gl.GL_SRC_ALPHA, pyglet.gl.GL_ONE)
        self._draw_cached_sprite(
            left, image.width * scale_x, signature, image, bottom, scale_x, scale_y, group, tint,
            blend_src=pyglet.gl.GL_SRC_ALPHA, blend_dest=pyglet.gl.GL_ONE,
        )

    def _draw_ground_disc(self, cx, cy, radius, color, upper_right_color=None, opacity=255):
        """A disc seen at the sprites' 60-degree view, fading outward, below the sprite.

        With `upper_right_color`, that half of the disc takes the second color.
        """
        if upper_right_color is None:
            parts = [(self._disc_image, color)]
        else:
            parts = list(zip(self._disc_halves, (color, upper_right_color)))
        ry = radius * GROUND_DISC_FLATTEN
        for image, tint in parts:
            left, bottom = cx - radius, self._draw_top - cy - ry
            scale_x = 2 * radius / image.width
            scale_y = 2 * ry / image.height
            draw_tint = self._display_color(tint)
            world_left = left + self._horizontal_scroll_px
            signature = ('sprite', id(image), world_left, bottom, scale_x, scale_y,
                         id(self._disc_group), opacity)
            self._draw_cached_sprite(
                left, image.width * scale_x, signature, image, bottom, scale_x, scale_y,
                self._disc_group, draw_tint, opacity=opacity,
            )
