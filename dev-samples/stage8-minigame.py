#!/usr/bin/env python3
"""Standalone CLI playable prototype for Stage 8 (Mason & Mini-Juggernauts).

Does not modify or import `arlq` — uses only Python stdlib + `blessed`.

Run:
  uv run -p .venv/bin/python python dev-samples/stage8-minigame.py
  uv run -p .venv/bin/python python dev-samples/stage8-minigame.py --layout B1
  uv run -p .venv/bin/python python dev-samples/stage8-minigame.py --layout A1 --seed 123

Controls:
  W/A/S/D or Arrow keys : Move
  R                     : New random seed
  T                     : Retry same seed
  1 / 2 / 3 / 4         : Switch layout (C1 / C3 / A1 / B1)
  Q / Esc               : Quit
"""

from __future__ import annotations

import argparse
import random
import sys
from collections import deque
from dataclasses import dataclass

from blessed import Terminal

Point = tuple[int, int]
DIRECTIONS: tuple[Point, ...] = ((0, -1), (-1, 0), (1, 0), (0, 1))  # N, W, E, S

WALL = "#"
FLOOR = " "
BARRICADE = "B"
LP_INIT = 120


@dataclass(frozen=True)
class LayoutSpec:
    code: str
    label: str
    inner_width: int
    height: int
    upper_y: int
    lower_y: int
    upper_xs: tuple[int, ...]
    lower_xs: tuple[int, int]
    player_start: Point
    mason_pos: Point
    move_interval: int = 3
    start_turn: int = 3
    min_row_gap: int = 2
    min_n_dist: int = 2
    max_n_dx: int = 12
    exclude_both_near_lower_dist: int = 0

    @property
    def total_width(self) -> int:
        return self.inner_width + 2

    @property
    def openings(self) -> tuple[Point, ...]:
        return (
            (self.lower_xs[0], self.lower_y),
            (self.lower_xs[1], self.lower_y),
            *((ux, self.upper_y) for ux in self.upper_xs),
        )


LAYOUTS: dict[str, LayoutSpec] = {
    "C3": LayoutSpec(
        code="C3",
        label="C3 (w35x13, U4/L2, d=2, i=2)",
        inner_width=35,
        height=13,
        upper_y=3,
        lower_y=7,
        upper_xs=(3, 12, 24, 33),
        lower_xs=(14, 22),
        player_start=(18, 4),
        mason_pos=(18, 6),
        move_interval=2,
        start_turn=2,
        exclude_both_near_lower_dist=4,
    ),
    "C1": LayoutSpec(
        code="C1",
        label="C1 (w35x15, U4/L2, d=2, i=2)",
        inner_width=35,
        height=15,
        upper_y=3,
        lower_y=7,
        upper_xs=(3, 12, 24, 33),
        lower_xs=(14, 22),
        player_start=(18, 4),
        mason_pos=(18, 6),
        move_interval=2,
        start_turn=2,
        exclude_both_near_lower_dist=4,
    ),
    "A1": LayoutSpec(
        code="A1",
        label="A1 (w47, d=6 north->mid)",
        inner_width=47,
        height=22,
        upper_y=9,
        lower_y=15,
        upper_xs=(7, 24, 41),
        lower_xs=(11, 37),
        player_start=(24, 7),
        mason_pos=(24, 13),
    ),
    "A2": LayoutSpec(
        code="A2",
        label="A2 (w47, d=6 mid-west)",
        inner_width=47,
        height=22,
        upper_y=9,
        lower_y=15,
        upper_xs=(7, 24, 41),
        lower_xs=(11, 37),
        player_start=(18, 13),
        mason_pos=(24, 13),
    ),
    "B1": LayoutSpec(
        code="B1",
        label="B1 (w59, d=2 mid)",
        inner_width=59,
        height=22,
        upper_y=9,
        lower_y=15,
        upper_xs=(10, 30, 50),
        lower_xs=(14, 46),
        player_start=(30, 11),
        mason_pos=(30, 13),
    ),
    "B2": LayoutSpec(
        code="B2",
        label="B2 (w59, d=4 north->mid)",
        inner_width=59,
        height=22,
        upper_y=9,
        lower_y=15,
        upper_xs=(10, 30, 50),
        lower_xs=(14, 46),
        player_start=(30, 7),
        mason_pos=(30, 11),
    ),
}


@dataclass
class MiniJuggernaut:
    pos: Point
    avoid_opening: int | None = None


