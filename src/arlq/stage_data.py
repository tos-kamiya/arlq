"""Stage layouts, rosters, and spawn configuration."""


from .symbols import CHAR_DRAGON, CHAR_FIRE_DRAKE, CHAR_PEGASUS

Point = tuple[int, int]
STAGE1_COLUMN_MARGIN: int = 1
STAGE2_BOSS_BARRIER_COUNT: int = 5


def make_spawn_configs(tribes, spawn_config, monster_tribe):
    """Build the first two stages' spawns from the shared tribe definitions."""
    # Stage 1 spawn configurations.
    # Stage 1 is a smaller, introductory map: it walls off this many tile
    # columns on each of the left and right edges (6 -> 4 wide), leaving
    # TILE_NUM_Y unchanged.
    SPAWN_CONFIGS_ST1 = [
        spawn_config(tribes["a"], 9),
        spawn_config(tribes["A"], 2),
        spawn_config(tribes["b"], 4),
        spawn_config(tribes["b"], 1),
        spawn_config(tribes["c"], 1),
        spawn_config(tribes["d"], 2),
        spawn_config(tribes[CHAR_DRAGON], 1),
        spawn_config(tribes["n"], 0.7),
        spawn_config(tribes["o"], 0.7),
    ]

    # Stage 2 spawn configurations.
    HIGH_ELF_DECOY = monster_tribe("H", level=0, feed=0, passive=True)
    SPAWN_CONFIGS_ST2 = [
        spawn_config(tribes["a"], 20),
        spawn_config(tribes["A"], 3),
        spawn_config(tribes["b"], 4),
        spawn_config(tribes["b"], 2, empowered=2),
        spawn_config(tribes["b"], 1),
        spawn_config(tribes["c"], 2),
        spawn_config(tribes["C"], 1),
        spawn_config(tribes["d"], 4),
        spawn_config(tribes[CHAR_FIRE_DRAKE], 1),
        spawn_config(tribes["e"], 1),
        spawn_config(tribes["g"], 1),
        spawn_config(HIGH_ELF_DECOY, 1),
        spawn_config(tribes["X"], 1),
        spawn_config(tribes["n"], 0.7),
        spawn_config(tribes["o"], 0.7),
        spawn_config(tribes[CHAR_PEGASUS], 0.7),
    ]

    # Mapping stages to their corresponding spawn configurations.
    STAGE_TO_SPAWN_CONFIGS = [
        SPAWN_CONFIGS_ST1,
        SPAWN_CONFIGS_ST2,
        [],  # Stage 3 uses its per-floor roster in game_engine.py.
        [],  # Stage 4 uses its per-floor roster in game_engine.py.
    ]
    return HIGH_ELF_DECOY, SPAWN_CONFIGS_ST1, SPAWN_CONFIGS_ST2, STAGE_TO_SPAWN_CONFIGS


# Per-floor rosters for the multi-floor stages. Each entry is
# (tribe character, population, empowered rank).
STAGE3_FLOOR_LAYOUT: list[tuple[int, int]] = [(1, 0), (0, 0), (0, 0)]
STAGE3_STAIR_PAIRS_PER_TRANSITION = 1
STAGE3_ROSTER: list[list[tuple[str, int, int]]] = [
    [
        ("a", 20, 1),
        ("A", 2, 1),
        ("b", 8, 1),
        ("b", 2, 1),
        ("c", 1, 1),
        ("c", 1, 2),
        ("d", 3, 1),
        ("d", 3, 2),
        ("l", 1, 1),
        ("J", 1, 1),
        ("n", 1, 1),
        ("o", 1, 1),
        (CHAR_PEGASUS, 1, 1),
    ],
    [
        ("a", 16, 1),
        ("A", 2, 1),
        ("b", 3, 1),
        ("b", 3, 2),
        ("b", 2, 1),
        ("c", 1, 1),
        ("c", 1, 2),
        ("d", 3, 1),
        ("d", 3, 2),
        ("l", 1, 1),
        ("K", 1, 1),
        ("n", 1, 1),
        ("o", 1, 1),
        (CHAR_PEGASUS, 1, 1),
    ],
    [
        ("a", 12, 1),
        ("A", 2, 1),
        ("b", 2, 1),
        ("b", 4, 2),
        ("b", 2, 1),
        ("d", 3, 1),
        ("d", 3, 2),
        ("l", 1, 1),
        ("w", 1, 1),
        ("W", 1, 1),
        ("H", 1, 1),
        ("n", 1, 1),
        ("o", 1, 1),
        (CHAR_PEGASUS, 1, 1),
    ],
]

