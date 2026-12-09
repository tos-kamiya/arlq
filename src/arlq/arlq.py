import argparse
import math
import sys
from dataclasses import dataclass, replace
from importlib import import_module
from pathlib import Path
from typing import Callable, Container, Optional

from appdirs import user_cache_dir

from . import defs as d
from .__about__ import __version__
from .game_events import WallEvent
from .i18n import PrioritizedMessage
from .settings import FIELD_OF_VIEW_CHOICES, torch_radius_for_field_of_view
from .trace import (
    TraceRecorder,
)
from .utils import rand

MESSAGE_TICKS = 8
GAME_ENGINE_MODULE = "game_engine"
PLAYER_PASSABLE_CELLS = (
    d.CHAR_FLOOR,
    d.CHAR_BRIDGEHEAD,
    *d.HIDDEN_STAIRS_CHARS,
    d.CHAR_CALTROP,
    d.CHAR_COLLAPSE,
    *d.STAIR_CHARS,
    d.CHAR_BARRIER,
    d.CHAR_D_GATE,
)


@dataclass(frozen=True)
class GameConfig:
    torch_radius: int = d.TORCH_RADIUS
    corridor_h_width: int = d.CORRIDOR_H_WIDTH
    corridor_v_width: int = d.CORRIDOR_V_WIDTH
    include_iris: bool = True


def game_config_from_args(args) -> GameConfig:
    torch_adjustment = 1 if args.large_torch else -1 if args.small_torch else 0
    corridor_adjustment = 1 if args.narrower_corridors else 0
    return GameConfig(
        torch_radius=d.TORCH_RADIUS + torch_adjustment,
        corridor_h_width=d.CORRIDOR_H_WIDTH - corridor_adjustment,
        corridor_v_width=d.CORRIDOR_V_WIDTH - corridor_adjustment,
    )


def parse_replay_interval(value: str) -> float:
    """Parse a nonnegative terminal replay delay in seconds."""
    try:
        parsed_interval = float(value)
    except (ValueError, TypeError):
        raise argparse.ArgumentTypeError("must be a number of seconds") from None
    if not math.isfinite(parsed_interval) or parsed_interval < 0:
        raise argparse.ArgumentTypeError("must be a finite, nonnegative number")
    return parsed_interval


def tick_message(message: tuple[int, str]) -> tuple[int, str]:
    ticks, text = message
    if ticks < 0:
        return message
    ticks -= 1
    if ticks < 0:
        return (-1, "")
    return (ticks, text)


def prefer_event_message(
    current: Optional[str], candidate: Optional[str]
) -> Optional[str]:
    """Keep the more important event message when several occur in one turn."""
    if candidate is None:
        return current
    if current is None:
        return candidate

    current_importance = current.importance if isinstance(current, PrioritizedMessage) else 0
    candidate_importance = candidate.importance if isinstance(candidate, PrioritizedMessage) else 0
    return candidate if candidate_importance >= current_importance else current


def generate_maze(
    width: int, height: int, excluded_tile: Optional[d.Point] = None
) -> tuple[list[d.Edge], d.Point, d.Point]:
    # Returns a list of neighboring points given a point p
    def neighbor_points(p):
        x, y = p
        return [(x, y - 1), (x, y + 1), (x - 1, y), (x + 1, y)]

    # Returns True if the given point p is within the bounds of the maze
    def is_within_bounds(p):
        return 0 <= p[0] < width and 0 <= p[1] < height

    # Initialize the maze generation process
    unconnected_point_set = set((x, y) for y in range(height) for x in range(width))
    if excluded_tile is not None:
        unconnected_point_set.remove(excluded_tile)
    tile_count = len(unconnected_point_set)
    connecting_points = []
    done_points: list[d.Point] = []
    edges = []

    # Choose a random starting point
    unconnected_nps = sorted(unconnected_point_set)
    first_point = cur_p = rand.choice(unconnected_nps)
    last_point = rand.choice(unconnected_nps)  # dummy
    unconnected_point_set.remove(cur_p)
    connecting_points.append(cur_p)

    # Keep generating until all points have been connected
    while len(done_points) < tile_count:
        # Choose a random connecting point
        i = rand.randrange(len(connecting_points))
        cur_p = connecting_points[i]

        # Find neighboring points that haven't been connected yet
        nps = neighbor_points(cur_p)
        unconnected_nps = [
            np for np in nps if is_within_bounds(np) and np in unconnected_point_set
        ]

        # If there are no unconnected neighboring points, remove this point from the connecting points list
        if not unconnected_nps:
            done_points.append(cur_p)
            del connecting_points[i]
            continue

        # Choose a random unconnected neighboring point and connect it
        last_point = selected_np = rand.choice(unconnected_nps)
        unconnected_point_set.remove(selected_np)
        connecting_points.append(selected_np)

        # Add the edge between the current point and the selected neighboring point to the list of edges
        edges.append((cur_p, selected_np))

    # Return the list of edges that connect all points in the maze
    return edges, first_point, last_point


