"""Shared text and glyph calculations used by both frontends."""

from math import floor
from typing import NamedTuple, Optional, Sequence

from . import defs as d


def iris_rations_left(player: d.Player) -> int:
    """Rations of Iris.v2 or Iris.v3, shown as dots beside the LP gauge."""
    return next((member.rations for member in player.members
                 if member.role in (d.MEMBER_IRIS_V2, d.MEMBER_IRIS_V3)), 0)


# Status line marks for the treasure chest and the Stage 6 Dungeon Core,
# written as they appear on the field.
TREASURE_MARK = "[T]"
CORE_MARK = f"[{d.CHAR_DUNGEON_CORE}]"


def build_strength_column(
    tribes: list[d.MonsterTribe],
    player_attack: float,
    max_rows: int,
) -> list[tuple[Optional[str], bool]]:
    """
    Lay out a stage's monster tribes and the player for the right-edge
    strength column, replacing the old ">X" beatable-monster indicator.

    Stronger tribes appear above the player and weaker tribes below, with a
    blank row on each side of the player. Shift the player when needed to use
    available rows, keeping the closest strengths when the list overflows.

    Returns exactly `max_rows` (char, is_player) pairs, char is None for a
    blank row.
    """
    stronger = sorted(
        (t for t in tribes if t.level > player_attack),
        key=lambda t: t.level,
        reverse=True,
    )
    weaker = sorted(
        (t for t in tribes if t.level <= player_attack),
        key=lambda t: t.level,
        reverse=True,
    )

    if max_rows <= 0:
        return []
    if max_rows < 3:
        return [("@", True)] + [(None, False)] * (max_rows - 1)
    entries = ([(t.char, False) for t in stronger]
               + [(None, False), ("@", True), (None, False)]
               + [(t.char, False) for t in weaker])
    player_index = len(stronger) + 1
    if len(entries) > max_rows:
        start = max(0, min(player_index - max_rows // 2, len(entries) - max_rows))
        return entries[start:start + max_rows]
    spare = max_rows - len(entries)
    before = spare if len(stronger) > len(weaker) else 0 if len(weaker) > len(stronger) else spare // 2
    return [(None, False)] * before + entries + [(None, False)] * (spare - before)


def strength_label_known(label: str, known_types: set[str]) -> bool:
    base, mark = label[0], label[1:]
    return base + {"'": "2", '"': "3"}.get(mark, "") in known_types


def level_item_labels(player: d.Player) -> tuple[str, str]:
    """Level and item fragments shared by both status bars.

    The Collector's x1.2 and Javelin Elf's x1.25 bonuses apply in every stage.
    x1.2 is omitted while a sword already replaces the base multiplier.
    """
    has_k = bool(player.elf_stage_flags & d.ELF_STAGE_K_FLAG)
    has_j = d._javelin_follower_active(player)
    item = player.item
    level_value = floor(player.level)
    if item == d.ITEM_SWORD_X1_5:
        level = f"LVL: {level_value} x1.5"
        item_str = "c+"
    elif item == d.ITEM_SWORD_CURSED:
        level = f"LVL: {level_value} x3"
        item_str = "C+"
    elif item == d.ITEM_POISONED:
        level = f"LVL: {level_value} /3"
        item_str = "d-"
    elif item == d.ITEM_SPORES:
        level = f"LVL: {level_value}"
        item_str = f"+{item}({player.item_taken_from})"
    else:
        level = f"LVL: {level_value}"
        item_str = ""
    if has_k:
        level += " x1.2"
    if has_j:
        level += " x1.25"
    return level, item_str


def status_prefix(
    player: d.Player,
    stage_num: int,
    turn: int,
    game_start_turn: Optional[int] = None,
) -> str:
    """Text to the left of the LP readout, including the trailing spaces."""
    level_str, item_str = level_item_labels(player)
    text = ""
    if stage_num != 0:
        text += f"ST: {stage_num}  "
    if stage_num == 6 and not player.dungeon_core_destroyed:
        text += f"TURN: {turn}/{d.STAGE6_TURN_LIMIT}  "
    elif game_start_turn is None:
        text += f"TURN: {turn}  "
    else:
        text += f"TURN: {game_start_turn} (OP: {turn})  "
    if player.core_shards_needed:
        text += core_shard_label(player) + "  "
    text += level_str + "  "
    text += item_str + "  "
    knight = next(
        (member for member in player.members if member.role == d.MEMBER_KNIGHT), None
    )
    if knight is not None and stage_num != 9:
        text += f"K: {floor(knight.level)}  "
    if player.rescue_stage or stage_num == 9:
        text += f"ATK: {floor(d.current_player_attack(player))}  "
    if stage_num == 9:
        text += f"K: {stage9_knights(player)}/{d.STAGE9_TOTAL_KNIGHTS}  "
    return text


def stage9_knights(player: d.Player) -> int:
    return sum(member.role == d.MEMBER_KNIGHT for member in player.members)


def stage_target_floors(floors, player: d.Player, stage_num: int) -> dict[str, int]:
    """Floors (from 1) of the stage boss, the Dungeon Core and the treasure
    chest, for those the status line shows a floor for: the boss once
    identified and on an explored cell, the core once it has appeared and
    the chest once unlocked. Keys are "boss", "core" and "treasure"."""
    boss = d.STAGE_BOSSES.get(stage_num)
    found: dict[str, int] = {}
    for index, floor_data in enumerate(floors):
        for entity in floor_data.entities:
            if isinstance(entity, d.Treasure):
                if entity.unlocked:
                    found["treasure"] = index + 1
            elif not isinstance(entity, d.Monster):
                continue
            elif entity.tribe.char == d.CHAR_DUNGEON_CORE:
                if entity.active:
                    found["core"] = index + 1
            elif (
                entity.boss_id is not None
                and (entity.tribe.char, entity.empowered) == boss
                and d.monster_type_key(entity) in player.known_monsters
                and floor_data.seen[entity.y][entity.x]
            ):
                found["boss"] = index + 1
    return found


def _target_marks(
    player: d.Player, stage_num: int, target_floors: Optional[dict[str, int]],
    core: bool = False,
) -> list[tuple[str, bool]]:
    """The boss, (with `core`) Dungeon Core and treasure chest marks: each
    followed by its floor once known (see stage_target_floors), and achieved
    once defeated, destroyed or taken."""
    floors = target_floors or {}

    def mark(label, key, done):
        floor = floors.get(key)
        return (label + ("" if floor is None else str(floor)), done)

    marks = [mark(d.stage_boss_label(stage_num), "boss", player.boss_defeated)]
    if core:
        marks.append(mark(CORE_MARK, "core", player.dungeon_core_destroyed))
    marks.append(mark(TREASURE_MARK, "treasure", player.treasure_collected))
    return marks


def elf_stage_progress_marks(
    player: d.Player, stage_num: int,
    target_floors: Optional[dict[str, int]] = None,
) -> list[tuple[str, bool]]:
    """Elf, boss and treasure marks for the multi-floor stage status line.

    Each entry is (label, achieved). The Isolated Elf flag reveals all elf
    floors; otherwise, identifying an elf reveals that elf's floor. If L is
    present, its floor is shown as ``?`` after the player has met L. The
    boss and treasure follow _target_marks.
    """
    show_floors = bool(player.elf_stage_flags & d.ELF_STAGE_I_FLAG)
    marks: list[tuple[str, bool]] = []
    stage_roster = d.STAGE3_ROSTER if stage_num == 3 else d.STAGE4_ROSTER
    roster_elves = {
        char
        for floor in stage_roster
        for roster_char, _, empowered in floor
        for char, _, _, _ in [d.decode_stage_roster_entry(roster_char, empowered)]
        if char in d.CHAR_TO_MONSTER_TRIBE
        and d.CHAR_TO_MONSTER_TRIBE[char].is_elf
    }
    # These elves are added by the floor builder rather than the static roster.
    roster_elves.update(d.STAGE_RUNTIME_ELVES.get(stage_num, ()))
    progress = [
        entry for entry in d.ELF_STAGE_PROGRESS if entry[0] in roster_elves
    ]
    if "L" in player.elf_stage_floors or player.elf_stage_flags & d.ELF_STAGE_L_FLAG:
        progress = [
            *[entry for entry in progress if entry[0] in {"C", "I", "J", "K"}],
            ("L", d.ELF_STAGE_L_FLAG),
            *[entry for entry in progress if entry[0] not in {"C", "I", "J", "K"}],
        ]
    for label, bit in progress:
        text = label
        if label == "C" and player.known_c_floors:
            text += "".join(str(floor) for floor in sorted(player.known_c_floors))
        elif label == "L" and player.elf_stage_flags & d.ELF_STAGE_L_FLAG:
            text += "?"
        elif (
            show_floors or label in player.known_elf_floors
        ) and label in player.elf_stage_floors:
            text += str(player.elf_stage_floors[label])
        marks.append((text, bool(player.elf_stage_flags & bit)))
    marks.extend(_target_marks(player, stage_num, target_floors))
    return marks


def stage6_progress_marks(
    player: d.Player, target_floors: Optional[dict[str, int]] = None,
) -> list[tuple[str, bool]]:
    """Stage 6 status line marks as (label, achieved): the members, then the
    boss, the Dungeon Core and the treasure chest (see _target_marks)."""
    return [*stage5_member_progress_marks(player),
            *_target_marks(player, 6, target_floors, core=True)]


def core_shard_label(player: d.Player) -> str:
    """The total number of Stage 7 shards collected."""
    return f"(*): {player.core_shards}/{player.core_shards_needed}"


def expedition_shard_label(player: d.Player, stage_num: int) -> str:
    """Shards collected since Iris.v2's last emergency return."""
    if stage_num == 7 and player.core_shards_since_escape:
        count = player.core_shards_since_escape
        return "[(*)]" if count == 1 else f"[(*)x{count}]"
    return ""


def stage5_member_progress_marks(
    player: d.Player,
) -> list[tuple[str, bool]]:
    """Return member labels and whether each is in the party.

    A label is the member's glyph followed by ``@`` while it is in the party,
    the floor it waits on while that is known, ``?`` once it has moved to an
    unknown floor since it was seen, or ``-`` once it has left.
    """
    roles = sorted(d.RECRUITABLE_MEMBER_ROLES, key=d.MEMBER_GLYPHS.__getitem__)
    marks = []
    current_roles = {member.role for member in player.members}
    for role in roles:
        if role in (d.MEMBER_YAWNING_CAT, d.MEMBER_FAIRY_SEER, d.MEMBER_IRIS) and not getattr(player, "stage6_candidates", False):
            continue
        label = d.MEMBER_GLYPHS[role]
        if role == d.MEMBER_IRIS and role in player.seen_members:
            iris = next((member for member in player.members if member.role == role), player.iris)
            if iris is not None:
                label += "+" if iris.has_ration else "-"
        departed = (not getattr(player, "stage6_candidates", False)
                    and role in player.joined_members and role not in current_roles)
        if departed:
            label += "-"
        elif role in current_roles:
            label += "@"
        else:
            known_floor = player.known_member_floors.get(role)
            if known_floor is not None:
                label += str(known_floor)
            elif role in player.seen_members:
                # Seen before, but it has since moved to an unknown floor.
                label += "?"
        marks.append((label, role in current_roles and not departed))
    return marks


class FieldGlyph(NamedTuple):
    """One character to draw on the field.

    ``tone`` is a semantic name (``yellow``, ``blue``, ``red``, ``fairy``,
    ``default``, ``black``, ``magenta``, ``stair``). Each frontend maps it.
    ``fairy`` is green in the GUI and the terminal's default color;
    ``stair`` follows the stair glyph style in each frontend.
    """

    x: int
    y: int
    char: str
    tone: str
    bold: bool = False
    dim: bool = False
    member_role: Optional[str] = None


def member_glyphs(player: d.Player) -> list[FieldGlyph]:
    return [
        FieldGlyph(member.x, member.y,
                   "J" if member.role == d.MEMBER_JAVELIN_ELF else d.MEMBER_GLYPHS[member.role],
                   "member", member_role=member.role)
        for member in reversed(player.members)
        if (member.x, member.y) != (player.x, player.y)
        and 0 <= member.x < d.FIELD_WIDTH and 0 <= member.y < d.FIELD_HEIGHT
    ]


def _stage9_party_positions(player: d.Player) -> list[d.Point]:
    """The distinct cells of the Stage 9 party following the player."""
    return list(dict.fromkeys(
        (member.x, member.y) for member in player.members
        if (member.x, member.y) != (player.x, player.y)
        and 0 <= member.x < d.FIELD_WIDTH and 0 <= member.y < d.FIELD_HEIGHT
    ))


def stage9_party_members(player: d.Player) -> list[FieldGlyph]:
    """The Stage 9 party as the GUI draws it: Iris.v3, one Knight for all
    the Knights and the Mason, on the first cells the party follows on, like
    the terminal's label (the GUI shows the Knights' count apart)."""
    roles = [role for role in (d.MEMBER_IRIS_V3, d.MEMBER_KNIGHT, d.MEMBER_MASON)
             if d.has_member(player, role)]
    return [
        FieldGlyph(x, y, d.MEMBER_GLYPHS[role], "member", member_role=role)
        for (x, y), role in zip(_stage9_party_positions(player), roles)
    ]


def stage9_party_glyphs(player: d.Player) -> list[FieldGlyph]:
    knights = stage9_knights(player)
    label = "I" if d.has_member(player, d.MEMBER_IRIS_V3) else ""
    if knights:
        label += "K"
    if knights >= 2:
        label += str(knights)
    if d.has_member(player, d.MEMBER_MASON):
        label += d.MEMBER_GLYPHS[d.MEMBER_MASON]
    positions = _stage9_party_positions(player)
    if knights >= 2 and len(positions) < len(label):
        label = label.replace(str(knights), "", 1)
    return [
        FieldGlyph(x, y, glyph, "member")
        for (x, y), glyph in zip(positions, label)
    ]


def player_wall_break_glyph(player: d.Player) -> Optional[FieldGlyph]:
    if (
        player.x <= 0
        or player.item not in (d.ITEM_SWORD_X1_5, d.ITEM_SWORD_CURSED)
        or player.item_uses <= 0
    ):
        return None
    return FieldGlyph(player.x - 1, player.y, "\\", "default", bold=True)


def lp_gauge_tone(player: d.Player) -> Optional[str]:
    """LP gauge fill: blue above the maximum, red when low unless Iris
    still has rations to hand over, else the default white."""
    if player.lp > d.player_lp_max(player):
        return "blue"
    if player.lp <= d.LP_LOW_THRESHOLD and not iris_rations_left(player):
        return "red"
    return None


def player_appearance(player: d.Player) -> tuple[str, Optional[str]]:
    """Foreground and background tones for '@'.

    Low LP is a red background and warning-level LP is yellow, unless Iris
    still has rations to hand over. Poison is magenta text unless the
    background calls for black text for contrast.
    """
    fed = iris_rations_left(player) > 0
    low = not fed and player.lp <= d.LP_LOW_THRESHOLD
    warning = not fed and player.lp <= d.LP_WARNING_THRESHOLD
    poisoned = player.item == d.ITEM_POISONED
    background = "red" if low else "yellow" if warning else None
    if background == "yellow" or (background == "red" and poisoned):
        foreground = "black"
    elif poisoned:
        foreground = "magenta"
    else:
        foreground = "default"
    return foreground, background


def entities_for_drawing(entities: list[d.Entity]) -> list[d.Entity]:
    """Draw only the first waiting member at each position, matching contact order."""
    seen_members: set[d.Point] = set()
    result = []
    for entity in entities:
        if isinstance(entity, d.PartyMember):
            position = (entity.x, entity.y)
            if position in seen_members:
                continue
            seen_members.add(position)
        result.append(entity)
    return result


def treasure_glyphs(entity: d.Entity, tone: str, *, bold: bool = False,
                    dim: bool = False) -> list[FieldGlyph]:
    """Draw treasure and disguised mimics with the same appearance."""
    return [
        FieldGlyph(entity.x, entity.y, d.CHAR_TREASURE, tone, bold=bold, dim=dim),
        FieldGlyph(entity.x - 1, entity.y, "[", tone, bold=bold, dim=dim),
        FieldGlyph(entity.x + 1, entity.y, "]", tone, bold=bold, dim=dim),
    ]


def core_shard_glyphs(entity: d.Entity) -> list[FieldGlyph]:
    """A Dungeon Core shard, provisionally drawn as "(*)"."""
    return [
        FieldGlyph(entity.x - 1, entity.y, "(", "yellow", bold=True),
        FieldGlyph(entity.x, entity.y, d.CHAR_DUNGEON_CORE, "yellow", bold=True),
        FieldGlyph(entity.x + 1, entity.y, ")", "yellow", bold=True),
    ]


def is_side_glyph(entity: d.Entity, glyph: FieldGlyph) -> bool:
    """A bracket drawn beside a treasure, core or shard, not on it."""
    return glyph.char in ("[", "]", "(", ")") and glyph.x != entity.x


def core_bracket_is_clear(glyph: FieldGlyph, field: Sequence[Sequence[str]],
                          occupied: set[d.Point], decor: Optional[Sequence[Sequence[str]]] = None) -> bool:
    """Leave other map contents visible underneath a core's side glyphs."""
    x, y = glyph.x, glyph.y
    return (0 <= y < len(field) and 0 <= x < len(field[y])
            and field[y][x] == d.CHAR_FLOOR and (x, y) not in occupied
            and not (decor and y < len(decor) and x < len(decor[y]) and decor[y][x]))


def preview_entity_glyphs(
    entity: d.Entity,
    reveal_disguises: bool = False,
    known_types: Optional[set[str]] = None,
) -> list[FieldGlyph]:
    """Dim glyphs for an entity when the whole map is revealed."""
    known_types = known_types or set()
    if isinstance(entity, d.CoreShard):
        return core_shard_glyphs(entity)
    if isinstance(entity, d.PartyMember):
        return [FieldGlyph(
            entity.x, entity.y, d.MEMBER_GLYPHS[entity.role], "member_waiting", bold=True,
            member_role=entity.role,
        )]
    if isinstance(entity, d.Collapse):
        return [FieldGlyph(entity.x, entity.y, "?", "yellow", bold=True)]
    if (
        isinstance(entity, d.Monster)
        and not entity.active
        and not (entity.tribe.char == "M" and not entity.met and reveal_disguises)
    ):
        return []
    char = None
    if isinstance(entity, d.Monster):
        char = entity.tribe.char
        if char == d.CHAR_DUNGEON_CORE and entity.active:
            return [
                FieldGlyph(entity.x - 1, entity.y, "[", "yellow", bold=True),
                FieldGlyph(entity.x, entity.y, char, "yellow", bold=True),
                FieldGlyph(entity.x + 1, entity.y, "]", "yellow", bold=True),
            ]
        if (
            char == "M"
            and d.monster_type_key(entity) not in known_types
            and not reveal_disguises
        ):
            char = d.CHAR_TREASURE
    elif isinstance(entity, d.Fairy):
        char = entity.tribe.char
    elif isinstance(entity, d.Treasure):
        char = d.CHAR_TREASURE
    if char is None:
        return []
    known = False
    if isinstance(entity, d.Monster) and entity.tribe.passive:
        known = entity.revealed or d.monster_type_key(entity) in known_types
    tone = "red" if known else "default"
    if char == d.CHAR_TREASURE:
        return treasure_glyphs(entity, tone, dim=tone == "default")
    glyphs = [
        FieldGlyph(
            entity.x,
            entity.y,
            char,
            tone,
            bold=tone == "stair",
            dim=tone == "default",
        )
    ]
    if isinstance(entity, d.Monster) and entity.empowered > 1:
        marker = "'" if entity.empowered == 2 else '"'
        glyphs.append(FieldGlyph(entity.x + 1, entity.y, marker, "default", dim=True))
    return glyphs


# Stages where monsters fight as parties, so they are colored by the party's
# strength (Stage 9's parties are of one species only).
PARTY_STAGES = (5, 6, 7, 9)


def stage_party_tones(
    entities: list[d.Entity], known_types: set[str], player_attack: float, stage_num: int,
) -> Optional[dict[d.Monster, str]]:
    """The party tones of a stage's floor, as every frontend colors them;
    None where monsters fight alone."""
    if stage_num not in PARTY_STAGES:
        return None
    return monster_party_tones(entities, known_types, player_attack,
                               stage9_parties=stage_num == 9)


def monster_party_tones(
    entities: list[d.Entity], known_types: set[str], player_attack: float,
    *, stage9_parties: bool = False,
) -> dict[d.Monster, str]:
    """Calculate each party's display tone once per rendered floor."""
    from .stage56 import monster_party_entities, monster_positions

    positions = monster_positions(entities)
    tones: dict[d.Monster, str] = {}
    for entity in positions.values():
        if entity in tones:
            continue
        party = monster_party_entities(
            entities, entity, positions=positions, stage9_parties=stage9_parties,
        )
        known = all(d.monster_type_key(member) in known_types for member in party)
        tone = (
            "yellow" if not known else
            "blue" if sum(d.monster_level(member) for member in party) <= player_attack
            else "red"
        )
        for member in party:
            tones[member] = tone
    return tones


def revealed_entity_glyphs(
    entity: d.Entity,
    known_types: set[str],
    show_entities: bool,
    player_attack: float,
    dim_types: Optional[set[str]],
    reveal_disguises: bool = False,
    debug_show_entities: bool = False,
    party_entities: Optional[list[d.Entity]] = None,
    party_tones: Optional[dict[d.Monster, str]] = None,
) -> list[FieldGlyph]:
    """Glyphs for an entity inside the explored map.

    Empty when the entity stays hidden (an unknown monster while the whole
    map is already shown, or a treasure that is still locked).
    Party inputs enable group strength coloring; otherwise use individual strength.
    """
    if isinstance(entity, d.CoreShard):
        return core_shard_glyphs(entity)
    if isinstance(entity, d.PartyMember):
        return [FieldGlyph(
            entity.x, entity.y, d.MEMBER_GLYPHS[entity.role], "member_waiting", bold=True,
            member_role=entity.role,
        )]
    if isinstance(entity, d.Collapse):
        return [FieldGlyph(entity.x, entity.y, "?", "yellow", bold=True)]
    if isinstance(entity, d.Fairy):
        char = entity.tribe.char
        known = entity.revealed
        if not known and not show_entities:
            char = "!"
        tone = "default" if debug_show_entities and not known else "fairy"
        return [FieldGlyph(entity.x, entity.y, char, tone, bold=True)]
    if isinstance(entity, d.Monster):
        char = entity.tribe.char
        if not entity.active:
            return []
        if char == d.CHAR_DUNGEON_CORE:
            return [
                FieldGlyph(entity.x - 1, entity.y, "[", "yellow", bold=True),
                FieldGlyph(entity.x, entity.y, char, "yellow", bold=True),
                FieldGlyph(entity.x + 1, entity.y, "]", "yellow", bold=True),
            ]
        if entity.tribe.passive:
            known = entity.revealed or d.monster_type_key(entity) in known_types
        elif entity.tribe.is_elf:
            known = entity.revealed
        else:
            known = d.monster_type_key(entity) in known_types
        if char == "M" and not known and not reveal_disguises:
            return treasure_glyphs(entity, "yellow", bold=True)
        if char != "M" and not known:
            if show_entities:
                return []
            if entity.tribe.is_elf:
                return [
                    FieldGlyph(
                        entity.x,
                        entity.y,
                        "&",
                        "default",
                        bold=not entity.met,
                    )
                ]
            return [FieldGlyph(entity.x, entity.y, "?", "yellow", bold=True)]
        if entity.tribe.is_elf:
            tone = "default"
        elif entity.tribe.passive:
            tone = "red"
        elif party_tones is not None and entity in party_tones:
            tone = party_tones[entity]
        else:
            party = [entity]
            if party_entities is not None:
                from .stage56 import monster_party_entities

                party = monster_party_entities(party_entities, entity)
            party_known = all(
                d.monster_type_key(member) in known_types for member in party
            )
            if not party_known:
                tone = "yellow"
            else:
                party_strength = sum(d.monster_level(member) for member in party)
                tone = "blue" if party_strength <= player_attack else "red"
        dim = (
            False
            if entity.tribe.is_elf or entity.tribe.passive
            else (entity.met if char == "M" else bool(dim_types and char in dim_types))
        )
        glyphs = [
            FieldGlyph(
                entity.x,
                entity.y,
                char,
                tone,
                bold=not (entity.tribe.is_elf and entity.met),
                dim=dim,
            )
        ]
        if entity.empowered > 1:
            marker = "'" if entity.empowered == 2 else '"'
            glyphs.append(
                FieldGlyph(entity.x + 1, entity.y, marker, tone, bold=True, dim=dim)
            )
        return glyphs
    if isinstance(entity, d.Treasure):
        if entity.unlocked:
            return treasure_glyphs(entity, "yellow", bold=True)
    return []


def mouse_path_obstacle(
    entity: d.Entity,
    seen: bool,
    known_types: set[str],
    show_all: bool,
    reveal_disguises: bool,
) -> bool:
    """Check whether the map shows an obstacle at the entity's own cell."""
    if show_all and preview_entity_glyphs(entity, reveal_disguises, known_types):
        return True
    # Strength coloring does not affect whether a glyph is drawn.
    return bool(seen and revealed_entity_glyphs(
        entity, known_types, show_all, 0, None, reveal_disguises=reveal_disguises,
    ))


def choice_options(yes: bool) -> list[tuple[str, bool]]:
    from .i18n import t as tr
    return [
        (f"{'>' if yes else ' '} {tr('Yes (y)')}", yes),
        (f"{' ' if yes else '>'} {tr('No (n)')}", not yes),
    ]


def choice_labels(yes: bool) -> str:
    return "    ".join(text for text, _ in choice_options(yes))


def wrap_prompt(text, measure, width):
    """Wrap Latin words and Japanese text using the frontend's text width."""
    lines = [""]
    for char in text:
        if lines[-1] and measure(lines[-1] + char) > width:
            split = lines[-1].rfind(" ")
            if split > 0:
                tail = lines[-1][split + 1:]
                lines[-1] = lines[-1][:split]
                lines.append(tail + char)
            else:
                lines.append(char)
        else:
            lines[-1] += char
    return [line.strip() for line in lines]