STAGE3_FLOORS = len(STAGE3_ROSTER)

STAGE4_FLOOR_LAYOUT: list[tuple[int, int]] = [
    (1, 1),
    (0, 1),
    (0, 1),
    (0, 1),
    (0, 1),
]
# build() shuffles these counts across floors when no explicit layout is given.
STAGE4_FILLED_ROOM_COUNTS: tuple[int, ...] = (0, 1, 1, 2, 3)
STAGE4_STAIR_PAIRS_PER_TRANSITION = 2
STAGE4_FINAL_FLOOR_BARRIER_PERCENT = 10
STAGE4_ROSTER: list[list[tuple[str, int, int]]] = [
    [
        ("a", 20, 1),
        ("A", 1, 1),
        ("b", 8, 1),
        ("b", 2, 1),
        ("c", 1, 1),
        ("d", 4, 1),
        ("d", 2, 2),
        ("e", 1, 1),
        ("l", 1, 1),
        ("n", 1, 1),
        ("o", 1, 1),
        (CHAR_PEGASUS, 1, 1),
    ],
    [
        ("a", 16, 1),
        ("X", 1, 1),
        ("A", 1, 1),
        ("b", 3, 1),
        ("b", 3, 2),
        ("b", 1, 3),
        ("b", 2, 1),
        ("c", 1, 1),
        ("g", 2, 1),
        ("d", 5, 2),
        ("k", 2, 1),
        ("l", 1, 1),
        ("n", 1, 1),
        ("o", 1, 1),
        (CHAR_PEGASUS, 1, 1),
        ("V", 1, 1),
        ("E", 1, 1),
    ],
    [
        ("a", 12, 1),
        ("X", 1, 1),
        ("A", 1, 1),
        ("b", 5, 2),
        ("b", 1, 3),
        ("b", 2, 1),
        ("c", 1, 1),
        ("g", 2, 1),
        ("d", 3, 2),
        ("d", 2, 3),
        ("k", 3, 1),
        ("l", 1, 1),
        ("n", 1, 1),
        ("o", 1, 1),
        (CHAR_PEGASUS, 1, 1),
    ],
    [
        ("a", 8, 1),
        ("X", 1, 1),
        ("A", 1, 1),
        ("b", 4, 2),
        ("b", 4, 3),
        ("c", 1, 1),
        ("g", 2, 1),
        ("d", 5, 3),
        ("k", 3, 1),
        ("l", 1, 1),
        ("n", 1, 1),
        ("o", 1, 1),
        (CHAR_PEGASUS, 1, 1),
        ("w", 2, 1),
    ],
    [
        ("a", 4, 1),
        ("A", 1, 1),
        ("b", 8, 3),
        ("c", 1, 1),
        ("g", 2, 1),
        ("d", 4, 3),
        ("l", 1, 1),
        ("n", 1, 1),
        ("o", 1, 1),
        (CHAR_PEGASUS, 1, 1),
        ("F", 1, 2),
        ("MF'", 1, 1),
    ],
]

STAGE4_FLOORS = len(STAGE4_ROSTER)