def place_to_tile(x: int, y: int) -> d.Point:
    return (x - d.FIELD_X_MARGIN - 1) // (d.TILE_WIDTH + 1), (y - 1) // (d.TILE_HEIGHT)


def find_random_place(
    entities: list[d.Entity],
    field: list[list[str]],
    distance: int = 1,
    *,
    far_from: Optional[d.Point] = None,
    min_manhattan_distance: int = 25,
    far_attempts: int = 10,
    avoid: Optional[Callable[[d.Point], bool]] = None,
) -> d.Point:
    places = [(e.x, e.y) for e in entities]

    def is_valid(x: int, y: int) -> bool:
        point = (x, y)
        return (
            all(c == d.CHAR_FLOOR for c in field[y][x - 1 : x + 2])
            and not any(
                abs(p[0] - x) <= distance and abs(p[1] - y) <= distance for p in places
            )
            and not (avoid is not None and avoid(point))
        )

    if far_from is not None:
        for _ in range(far_attempts):
            x = rand.randrange(d.FIELD_WIDTH - 2) + 1
            y = rand.randrange(d.FIELD_HEIGHT - 2) + 1
            manhattan_distance = abs(x - far_from[0]) + abs(y - far_from[1])
            if is_valid(x, y) and manhattan_distance >= min_manhattan_distance:
                return x, y

    while True:
        x = rand.randrange(d.FIELD_WIDTH - 2) + 1
        y = rand.randrange(d.FIELD_HEIGHT - 2) + 1
        if is_valid(x, y):
            return x, y


def find_marksman_place(
    entities: list[d.Entity],
    field: list[list[str]],
    distance: int = 2,
    *,
    avoid: Optional[Callable[[d.Point], bool]] = None,
) -> d.Point:
    """Choose the best firing position among up to three valid spawn cells."""
    occupied = [(entity.x, entity.y) for entity in entities]
    valid_points = [
        (x, y)
        for y in range(1, len(field) - 1)
        for x in range(1, len(field[0]) - 1)
        if all(cell == d.CHAR_FLOOR for cell in field[y][x - 1 : x + 2])
        and not any(
            abs(px - x) <= distance and abs(py - y) <= distance
            for px, py in occupied
        )
        and not (avoid is not None and avoid((x, y)))
    ]
    if not valid_points:
        return find_random_place(entities, field, distance=distance, avoid=avoid)

    candidates = []
    for _ in range(min(3, len(valid_points))):
        candidates.append(valid_points.pop(rand.randrange(len(valid_points))))
    return max(
        candidates,
        key=lambda point: _marksman_sight_score(entities, field, point),
    )


def _marksman_sight_score(
    entities: list[d.Entity], field: list[list[str]], point: d.Point
) -> int:
    """Count cells a marksman at point could target along clear cardinal rays."""
    blocked_entities = {
        (entity.x, entity.y)
        for entity in entities
        if isinstance(entity, (d.Fairy, d.Treasure))
    }
    score = 0
    for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        x, y = point
        distance = 0
        while True:
            x += dx
            y += dy
            distance += 1
            if not (0 <= y < len(field) and 0 <= x < len(field[0])):
                break
            if field[y][x] in (*d.WALL_CHARS, *d.STAIR_CHARS):
                break
            if (x, y) in blocked_entities:
                break
            if distance > 1:
                score += 1
    return score