class Stage8MiniGame:
    def __init__(self, spec: LayoutSpec, seed: int, bump_mode: str = "turn_back") -> None:
        self.spec = spec
        self.seed = seed
        self.bump_mode = bump_mode
        self.w = spec.total_width
        self.h = spec.height
        self.openings = spec.openings
        self.opening_index = {pt: i for i, pt in enumerate(self.openings)}
        self.north_goals = {(x, 0) for x in range(1, self.w - 1)}

        self.grid = self._make_base_grid()
        self.barricade_mask = 0
        self.player_pos = spec.player_start
        self.has_mason = self.player_pos == spec.mason_pos
        self.mason_pos: Point | None = None if self.has_mason else spec.mason_pos
        self.mason_follow: Point | None = None

        self.jugs = self._spawn_juggernauts(seed)
        self.turn = 0
        self.lp = LP_INIT
        self.phase = "playing"  # "playing" | "win" | "lose_escape" | "lose_lp"
        self.message = "Lab subjects are escaping north! Meet the Mason (M) and seal the openings."

    def _make_base_grid(self) -> list[list[str]]:
        grid = [[FLOOR] * self.w for _ in range(self.h)]
        for y in range(self.h):
            grid[y][0] = WALL
            grid[y][self.w - 1] = WALL
        for x in range(self.w):
            grid[self.h - 1][x] = WALL
        for x in range(1, self.w - 1):
            grid[self.spec.upper_y][x] = WALL
            grid[self.spec.lower_y][x] = WALL
        for ox, oy in self.openings:
            grid[oy][ox] = FLOOR
        return grid

    def _spawn_juggernauts(self, seed: int) -> list[MiniJuggernaut]:
        start_y = min(self.h - 2, self.spec.lower_y + self.spec.min_row_gap)
        cells = [
            (x, y)
            for y in range(start_y, self.h - 1)
            for x in range(1, self.w - 1)
            if (x, y) != self.spec.player_start and (x, y) != self.spec.mason_pos
        ]
        l1, l2 = self.openings[0], self.openings[1]
        excl = self.spec.exclude_both_near_lower_dist

        def _valid_pair(a: Point, b: Point) -> bool:
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) < self.spec.min_n_dist:
                return False
            if abs(a[0] - b[0]) > self.spec.max_n_dx:
                return False
            if excl > 0:
                da1 = abs(a[0] - l1[0]) + abs(a[1] - l1[1])
                da2 = abs(a[0] - l2[0]) + abs(a[1] - l2[1])
                db1 = abs(b[0] - l1[0]) + abs(b[1] - l1[1])
                db2 = abs(b[0] - l2[0]) + abs(b[1] - l2[1])
                if (da1 <= excl and db2 <= excl) or (da2 <= excl and db1 <= excl):
                    return False
            return True

        pairs = [
            (cells[i], cells[j])
            for i in range(len(cells))
            for j in range(i + 1, len(cells))
            if _valid_pair(cells[i], cells[j])
        ]
        rng = random.Random(seed)
        a, b = rng.choice(pairs)
        return [MiniJuggernaut(a), MiniJuggernaut(b)]

    def is_blocked(self, x: int, y: int, mask: int | None = None) -> bool:
        if not (0 <= y < self.h and 0 <= x < self.w):
            return True
        if self.grid[y][x] == WALL:
            return True
        use_mask = self.barricade_mask if mask is None else mask
        oid = self.opening_index.get((x, y))
        return oid is not None and bool(use_mask & (1 << oid))

    def _bfs_to_north(
        self, start: Point, mask: int, extra_blocked: set[Point] = frozenset(),
    ) -> list[Point]:
        """Return shortest path from `start` (excluding start) to any cell on y == 0."""
        if start[1] == 0:
            return []
        prev: dict[Point, Point] = {start: start}
        q: deque[Point] = deque([start])
        while q:
            cx, cy = q.popleft()
            for dx, dy in DIRECTIONS:
                nxt = (cx + dx, cy + dy)
                if nxt in prev:
                    continue
                if nxt in extra_blocked or self.is_blocked(nxt[0], nxt[1], mask):
                    continue
                prev[nxt] = (cx, cy)
                if nxt[1] == 0:
                    path = []
                    cur = nxt
                    while cur != start:
                        path.append(cur)
                        cur = prev[cur]
                    return path[::-1]
                q.append(nxt)
        return []

    def _effective_mask_for(self, jug: MiniJuggernaut) -> int:
        if jug.avoid_opening is not None:
            _, oy = self.openings[jug.avoid_opening]
            if jug.pos[1] < oy:
                jug.avoid_opening = None
        if jug.avoid_opening is not None:
            alt_mask = self.barricade_mask | (1 << jug.avoid_opening)
            if self._bfs_to_north(jug.pos, alt_mask):
                return alt_mask
            jug.avoid_opening = None
        return self.barricade_mask

    def forecast_routes(self) -> set[Point]:
        """All cells along both N's predicted paths to y == 0."""
        dots: set[Point] = set()
        for jug in self.jugs:
            eff_mask = self._effective_mask_for(jug)
            dots.update(self._bfs_to_north(jug.pos, eff_mask))
        return dots

    def _step_juggernaut(self, idx: int) -> str:
        jug = self.jugs[idx]
        other_pos = self.jugs[1 - idx].pos
        eff_mask = self._effective_mask_for(jug)
        path = self._bfs_to_north(jug.pos, eff_mask)
        if not path:
            return ""

        pref = path[0]
        if pref != other_pos and pref != self.player_pos:
            jug.pos = pref
            return ""

        x, y = jug.pos
        if pref == other_pos and self.bump_mode == "turn_back":
            # Identify the first opening along current path and avoid it.
            heading_oid = next((self.opening_index[p] for p in path if p in self.opening_index), None)
            if heading_oid is not None:
                alt_mask = self.barricade_mask | (1 << heading_oid)
                if self._bfs_to_north(jug.pos, alt_mask):
                    jug.avoid_opening = heading_oid
            bdx, bdy = pref[0] - x, pref[1] - y
            for rdx, rdy in ((-bdx, -bdy), (0, 1), (-bdy, bdx), (bdy, -bdx)):
                rx, ry = x + rdx, y + rdy
                if (
                    not self.is_blocked(rx, ry)
                    and (rx, ry) != other_pos
                    and (rx, ry) != self.player_pos
                ):
                    jug.pos = (rx, ry)
                    return "-- A Mini-Juggernaut bumped the other and turned back!"
            return ""

        # Reroute around player / other N.
        alt = self._bfs_to_north(jug.pos, eff_mask, extra_blocked={other_pos, self.player_pos})
        if alt and alt[0] != other_pos and alt[0] != self.player_pos:
            jug.pos = alt[0]
        return ""

    def is_contained(self) -> bool:
        return all(
            not self._bfs_to_north(jug.pos, self.barricade_mask)
            for jug in self.jugs
        )

    def turns_until_n_move(self) -> int:
        if self.turn < self.spec.start_turn:
            return self.spec.start_turn - self.turn
        rem = (self.turn - self.spec.start_turn) % self.spec.move_interval
        return self.spec.move_interval - rem

    def step(self, dx: int, dy: int) -> bool:
        """Advance one turn by player move (dx, dy). Returns True if a turn elapsed."""
        if self.phase != "playing":
            return False
        nx = self.player_pos[0] + dx
        ny = self.player_pos[1] + dy
        if not (0 <= ny < self.h and 0 <= nx < self.w):
            return False
        if self.grid[ny][nx] == WALL:
            return False
        # Without Mason, cannot walk into an already-built barricade (none exist anyway).
        if not self.has_mason and self.is_blocked(nx, ny):
            return False
        # Cannot step onto a Mini-Juggernaut (no combat).
        if any(jug.pos == (nx, ny) for jug in self.jugs):
            self.message = "-- Blocked by a Mini-Juggernaut (cannot fight it)!"
            return False

        prev_pos = self.player_pos
        self.player_pos = (nx, ny)
        self.turn += 1
        self.lp -= 1
        msg = ""

        if not self.has_mason:
            if self.player_pos == self.mason_pos:
                self.has_mason = True
                self.mason_pos = None
                self.mason_follow = prev_pos
                msg = "-- The Mason joined you! Step on yellow '.' openings to build/remove barricades."
        else:
            self.mason_follow = prev_pos
            oid = self.opening_index.get(self.player_pos)
            if oid is not None:
                if self.barricade_mask & (1 << oid):
                    self.barricade_mask &= ~(1 << oid)
                    msg = "-- The Mason opened the barricade."
                else:
                    self.barricade_mask |= 1 << oid
                    msg = "-- The Mason finished the barricade."

        # Check clear right after player move (before N advances).
        if self.is_contained():
            self.phase = "win"
            self.message = ">> The escaping subjects were contained! (STAGE CLEAR) <<"
            return True

        # Mini-Juggernauts advance on schedule.
        if (
            self.turn >= self.spec.start_turn
            and (self.turn - self.spec.start_turn) % self.spec.move_interval == 0
        ):
            for i in (0, 1):
                bump_msg = self._step_juggernaut(i)
                if bump_msg and not msg:
                    msg = bump_msg
                if self.jugs[i].pos[1] == 0:
                    self.phase = "lose_escape"
                    self.message = ">> A subject escaped north! (GAME OVER) <<"
                    return True

        if self.lp <= 0:
            self.phase = "lose_lp"
            self.message = ">> Collapsed from hunger! (GAME OVER) <<"
            return True

        self.message = msg
        return True