# Stage 6 dungeon and monster-party settings.
STAGE6_FLOORS = 3
STAGE6_TURN_LIMIT = 2000
# Turns between the Dungeon Core's growth stages as it swells toward
# running wild at the turn limit (sprite GUI only).
STAGE6_CORE_GROWTH_TURNS = 500
STAGE6_EXTRA_CORRIDORS = 0
STAGE6_INITIAL_MONSTERS = 18
STAGE6_INITIAL_SPAWN_DRAWS = (40, 35, 31)
STAGE6_SPAWN_INTERVAL = 60
STAGE6_PARTY_SPAWN_PERCENT = 60
STAGE6_SPAWN_ATTEMPTS = 10
STAGE6_PARTY_SPAWN_ATTEMPTS = 5
STAGE6_MONSTER_PARTY_LIMIT = 8
STAGE6_BRIDGEHEAD_KNOWN_VORTEX_RATIO = 0.2
# Sword carriers stay scarce; deeper floors progress to rank 2 and 3.
STAGE6_EXTRA_BISON_RANKS = (1, None, None)
STAGE6_FIXED_MONSTERS = (
    (("A", 1, 2), ("B", 1, 4)),
    (("A", 1, 4), ("A", 2, 6), ("B", 1, 2), ("C", 1, 1), ("E", 1, 1), ("X", 1, 1), ("V", 1, 1)),
    (("A", 2, 3), ("B", 1, 1), ("C", 1, 1), ("E", 1, 1), ("X", 2, 1), ("V", 1, 1)),
)
# Stage 6 roster entries are (char, count, rank, spawn-weight multiplier).
STAGE6_ROSTER = (
    (
        ("a", 12, 1, 2), ("b", 6, 1, 2),
        ("c", 1, 1, 2), ("m", 1, 1, 1),
    ),
    (
        ("a", 1, 2, 2), ("b", 3, 2, 2),
        ("c", 1, 1, 2), ("f", 3, 1, 1), ("f", 3, 2, 1), ("w", 1, 1, 2),
        ("g", 2, 1, 1), ("k", 1, 1, 1), ("i", 1, 1, 1),
        ("m", 1, 1, 1),
    ),
    (
        ("b", 3, 2, 2),
        ("c", 1, 1, 1), ("f", 2, 2, 2), ("w", 3, 1, 2),
        ("g", 2, 1, 2), ("g", 1, 2, 2), ("k", 2, 1, 2),
        ("i", 2, 1, 2), ("m", 1, 1, 1),
    ),
)
STAGE6_BOSS_PARTY = (("F", 2), ("V", 1))
STAGE6_BOSS_ESCORTS = (("w", 1),)
_STAGE6_DEEP_SUPPORT_POOL = (
    ("a", 1), ("a", 1), ("e", 1), ("e", 1),
    ("b", 1), ("w", 2), ("k", 1),
)
STAGE6_BOSS_PARTY_ADDITIONS = (
    ("f", 2), ("d", 1), ("w", 1),
)
_STAGE6_FLOOR2_SUPPORT_POOL = (
    ("a", 1), ("a", 1), ("a", 1),
    ("b", 1), ("b", 1),
    ("e", 1), ("e", 1),
)
STAGE6_SUPPORT_POOLS = (
    (("a", 1),), _STAGE6_FLOOR2_SUPPORT_POOL
) + (
    _STAGE6_DEEP_SUPPORT_POOL,
)
STAGE6_HAZARD_COUNTS = ((0, 0), (0, 2), (0, 2))
STAGE6_FINAL_FLOOR_BARRIER_PERCENT = 7
STAGE6_BARRIER_VORTEX_RADIUS_MULTIPLIER = 1.5