def spawn_at(
    entities: list[d.Entity],
    x: int,
    y: int,
    tribe: d.Tribe,
    empowered: int = 1,
    origin_floor: Optional[int] = None,
) -> d.Entity:
    entity: d.Entity
    if isinstance(tribe, d.ElfTribe):
        entity = d.Elf(x, y, tribe)
    elif isinstance(tribe, d.MonsterTribe):
        entity = d.Monster(x, y, tribe, empowered=empowered)
    else:
        assert isinstance(tribe, d.FairyTribe)
        entity = d.Fairy(x, y, tribe, origin_floor=origin_floor)
    entities.append(entity)
    return entity


def spawn_entities(
    entities: list[d.Entity],
    field: list[list[str]],
    spawn_configs: list[d.SpawnConfig],
) -> None:
    """Spawn monsters and fairies from the stage's spawn configurations.

    A float population is the probability of spawning one entity.
    """
    for config in spawn_configs:
        population = config.population
        if isinstance(population, float):
            population = 1 if rand.randrange(100) / 100 < population else 0
        for _ in range(population):
            if config.tribe.char == "k":
                x, y = find_marksman_place(entities, field, distance=2)
            else:
                x, y = find_random_place(entities, field, distance=2)
            spawn_at(entities, x, y, config.tribe, empowered=config.empowered)