def draw(term: Terminal, game: Stage8MiniGame) -> None:
    out: list[str] = [term.home + term.clear]
    routes = game.forecast_routes() if game.phase == "playing" else set()
    jug_positions = {jug.pos for jug in game.jugs}

    # Header line
    mason_state = term.bold_cyan("Joined (M)") if game.has_mason else term.yellow("Waiting (M)")
    lp_text = f"LP:{game.lp:3d}/{LP_INIT}"
    if game.lp <= 20:
        lp_fmt = term.bold_red(lp_text)
    elif game.lp <= 40:
        lp_fmt = term.bold_yellow(lp_text)
    else:
        lp_fmt = term.bold_green(lp_text)

    out.append(
        f" Stage 8 Prototype [{game.spec.label}]  Seed:{game.seed}  "
        f"{lp_fmt}  Turn:{game.turn:3d}  Mason:{mason_state}  "
        f"N moves in:{game.turns_until_n_move()}\n"
    )

    for y in range(game.h):
        row_chars: list[str] = [" "]
        for x in range(game.w):
            pt = (x, y)
            if pt == game.player_pos:
                if game.lp <= 20:
                    row_chars.append(term.bold_white_on_red("@"))
                elif game.lp <= 40:
                    row_chars.append(term.bold_black_on_yellow("@"))
                else:
                    row_chars.append(term.bold_white("@"))
            elif pt in jug_positions:
                row_chars.append(term.bold_red("N"))
            elif game.mason_pos is not None and pt == game.mason_pos:
                row_chars.append(term.bold_cyan("M"))
            elif (
                game.has_mason
                and game.mason_follow is not None
                and pt == game.mason_follow
                and not game.is_blocked(x, y)
            ):
                row_chars.append(term.cyan("M"))
            elif game.grid[y][x] == WALL:
                row_chars.append(term.white("#"))
            elif pt in game.opening_index:
                oid = game.opening_index[pt]
                if game.barricade_mask & (1 << oid):
                    row_chars.append(term.bold_yellow(BARRICADE))
                elif game.has_mason:
                    row_chars.append(term.bold_yellow("."))
                else:
                    row_chars.append(term.yellow("."))
            elif pt in routes:
                row_chars.append(term.red("."))
            else:
                row_chars.append(" ")
        out.append("".join(row_chars) + "\n")

    # Message & help lines
    if game.phase == "win":
        out.append(" " + term.bold_green(game.message) + "\n")
    elif game.phase.startswith("lose"):
        out.append(" " + term.bold_red(game.message) + "\n")
    else:
        out.append(" " + term.white(game.message) + "\n")

    out.append(
        " "
        + term.dim(
            "[WASD/Arrows] Move   [R] New seed   [T] Retry seed   "
            "[1] C3  [2] C1  [3] A1  [4] B1   [Q/Esc] Quit"
        )
    )
    sys.stdout.write("".join(out))
    sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="Standalone Stage 8 CLI playable prototype")
    parser.add_argument(
        "--layout", choices=tuple(LAYOUTS.keys()), default="C3",
        help="Layout preset (default: C3)",
    )
    parser.add_argument("--seed", type=int, default=None, help="Random seed for N placement")
    parser.add_argument(
        "--bump-mode", choices=("turn_back", "reroute"), default="turn_back",
        help="Behavior when an N bumps into the other N",
    )
    args = parser.parse_args()

    rng = random.Random()
    layout_code = args.layout
    seed = args.seed if args.seed is not None else rng.randrange(1, 100000)
    game = Stage8MiniGame(LAYOUTS[layout_code], seed, bump_mode=args.bump_mode)

    term = Terminal()
    with term.fullscreen(), term.cbreak(), term.hidden_cursor():
        while True:
            draw(term, game)
            key = term.inkey()
            ch = key.lower() if not key.is_sequence else ""
            if ch == "q" or key.name == "KEY_ESCAPE":
                break
            if ch == "r":
                seed = rng.randrange(1, 100000)
                game = Stage8MiniGame(LAYOUTS[layout_code], seed, bump_mode=args.bump_mode)
                continue
            if ch == "t":
                game = Stage8MiniGame(LAYOUTS[layout_code], seed, bump_mode=args.bump_mode)
                continue
            if ch in ("1", "2", "3", "4"):
                layout_code = {"1": "C3", "2": "C1", "3": "A1", "4": "B1"}[ch]
                seed = rng.randrange(1, 100000)
                game = Stage8MiniGame(LAYOUTS[layout_code], seed, bump_mode=args.bump_mode)
                continue

            move: Point | None = None
            if ch == "w" or key.name == "KEY_UP":
                move = (0, -1)
            elif ch == "s" or key.name == "KEY_DOWN":
                move = (0, 1)
            elif ch == "a" or key.name == "KEY_LEFT":
                move = (-1, 0)
            elif ch == "d" or key.name == "KEY_RIGHT":
                move = (1, 0)

            if move is not None:
                game.step(*move)


if __name__ == "__main__":
    main()