# Elves placed by the multi-floor builder instead of the static floor rosters.
# Stage 7 trial map: stacked floors that share the row between them. A sword
# opens a cell of that row as a stair between the two floors.
STAGE7_FLOORS = 6
# Corridors added to the all-floor spanning tree to make loops.
STAGE7_EXTRA_CORRIDORS = 4
# The goal: collect this many Dungeon Core shards, each on a random floor.
STAGE7_CORE_SHARDS = 6
# Shards keep at least this many steps (|dx| + |dy|) from the bridgehead,
# and, preferably, from each other on the same floor.
STAGE7_SHARD_BRIDGEHEAD_DISTANCE = 20
STAGE7_SHARD_SPACING = 15
# A return to the bridgehead keeps the previous expedition trail unless the
# trip reached at least this many steps (|dx| + |dy|) from the bridgehead.
STAGE7_TRAIL_MIN_DISTANCE = 5
# Iris.v2's supplies, refilled whenever the player returns to the bridgehead.
STAGE7_IRIS_RATIONS = 5
STAGE7_IRIS_ESCAPES = 1
# Initial parties, as (char, rank) members stacked vertically. Every floor
# has the same monsters; floor 1 adds a few Amoebas. Stage 7 monsters never
# spawn or respawn after these.
_STAGE7_FLOOR_PARTIES: tuple[tuple[tuple[str, int], ...], ...] = (
    *((("a", 1), ("a", 1)),) * 4,
    (("A", 1),),
    (("B", 1),),
    *((("g", 1),),) * 2,
    *((("b", 1),),) * 4,
    *((("k", 1),),) * 2,
    *((("E", 1),),) * 2,
    *((("d", 1),),) * 4,
)
_STAGE7_FLOOR1_EXTRA_PARTIES: tuple[tuple[tuple[str, int], ...], ...] = (
    (("a", 1),),
) * 4
STAGE7_PARTIES: tuple[tuple[tuple[tuple[str, int], ...], ...], ...] = (
    _STAGE7_FLOOR_PARTIES + _STAGE7_FLOOR1_EXTRA_PARTIES,
    *(_STAGE7_FLOOR_PARTIES,) * (STAGE7_FLOORS - 1),
)
# One of each, shuffled per game and dealt in turn to floors 2 to 6, also
# shuffled (starting over once each has one), so floor 1 gets none.
STAGE7_SCATTERED_MONSTERS: tuple[tuple[str, int], ...] = (
    ("e", 1), ("f", 1), ("X", 1), ("i", 1), ("m", 1), ("V", 2),
)
# From floor 2 on, each lone monster becomes a pair of itself at this
# chance. Buffalo, Golem, and special-effect monsters never pair.
STAGE7_PAIR_PERCENT = 50
# These pair up diagonally instead: the second one stands on a free cell
# diagonal to the first, so the two are not a party.
STAGE7_DIAGONAL_PAIR_CHARS: tuple[str, ...] = ("k",)
STAGE7_MARKSMAN_EXTRA_THRESHOLD = 3
# Sword carriers (c) on every floor; a sword opens the walls between floors.
STAGE7_SWORD_CARRIERS_PER_FLOOR = 3
# Hurlhorns (h', rank 2 only) on every floor. Each prefers a spot where a
# vertical throw carries the player at least this many cells: more than a
# room's height, so the flight goes through a corridor into the next room.
STAGE7_HURLHORNS_PER_FLOOR = 3
STAGE7_HURLHORN_MIN_FLIGHT = 7

STAGE_RUNTIME_ELVES: dict[int, tuple[str, ...]] = {
    3: ("C", "I"),
    4: ("C", "I", "J", "K", "H", "S", "L"),
}

STAGE_BOSSES: dict[int, tuple[str, int]] = {
    3: ("W", 1),
    4: (CHAR_FIRE_DRAKE, 2),
    6: (CHAR_FIRE_DRAKE, 2),
}

# Display duration and untranslated text; empty stages have no opening message.
STAGE_START_MESSAGES: dict[int, tuple[int, str]] = {
    1: (-1, ""),
    2: (-1, ""),
    3: (5, "-- The King has ordered the Dread Wyrm (W) slain."),
    4: (5, "-- The King has ordered the Strong Fire Drake (F') slain."),
    5: (12, "-- Explore the training ground and claim the Fire Drake’s treasure."),
    6: (12, "-- To avert the Dungeon Core's rampage, the capital asks you to destroy it."),
    7: (12, "-- Survey a newly discovered dungeon. Recover all six Dungeon Core shards."),
    8: (12, "-- The device exploded and breached the walls! Meet the Mason and seal the openings."),
    9: (12, "-- The vanguard fell. Heal and recruit its Knights."),
}

