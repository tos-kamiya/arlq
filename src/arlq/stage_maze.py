"""Shared room-graph maze generation for the multi-floor stages."""

from typing import Collection, Optional

from . import defs as d
from .arlq import create_field
from .utils import rand

MAX_FLOOR_GENERATION_ATTEMPTS = 1000


def tile_at(point: d.Point, tile_width: int = d.TILE_WIDTH) -> d.Point:
    return (point[0] - d.FIELD_X_MARGIN) // (tile_width + 1), point[1] // (d.TILE_HEIGHT + 1)


def room_center(room: d.Point, tile_width: int = d.TILE_WIDTH) -> d.Point:
    return (
        d.FIELD_X_MARGIN + room[0] * (tile_width + 1) + tile_width // 2 + 1,
        room[1] * (d.TILE_HEIGHT + 1) + d.TILE_HEIGHT // 2 + 1,
    )


def shuffle_floor_layout(layout: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Shuffle ``(isolated_rooms, filled_rooms)`` specifications with rand."""
    remaining = layout.copy()
    shuffled = []
    while remaining:
        shuffled.append(remaining.pop(rand.randrange(len(remaining))))
    return shuffled



def _add_long_loop_edges(edges, rooms, count):
    """Join adjacent rooms with the longest existing graph path."""
    adjacency = {room: set() for room in rooms}
    for a, b in edges:
        adjacency[a].add(b)
        adjacency[b].add(a)
    for _ in range(count):
        choices = []
        for a in sorted(rooms):
            distances = {a: 0}
            pending = [a]
            for node in pending:
                for neighbor in sorted(adjacency[node]):
                    if neighbor not in distances:
                        distances[neighbor] = distances[node] + 1
                        pending.append(neighbor)
            x, y = a
            for b in ((x + 1, y), (x, y + 1)):
                if b in distances and b not in adjacency[a]:
                    choices.append((distances[b], a, b))
        if not choices:
            break
        longest = max(distance for distance, _, _ in choices)
        _, a, b = rand.choice([entry for entry in choices if entry[0] == longest])
        edges.append((a, b))
        adjacency[a].add(b)
        adjacency[b].add(a)


def generate_floor_field(
    up_point: Optional[d.Point],
    down_point: Optional[d.Point],
    corridor_h_width: int,
    corridor_v_width: int,
    island_room_count: int,
    filled_room_count: int,
    split_room_graph: bool = False,
    detach_leaf_room: bool = False,
    tile_width: int = d.TILE_WIDTH,
    extra_corridors: int = 0,
    protected_rooms: Collection[d.Point] = (),
) -> tuple[
    list[list[str]],
    d.Point,
    d.Point,
    set[d.Point],
    set[d.Point],
    tuple[set[d.Point], ...],
    Optional[tuple[d.Point, d.Point]],
]:
    """Build a floor and return its isolated, filled, and split graph data."""
    all_rooms = {(x, y) for y in range(d.TILE_NUM_Y) for x in range(d.TILE_NUM_X)}
    for _ in range(MAX_FLOOR_GENERATION_ATTEMPTS):
        field, generated_up, generated_down = create_field(
            corridor_h_width, corridor_v_width, d.CHAR_WALL, tile_width=tile_width
        )
        up = up_point if up_point is not None else generated_up
        down = down_point if down_point is not None else generated_down
        up_tile, down_tile = tile_at(up, tile_width), tile_at(down, tile_width)
        if up_tile == down_tile:
            continue

        empty_candidates = all_rooms.difference(protected_rooms, (up_tile, down_tile))
        island_rooms: set[d.Point] = set()
        filled_rooms: set[d.Point] = set()
        available_columns = list(range(d.TILE_NUM_X))
        for _ in range(island_room_count):
            if not available_columns:
                break
            column = available_columns.pop(rand.randrange(len(available_columns)))
            row_candidates = sorted(room for room in empty_candidates if room[0] == column)
            if row_candidates:
                island_rooms.add(rand.choice(row_candidates))
        for _ in range(filled_room_count):
            if not available_columns:
                break
            column = available_columns.pop(rand.randrange(len(available_columns)))
            row_candidates = sorted(room for room in empty_candidates if room[0] == column)
            if row_candidates:
                filled_rooms.add(rand.choice(row_candidates))
        if (
            len(island_rooms) != island_room_count
            or len(filled_rooms) != filled_room_count
        ):
            continue

        # Isolated and ordinary filled rooms stay outside the room graph.
        sealed_rooms = island_rooms | filled_rooms
        connected_rooms = all_rooms - sealed_rooms
        connected = {up_tile}
        edges: list[tuple[d.Point, d.Point]] = []
        while connected != connected_rooms:
            options = [
                (room, neighbor)
                for room in sorted(connected)
                for neighbor in (
                    (room[0] - 1, room[1]),
                    (room[0] + 1, room[1]),
                    (room[0], room[1] - 1),
                    (room[0], room[1] + 1),
                )
                if neighbor in connected_rooms - connected
            ]
            if not options:
                break
            edge = rand.choice(options)
            edges.append(edge)
            connected.add(edge[1])
        if connected != connected_rooms:
            continue

        room_components: tuple[set[d.Point], ...] = ()
        split_edge: Optional[tuple[d.Point, d.Point]] = None
        if split_room_graph:
            if detach_leaf_room:
                degree = dict.fromkeys(connected_rooms, 0)
                for room_a, room_b in edges:
                    degree[room_a] += 1
                    degree[room_b] += 1
                leaf_options = [
                    (edge, room)
                    for edge in edges
                    for room in edge
                    if degree[room] == 1 and room not in {up_tile, down_tile}
                ]
                if not leaf_options:
                    continue
                split_edge, detached_room = rand.choice(leaf_options)
                edges.remove(split_edge)
                room_components = (
                    connected_rooms - {detached_room},
                    {detached_room},
                )
            else:
                split_options = []
                for edge in edges:
                    remaining_edges = [candidate for candidate in edges if candidate != edge]
                    adjacency: dict[d.Point, set[d.Point]] = {
                        room: set() for room in connected_rooms
                    }
                    for room_a, room_b in remaining_edges:
                        adjacency[room_a].add(room_b)
                        adjacency[room_b].add(room_a)
                    first = {edge[0]}
                    pending = [edge[0]]
                    while pending:
                        room = pending.pop()
                        for neighbor in adjacency[room] - first:
                            first.add(neighbor)
                            pending.append(neighbor)
                    second = connected_rooms - first
                    if len(first) < 3 or len(second) < 3:
                        continue
                    split_options.append((edge, first, second))
                if not split_options:
                    continue
                split_edge, first_component, second_component = rand.choice(split_options)
                edges.remove(split_edge)
                room_components = (first_component, second_component)

        _add_long_loop_edges(edges, connected_rooms, extra_corridors)

        for room in sealed_rooms:
            left = d.FIELD_X_MARGIN + room[0] * (tile_width + 1) + 1
            top = room[1] * (d.TILE_HEIGHT + 1) + 1
            for y in range(top, top + d.TILE_HEIGHT):
                for x in range(left, left + tile_width):
                    field[y][x] = d.CHAR_WALL

        # Rebuild internal partitions, opening only the accepted room graph.
        for ty in range(d.TILE_NUM_Y):
            for tx in range(d.TILE_NUM_X - 1):
                x = d.FIELD_X_MARGIN + (tx + 1) * (tile_width + 1)
                for y in range(
                    ty * (d.TILE_HEIGHT + 1) + 1, (ty + 1) * (d.TILE_HEIGHT + 1)
                ):
                    field[y][x] = d.CHAR_WALL
        for ty in range(d.TILE_NUM_Y - 1):
            y = (ty + 1) * (d.TILE_HEIGHT + 1)
            for tx in range(d.TILE_NUM_X):
                for x in range(
                    d.FIELD_X_MARGIN + tx * (tile_width + 1) + 1, d.FIELD_X_MARGIN + (tx + 1) * (tile_width + 1)
                ):
                    field[y][x] = d.CHAR_WALL

        for (x1, y1), (x2, y2) in edges:
            if y1 == y2:
                x = d.FIELD_X_MARGIN + max(x1, x2) * (tile_width + 1)
                offset = rand.randrange(d.TILE_HEIGHT + 1 - corridor_h_width) + 1
                for y in range(
                    y1 * (d.TILE_HEIGHT + 1) + offset,
                    y1 * (d.TILE_HEIGHT + 1) + offset + corridor_h_width,
                ):
                    field[y][x] = d.CHAR_FLOOR
            else:
                y = max(y1, y2) * (d.TILE_HEIGHT + 1)
                offset = rand.randrange(tile_width + 1 - corridor_v_width) + 1
                for x in range(
                    d.FIELD_X_MARGIN + x1 * (tile_width + 1) + offset,
                    d.FIELD_X_MARGIN + x1 * (tile_width + 1) + offset + corridor_v_width,
                ):
                    field[y][x] = d.CHAR_FLOOR

        # Join stair cells to the center of their rooms and open those rooms.
        for stair in (up, down):
            sx, sy = stair
            tx, ty = tile_at(stair, tile_width)
            cx, cy = room_center((tx, ty), tile_width)
            while sx != cx:
                field[sy][sx] = d.CHAR_FLOOR
                sx += 1 if cx > sx else -1
            while sy != cy:
                field[sy][sx] = d.CHAR_FLOOR
                sy += 1 if cy > sy else -1
            field[sy][sx] = d.CHAR_FLOOR
            left = d.FIELD_X_MARGIN + tx * (tile_width + 1) + 1
            top = ty * (d.TILE_HEIGHT + 1) + 1
            for y in range(top, top + d.TILE_HEIGHT):
                for x in range(left, left + tile_width):
                    field[y][x] = d.CHAR_FLOOR

        return (
            field,
            up,
            down,
            island_rooms,
            filled_rooms,
            room_components,
            split_edge,
        )

    raise RuntimeError("could not generate a connected room-graph floor")