def create_field(
    corridor_h_width: int,
    corridor_v_width: int,
    wall_char: str,
    excluded_tile: Optional[d.Point] = None,
    margin_x: int = 0,
    tile_columns: Optional[int] = None,
    tile_width: int = d.TILE_WIDTH,
) -> tuple[list[list[str]], d.Point, d.Point]:
    def find_empty_cell(
        field: list[list[str]], left_top: d.Point, right_bottom: d.Point
    ) -> d.Point:
        assert left_top[0] < right_bottom[0]
        assert left_top[1] < right_bottom[1]

        while True:
            x = rand.randrange(right_bottom[0] - left_top[0]) + left_top[0]
            y = rand.randrange(right_bottom[1] - left_top[1]) + left_top[1]
            if field[y][x] == d.CHAR_FLOOR:
                return x, y

    # margin_x keeps the existing symmetric crop; tile_columns allows callers
    # to choose an exact active maze width within the fixed-size field.
    tile_num_x = d.TILE_NUM_X - 2 * margin_x
    tile_offset_x = margin_x
    if tile_columns is not None:
        if not 1 <= tile_columns <= d.TILE_NUM_X:
            raise ValueError("tile_columns must fit within the field")
        tile_num_x = tile_columns
        tile_offset_x = (d.TILE_NUM_X - tile_num_x) // 2

    field: list[list[str]] = [
        [d.CHAR_FLOOR for _ in range(d.FIELD_WIDTH)] for _ in range(d.FIELD_HEIGHT)
    ]

    # Create walls
    for ty in range(d.TILE_NUM_Y + 1):
        y = ty * (d.TILE_HEIGHT + 1)
        for x in range(0, d.FIELD_WIDTH):
            field[y][x] = wall_char
    for tx in range(d.TILE_NUM_X + 1):
        x = d.FIELD_X_MARGIN + tx * (tile_width + 1)
        for y in range(0, d.FIELD_HEIGHT):
            field[y][x] = wall_char
    for ty in range(d.TILE_NUM_Y + 1):
        y = ty * (d.TILE_HEIGHT + 1)
        for tx in range(d.TILE_NUM_X + 1):
            x = d.FIELD_X_MARGIN + tx * (tile_width + 1)
            field[y][x] = wall_char

    c = rand.randrange(17)
    for ty in range(d.TILE_NUM_Y):
        y1 = ty * (d.TILE_HEIGHT + 1) + 1
        y2 = ty * (d.TILE_HEIGHT + 1) + d.TILE_HEIGHT
        for tx in range(d.TILE_NUM_X):
            x1 = d.FIELD_X_MARGIN + tx * (tile_width + 1) + 1
            x2 = d.FIELD_X_MARGIN + tx * (tile_width + 1) + tile_width
            if (c := c + 3) % 17 < 5:
                field[y1][x1] = wall_char
            if (c := c + 3) % 17 < 5:
                field[y1][x2] = wall_char
            if (c := c + 3) % 17 < 5:
                field[y2][x1] = wall_char
            if (c := c + 3) % 17 < 5:
                field[y2][x2] = wall_char

    # Create corridors
    edges, first_p, last_p = generate_maze(tile_num_x, d.TILE_NUM_Y, excluded_tile)
    first_p = (first_p[0] + tile_offset_x, first_p[1])
    last_p = (last_p[0] + tile_offset_x, last_p[1])
    for edge in edges:
        (x1, y1), (x2, y2) = sorted(edge)
        assert x1 <= x2
        assert y1 <= y2
        x1, x2 = x1 + tile_offset_x, x2 + tile_offset_x
        if y1 == y2:
            offset = rand.randrange(d.TILE_HEIGHT + 1 - corridor_h_width) + 1
            for y in range(corridor_h_width):
                field[y1 * (d.TILE_HEIGHT + 1) + offset + y][
                    d.FIELD_X_MARGIN + x2 * (tile_width + 1)
                ] = d.CHAR_FLOOR
        else:
            assert x1 == x2
            offset = rand.randrange(tile_width + 1 - corridor_v_width) + 1
            for x in range(corridor_v_width):
                field[y2 * (d.TILE_HEIGHT + 1)][
                    d.FIELD_X_MARGIN + x1 * (tile_width + 1) + offset + x
                ] = d.CHAR_FLOOR

    # The sealed tile can interrupt a direct route between its neighbors.
    # Rust's stage 3 adds a short bypass on the adjacent row at an outer edge.
    if excluded_tile is not None:
        island_x, island_y = excluded_tile
        if 0 < island_x < tile_num_x - 1:
            bypass_y = (
                1
                if island_y == 0
                else d.TILE_NUM_Y - 2
                if island_y == d.TILE_NUM_Y - 1
                else None
            )
            if bypass_y is not None:
                offset = rand.randrange(d.TILE_HEIGHT + 1 - corridor_h_width) + 1
                for y in range(corridor_h_width):
                    row = bypass_y * (d.TILE_HEIGHT + 1) + offset + y
                    field[row][
                        d.FIELD_X_MARGIN + (island_x + tile_offset_x) * (tile_width + 1)
                    ] = d.CHAR_FLOOR
                    field[row][
                        d.FIELD_X_MARGIN + (island_x + 1 + tile_offset_x) * (tile_width + 1)
                    ] = d.CHAR_FLOOR

    # Wall off the margin columns entirely so they read as removed, rather
    # than as a disconnected strip of tiny rooms.
    if tile_offset_x > 0 or tile_offset_x + tile_num_x < d.TILE_NUM_X:
        left_edge = d.FIELD_X_MARGIN + tile_offset_x * (tile_width + 1)
        right_edge = d.FIELD_X_MARGIN + (tile_offset_x + tile_num_x) * (tile_width + 1)
        for y in range(d.FIELD_HEIGHT):
            for x in range(0, left_edge):
                field[y][x] = wall_char
            for x in range(right_edge, d.FIELD_WIDTH):
                field[y][x] = wall_char

    def room_range(point: d.Point) -> tuple[d.Point, d.Point]:
        x, y = point
        left = d.FIELD_X_MARGIN + x * (tile_width + 1) + 1
        top = y * (d.TILE_HEIGHT + 1) + 1
        return (left, top), (left + tile_width, top + d.TILE_HEIGHT)

    right_edge = d.FIELD_X_MARGIN + (tile_width + 1) * d.TILE_NUM_X
    for row in field:
        row[:d.FIELD_X_MARGIN] = [wall_char] * d.FIELD_X_MARGIN
        row[right_edge + 1:] = [wall_char] * (d.FIELD_WIDTH - right_edge - 1)
    r = room_range(first_p)
    first_p = find_empty_cell(field, r[0], r[1])
    r = room_range(last_p)
    last_p = find_empty_cell(field, r[0], r[1])
    return field, first_p, last_p


def iterate_ellipse_points(
    center_x: int,
    center_y: int,
    radius: int,
    width_expansion_ratio: float,
    except_for_center: bool = False,
    except_for_entities: Optional[list[d.Entity]] = None,
):
    entity_coordinates = (
        set((e.x, e.y) for e in except_for_entities) if except_for_entities else set()
    )
    for dy in range(-radius, radius + 1):
        y = center_y + dy
        if 0 <= y < d.FIELD_HEIGHT:
            if radius == 0:
                w = 0
            else:
                horizontal_radius = radius * width_expansion_ratio
                vertical_position = max(
                    0.0,
                    (abs(dy) - d.ELLIPSE_CELL_EDGE_THRESHOLD) / radius,
                )
                w = int(
                    horizontal_radius
                    * math.sqrt(1 - vertical_position**2)
                    + 0.5
                )
            for dx in range(-w, w + 1):
                x = center_x + dx
                if 0 <= x < d.FIELD_WIDTH:
                    if except_for_center and y == center_y and x == center_x:
                        continue
                    if (x, y) not in entity_coordinates:
                        yield x, y


def spread_caltrops(
    field: list[list[str]],
    origin: d.Point,
    entities: list[d.Entity],
    protected_points: Container[d.Point] = (),
    radius: int = d.CALTROP_SPREAD_RADIUS,
) -> set[d.Point]:
    placed: set[d.Point] = set()
    ox, oy = origin
    for x, y in iterate_ellipse_points(
        ox,
        oy,
        radius,
        d.CALTROP_WIDTH_EXPANSION_RATIO,
        except_for_center=True,
        except_for_entities=entities,
    ):
        if (
            (x, y) not in protected_points
            and ((x - ox) + (y - oy)) % 2 == 0
            and field[y][x] in (d.CHAR_FLOOR, d.CHAR_WALL, d.CHAR_BARRICADE, d.CHAR_BARRIER)
        ):
            field[y][x] = d.CHAR_CALTROP
            placed.add((x, y))
    return placed


def iterate_offsets(
    center_x: int,
    center_y: int,
    offsets: list[d.Point],
    except_for_entities: Optional[list[d.Entity]] = None,
):
    entity_coordinates = (
        set((e.x, e.y) for e in except_for_entities) if except_for_entities else set()
    )
    for dx, dy in offsets:
        x = center_x + dx
        y = center_y + dy
        if 0 <= x < d.FIELD_WIDTH and 0 <= y < d.FIELD_HEIGHT:
            if (x, y) not in entity_coordinates:
                yield x, y


def get_torched(player: d.Player, torch_radius: int) -> list[list[int]]:
    torched: list[list[int]] = [
        [0 for _ in range(d.FIELD_WIDTH)] for _ in range(d.FIELD_HEIGHT)
    ]

    has_ocular = player.fairy is not None and player.fairy.tribe.char == "o"
    if player.item == d.ITEM_SPORES:
        torch_radius = 2 if has_ocular else 1
    elif has_ocular:
        torch_radius = min(
            torch_radius + d.OCULAR_TORCH_EXTENSION, d.OCULAR_TORCH_MAX_RADIUS
        )

    for x, y in iterate_ellipse_points(
        player.x, player.y, torch_radius, d.FOV_WIDTH_EXPANSION_RATIO
    ):
        torched[y][x] = 1

    return torched


def unlock_treasure_for_defeat(
    monster: d.Monster,
    entities: list[d.Entity],
) -> None:
    """Unlock chests whose key is T followed by the defeated tribe's char."""
    if monster.tribe.char == "M":
        return
    treasure_key = d.CHAR_TREASURE + monster.tribe.char
    for entity in entities:
        if isinstance(entity, d.Treasure) and (
            entity.boss_id == monster.boss_id if monster.boss_id is not None
            else entity.boss_id is None and entity.unlock_key == treasure_key
        ):
            entity.unlocked = True


def activate_mimic_for_defeat(
    monster: d.Monster,
    entities: list[d.Entity],
) -> None:
    """Activate mimics disguised as the defeated monster's treasure."""
    if monster.tribe.char == "M":
        return
    boss_char = monster.tribe.char
    for entity in entities:
        if (
            isinstance(entity, d.Monster)
            and entity.tribe.char == "M"
            and (
                entity.boss_id == monster.boss_id if monster.boss_id is not None
                else entity.boss_id is None
                and entity.mimic_boss_char == boss_char
                and (entity.mimic_boss_empowered is None
                     or entity.mimic_boss_empowered == monster.empowered)
            )
        ):
            entity.active = True


def activate_dungeon_core_for_defeat(
    monster: d.Monster,
    entities: list[d.Entity],
) -> None:
    """Reveal the Stage 6 Dungeon Core after its empowered Fire Drake falls."""
    if monster.tribe.char != d.CHAR_FIRE_DRAKE or monster.empowered != 2:
        return
    for entity in entities:
        if isinstance(entity, d.Monster) and entity.tribe.char == d.CHAR_DUNGEON_CORE:
            entity.active = True
            entity.revealed = True


def reveal_entities_in_fov(
    player: d.Player,
    entities: list[d.Entity],
    torch_radius: int = d.TORCH_RADIUS,
    floor_index: int = 0,
) -> None:
    """Record visible party members and reveal eligible monsters in the FOV."""
    torched = get_torched(player, torch_radius)
    for entity in entities:
        if not (0 <= entity.y < d.FIELD_HEIGHT and 0 <= entity.x < d.FIELD_WIDTH):
            continue
        if not torched[entity.y][entity.x]:
            continue
        if player.rescue_stage and isinstance(entity, d.PartyMember):
            player.seen_members.add(entity.role)
            player.known_member_floors[entity.role] = floor_index + 1
        if player.fairy is None or player.fairy.tribe.char != "n":
            continue
        if isinstance(entity, d.Monster) and entity.active:
            if entity.tribe.is_elf:
                entity.revealed = True
                player.known_elf_floors.add(entity.tribe.char)
            else:
                player.known_monsters.add(d.monster_type_key(entity))
                if entity.tribe.char == "C":
                    player.known_c_floors.add(floor_index + 1)


def move_player(
    direction: d.Point,
    field: list[list[str]],
    player: d.Player,
    passable_cells: Container[str],
    phase_walls: Container[d.Point] = (),
    break_golem_walls: bool = False,
) -> Optional[WallEvent]:
    """Move the player and return a traceable wall-interaction result.

    A normal step has no wall result. Blocked movement, a Pegasus phase, and
    breaking a Golem or sword wall return a traceable event.
    """
    dx, dy = direction
    nx, ny = player.x + dx, player.y + dy
    height = len(field)
    width = len(field[0]) if field else 0

    if not (0 <= ny < height and 0 <= nx < width):
        return WallEvent("blocked")

    cell = field[ny][nx]
    if cell == d.CHAR_D_GATE and not d.has_member(player, d.MEMBER_DUNGEON_EXPLORER):
        return WallEvent("blocked")
    if cell in passable_cells:
        player.x, player.y = nx, ny
        return None
    if cell in d.WALL_CHARS and (nx, ny) in phase_walls:
        player.x, player.y = nx, ny
        return None
    if cell == d.CHAR_GOLEM_WALL and break_golem_walls:
        player.x, player.y = nx, ny
        field[ny][nx] = d.CHAR_FLOOR
        return WallEvent("golem_wall_break")

    if player.fairy is not None and player.fairy.tribe.char == d.CHAR_PEGASUS:
        jump_x = player.x + dx * d.PEGASUS_STEP_X
        jump_y = player.y + dy * d.PEGASUS_STEP_Y
        if (
            0 <= jump_y < height
            and 0 <= jump_x < width
            and (field[jump_y][jump_x] in PLAYER_PASSABLE_CELLS
                 or (field[jump_y][jump_x] == d.CHAR_GOLEM_WALL
                     and break_golem_walls))
            and (field[jump_y][jump_x] != d.CHAR_BARRIER
                 or barrier_lp_damage(player) == 0
                 or d.has_member(player, d.MEMBER_GUARDIAN))
            and (field[jump_y][jump_x] != d.CHAR_D_GATE
                 or d.has_member(player, d.MEMBER_DUNGEON_EXPLORER))
        ):
            player.x, player.y = jump_x, jump_y
            if field[jump_y][jump_x] == d.CHAR_GOLEM_WALL:
                field[jump_y][jump_x] = d.CHAR_FLOOR
            player.karma += 1
            return WallEvent("pegasus_phase")

    if (
        player.item in (d.ITEM_SWORD_X1_5, d.ITEM_SWORD_CURSED)
        and player.item_uses > 0
        and cell in (*d.WALL_CHARS, d.CHAR_HIDDEN_D_GATE)
    ):
        player.x, player.y = nx, ny
        field[ny][nx] = d.CHAR_FLOOR
        if player.item == d.ITEM_SWORD_CURSED:
            player.lp -= d.CURSED_SWORD_LP_COST
        player.item_uses -= 1
        if player.item_uses == 0:
            d.clear_player_item(player)
        return WallEvent("sword_break", player.item_uses)

    return WallEvent("blocked")


def barrier_lp_damage(player: d.Player) -> int:
    """Return the LP cost for entering a barrier cell."""
    damage = (
        0
        if (
            player.elf_stage_flags & d.ELF_STAGE_H_FLAG
            and player.item != d.ITEM_SWORD_CURSED
        )
        else d.BARRIER_LP_DAMAGE
    )
    return min(damage, d.GUARDIAN_BARRIER_LP_DAMAGE) if d.has_member(player, d.MEMBER_GUARDIAN) else damage


def apply_barrier_damage(
    field: list[list[str]], player: d.Player, previous: d.Point
) -> bool:
    """Apply the shared barrier cost after movement and report whether it burned."""
    if (player.x, player.y) == previous:
        return False
    if field[player.y][player.x] != d.CHAR_BARRIER:
        return False
    damage = barrier_lp_damage(player)
    if damage == 0:
        return False
    player.lp -= damage
    return True


def last_seed_path() -> Path:
    return Path(user_cache_dir("arlq")) / "last-seed"


def last_trace_path() -> Path:
    return Path(user_cache_dir("arlq")) / "last-trace.json"


def remember_seed(stage: int, seed: int) -> None:
    try:
        path = last_seed_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{stage} {seed}\n", encoding="utf-8")
    except OSError as error:
        print(f"Warning: cannot save game seed: {error}", file=sys.stderr)


def read_last_seed() -> tuple[int, int]:
    path = last_seed_path()
    try:
        parts = path.read_text(encoding="utf-8").split()
    except OSError as error:
        raise ValueError(f"cannot read rematch seed from {path}: {error}") from error
    if len(parts) != 2:
        raise ValueError(f"invalid rematch stage or seed in {path}")
    try:
        stage, seed = int(parts[0]), int(parts[1])
    except ValueError as error:
        raise ValueError(f"invalid rematch stage or seed in {path}") from error
    if stage not in d.PLAYABLE_STAGE_NUMBERS:
        raise ValueError(f"invalid rematch stage or seed in {path}")
    return stage, seed


def run_game(
    ui,
    seed_str: str,
    stage_num: int,
    debug_show_entities: bool = False,
    seed_value: Optional[int] = None,
    trace: Optional[TraceRecorder] = None,
    config: Optional[GameConfig] = None,
) -> None:
    if config is None:
        config = GameConfig()
    if stage_num == 0:  # if stage is not selected yet
        r = ui.select_stage(d.PUBLIC_STAGE_NUMBERS)
        if r == 0:
            return
        stage_num = r
        selected_fov = getattr(ui, "field_of_view", None)
        if selected_fov not in FIELD_OF_VIEW_CHOICES:
            selected_fov = None
        if selected_fov is not None:
            config = replace(config, torch_radius=torch_radius_for_field_of_view(selected_fov))
        # seed_str embeds the stage number and torch flag (see
        # generate_seed_string()); it was built before interactive selection,
        # so patch both in place for the in-game "SEED:" display and trace.
        parts = seed_str.split("-")
        if len(parts) == 4:
            if selected_fov is not None:
                flags = "" if parts[1] == "none" else parts[1]
                other_flags = "".join(ch for ch in flags if ch not in ("T", "t"))
                torch_flag = (
                    "T" if selected_fov == "large" else "t" if selected_fov == "small" else ""
                )
                parts[1] = (torch_flag + other_flags) or "none"
            stage_index = 2
            suffix = "." + parts[stage_index].split(".", 1)[1] if "." in parts[stage_index] else ""
            parts[stage_index] = f"{stage_num}{suffix}"
            seed_str = "-".join(parts)

    if trace is not None:
        trace.params["stage"] = stage_num
        trace.params["seed"] = seed_str
        if "large_torch" in trace.params:
            trace.params["large_torch"] = config.torch_radius > d.TORCH_RADIUS

    if seed_value is not None:
        remember_seed(stage_num, seed_value)

    stage_module = import_module(f".{GAME_ENGINE_MODULE}", package=__package__)
    stage_module.run_game(
        ui,
        seed_str,
        debug_show_entities=debug_show_entities,
        trace=trace,
        config=config,
        stage_num=stage_num,
    )


def generate_seed_string(args):
    flag_str = ""
    if args.large_torch:
        flag_str += "T"
    elif args.small_torch:
        flag_str += "t"
    if args.narrower_corridors:
        flag_str += "n"
    flags = flag_str or "none"
    rules = 1 if getattr(args, "include_iris", True) else 0
    return f"v{__version__}-{flags}-{args.stage}.{rules}-{args.seed}"


def parse_seed_string(args, seed_str, enforce_version: bool = True):
    parts = seed_str.split("-", 3)
    if len(parts) != 4:
        exit(
            "Error: Seed string format is invalid. Expected format: v<version>-<flags>-<stage>-<seed>"
        )

    version_part, flag_str, stage_str, seed_value_str = parts
    if flag_str == "none":
        flag_str = ""

    if "." in stage_str:
        stage_str, rules = stage_str.split(".", 1)
        if rules not in ("0", "1"):
            exit("Error: Unsupported rules version in seed string.")
        args.include_iris = rules == "1"
    else:
        args.include_iris = True

    if not version_part.startswith("v"):
        exit("Error: Seed string must start with 'v'.")
    version = version_part[1:]
    if enforce_version and version != __version__:
        exit("Error: Seed string version does not match game version.")

    # Restore flags: set booleans based on whether they are specified.
    # Check that -T and -t flags are mutually exclusive.
    if "T" in flag_str and "t" in flag_str:
        exit(
            "Error: Both large torch and small torch flags are present in seed string."
        )
    elif "T" in flag_str:
        args.large_torch = True
        args.small_torch = False
    elif "t" in flag_str:
        args.large_torch = False
        args.small_torch = True
    else:
        args.large_torch = False
        args.small_torch = False

    args.narrower_corridors = "n" in flag_str

    try:
        args.stage = int(stage_str)
    except ValueError:
        exit("Error: Stage value in seed string is not a valid integer.")
    if args.stage not in d.PLAYABLE_STAGE_NUMBERS:
        exit(f"Error: Stage value in seed string must be between 1 and {max(d.PLAYABLE_STAGE_NUMBERS)}.")

    try:
        args.seed = int(seed_value_str)
    except ValueError:
        exit("Error: Seed value in seed string is not a valid integer.")


def main():
    """Run the game from command-line arguments."""
    from .cli import main as cli_main

    cli_main()


def main_sprites():
    """Run the game with the sprite GUI from command-line arguments."""
    from .cli import main as cli_main

    cli_main(sprites_only=True)


def main_cli():
    from .cli import main as cli_main

    cli_main(terminal_only=True)


if __name__ == "__main__":
    main()
