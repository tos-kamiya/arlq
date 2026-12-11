#!/usr/bin/env python3
"""Stage 8 balance experiment: explore map size, partition positions, openings,
Mason/player placement, and Mini-Juggernaut movement/bump rules.

Goal: find layouts where
  1. Almost all (ideally 100%) valid (N1, N2) placements are solvable with
     comfortable LP margin (initial LP = 120).
  2. No single fixed sealing order solves all placements — the player has to
     read N1/N2's positions and choose which opening(s) to seal first (and
     whether to seal the lower 2 openings or switch to the upper 3 openings).

Run examples:
  uv run -p .venv/bin/python python dev-samples/stage8-balance-experiment.py
  uv run -p .venv/bin/python python dev-samples/stage8-balance-experiment.py --bump-mode turn_back
  uv run -p .venv/bin/python python dev-samples/stage8-balance-experiment.py --inspect 0
  uv run -p .venv/bin/python python dev-samples/stage8-balance-experiment.py --inspect 0 --replay
"""

from __future__ import annotations

import argparse
import random
from collections import Counter, deque
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import permutations

Point = tuple[int, int]
DIRECTIONS: tuple[Point, ...] = ((0, -1), (-1, 0), (1, 0), (0, 1))  # N, W, E, S

WALL = "#"
FLOOR = " "
BARRICADE = "B"

# Opening indices: 0=L1, 1=L2, 2=U1, 3=U2, 4=U3
OPENING_NAMES = ("L1", "L2", "U1", "U2", "U3")
LP_INIT = 120


@dataclass(frozen=True)
class Layout:
    name: str
    inner_width: int
    height: int
    upper_y: int
    lower_y: int
    upper_xs: tuple[int, int, int]
    lower_xs: tuple[int, int]
    player_start: Point
    mason_pos: Point
    move_interval: int
    start_turn: int = 1

    @property
    def total_width(self) -> int:
        return self.inner_width + 2

    @property
    def openings(self) -> tuple[Point, ...]:
        """(L1, L2, U1, U2, U3) coordinates."""
        return (
            (self.lower_xs[0], self.lower_y),
            (self.lower_xs[1], self.lower_y),
            (self.upper_xs[0], self.upper_y),
            (self.upper_xs[1], self.upper_y),
            (self.upper_xs[2], self.upper_y),
        )

    def make_base_grid(self) -> list[list[str]]:
        w = self.total_width
        h = self.height
        grid = [[FLOOR] * w for _ in range(h)]
        # West, East, South outer walls; North (y == 0) has NO wall.
        for y in range(h):
            grid[y][0] = WALL
            grid[y][w - 1] = WALL
        for x in range(w):
            grid[h - 1][x] = WALL
        # Upper and lower partitions.
        for x in range(1, w - 1):
            grid[self.upper_y][x] = WALL
            grid[self.lower_y][x] = WALL
        for ox, oy in self.openings:
            grid[oy][ox] = FLOOR
        return grid

    def spawn_cells(self, min_row_gap: int = 1) -> list[Point]:
        """Walkable cells below the lower partition where N can spawn."""
        start_y = min(self.height - 2, self.lower_y + max(1, min_row_gap))
        return [
            (x, y)
            for y in range(start_y, self.height - 1)
            for x in range(1, self.total_width - 1)
            if (x, y) != self.player_start and (x, y) != self.mason_pos
        ]


class LayoutCache:
    """Lazily cached shortest-distance tables for barricade bitmasks."""

    def __init__(self, layout: Layout):
        self.layout = layout
        self.base_grid = layout.make_base_grid()
        self.openings = layout.openings
        self.opening_index = {pt: i for i, pt in enumerate(self.openings)}
        self.north_goals = [(x, 0) for x in range(1, layout.total_width - 1)]
        self._dist_north: dict[int, list[list[int | None]]] = {}
        self._dist_target: dict[tuple[int, int], list[list[int | None]]] = {}
        self._blocked_grid: dict[int, list[list[bool]]] = {}

    def _blocked_for(self, mask: int) -> list[list[bool]]:
        grid = self._blocked_grid.get(mask)
        if grid is None:
            grid = [[cell == WALL for cell in row] for row in self.base_grid]
            for idx, (ox, oy) in enumerate(self.openings):
                if mask & (1 << idx):
                    grid[oy][ox] = True
            self._blocked_grid[mask] = grid
        return grid

    def dist_north(self, mask: int) -> list[list[int | None]]:
        table = self._dist_north.get(mask)
        if table is None:
            table = self._bfs_from(self.north_goals, mask)
            self._dist_north[mask] = table
        return table

    def dist_target(self, mask: int, target_id: int) -> list[list[int | None]]:
        key = (mask, target_id)
        table = self._dist_target.get(key)
        if table is None:
            if target_id == 5:
                table = self._bfs_from([self.layout.mason_pos], mask)
            else:
                target_mask = mask & ~(1 << target_id)
                table = self._bfs_from([self.openings[target_id]], target_mask)
            self._dist_target[key] = table
        return table

    def is_blocked(self, x: int, y: int, mask: int) -> bool:
        if not (0 <= y < self.layout.height and 0 <= x < self.layout.total_width):
            return True
        return self._blocked_for(mask)[y][x]

    def _bfs_from(self, starts: Iterable[Point], mask: int) -> list[list[int | None]]:
        h = self.layout.height
        w = self.layout.total_width
        blocked = self._blocked_for(mask)
        dist: list[list[int | None]] = [[None] * w for _ in range(h)]
        q: deque[Point] = deque()
        for sx, sy in starts:
            if not blocked[sy][sx]:
                dist[sy][sx] = 0
                q.append((sx, sy))
        while q:
            x, y = q.popleft()
            nd = dist[y][x] + 1  # type: ignore[operator]
            if y > 0 and dist[y - 1][x] is None and not blocked[y - 1][x]:
                dist[y - 1][x] = nd
                q.append((x, y - 1))
            if x > 0 and dist[y][x - 1] is None and not blocked[y][x - 1]:
                dist[y][x - 1] = nd
                q.append((x - 1, y))
            if x + 1 < w and dist[y][x + 1] is None and not blocked[y][x + 1]:
                dist[y][x + 1] = nd
                q.append((x + 1, y))
            if y + 1 < h and dist[y + 1][x] is None and not blocked[y + 1][x]:
                dist[y + 1][x] = nd
                q.append((x, y + 1))
        return dist

    def dynamic_first_step(
        self, start: Point, goals: set[Point], mask: int, extra_blocked: set[Point],
    ) -> Point | None:
        """Exact BFS first step when temporary obstacles (player / other N) interfere."""
        if start in goals:
            return start
        h = self.layout.height
        w = self.layout.total_width
        prev: dict[Point, Point] = {start: start}
        q: deque[Point] = deque([start])
        while q:
            cur = q.popleft()
            for dx, dy in DIRECTIONS:
                nxt = (cur[0] + dx, cur[1] + dy)
                if nxt in prev:
                    continue
                if not (0 <= nxt[1] < h and 0 <= nxt[0] < w):
                    continue
                if nxt in extra_blocked and nxt not in goals:
                    continue
                if self.is_blocked(nxt[0], nxt[1], mask) and nxt not in goals:
                    continue
                prev[nxt] = cur
                if nxt in goals:
                    step = nxt
                    while prev[step] != start:
                        step = prev[step]
                    return step
                q.append(nxt)
        return None

    def next_opening_along_north(self, pos: Point, mask: int) -> int | None:
        """Trace greedy shortest path from pos to y == 0 and return the first opening hit."""
        dist = self.dist_north(mask)
        cur = pos
        d_cur = dist[cur[1]][cur[0]]
        if d_cur is None:
            return None
        for _ in range(d_cur):
            if cur in self.opening_index:
                return self.opening_index[cur]
            x, y = cur
            for dx, dy in DIRECTIONS:
                nx, ny = x + dx, y + dy
                if 0 <= ny < self.layout.height and 0 <= nx < self.layout.total_width:
                    dn = dist[ny][nx]
                    if dn is not None and dn == d_cur - 1:
                        cur = (nx, ny)
                        d_cur = dn
                        break
            else:
                break
        return self.opening_index.get(cur)


@dataclass
class MiniJuggernaut:
    pos: Point
    avoid_opening: int | None = None
    last_dir: Point | None = None


@dataclass(frozen=True)
class SimResult:
    won: bool
    reason: str  # "contained", "escaped", "starved", "stalled"
    turns: int
    lp_left: int
    final_mask: int
    plan_name: str
    trace: tuple[str, ...] = ()


def build_strategies() -> list[tuple[str, tuple[int, ...]]]:
    """Candidate fixed sealing sequences (after recruiting Mason)."""
    strategies: list[tuple[str, tuple[int, ...]]] = []
    # Lower 2 openings (2 orders)
    strategies.append(("L1>L2", (0, 1)))
    strategies.append(("L2>L1", (1, 0)))
    # Upper 3 openings (all 6 orders)
    for perm in permutations((2, 3, 4)):
        label = ">".join(OPENING_NAMES[i] for i in perm)
        strategies.append((label, perm))
    # Delay one lower opening, then seal the 3 upper openings (12 orders)
    for low in (0, 1):
        for perm in permutations((2, 3, 4)):
            seq = (low, *perm)
            label = ">".join(OPENING_NAMES[i] for i in seq)
            strategies.append((label, seq))
    return strategies


ALL_STRATEGIES = build_strategies()


def _choose_n_step(
    cache: LayoutCache,
    jug: MiniJuggernaut,
    other_pos: Point,
    player_pos: Point,
    mask: int,
    bump_mode: str,
) -> Point:
    """Compute next position for one Mini-Juggernaut. Never enters player_pos or other_pos."""
    # Clear avoid_opening once N has moved above that opening's row.
    if jug.avoid_opening is not None:
        _, oy = cache.openings[jug.avoid_opening]
        if jug.pos[1] < oy:
            jug.avoid_opening = None

    # Effective mask when N is turning back away from an opening.
    eff_mask = mask
    if jug.avoid_opening is not None:
        alt_mask = mask | (1 << jug.avoid_opening)
        if cache.dist_north(alt_mask)[jug.pos[1]][jug.pos[0]] is not None:
            eff_mask = alt_mask
        else:
            jug.avoid_opening = None

    dist = cache.dist_north(eff_mask)
    d_cur = dist[jug.pos[1]][jug.pos[0]]
    if d_cur is None or d_cur == 0:
        return jug.pos

    # Preferred step from precomputed shortest path.
    preferred: Point | None = None
    x, y = jug.pos
    for dx, dy in DIRECTIONS:
        nx, ny = x + dx, y + dy
        if 0 <= ny < cache.layout.height and 0 <= nx < cache.layout.total_width:
            dn = dist[ny][nx]
            if dn is not None and dn == d_cur - 1:
                preferred = (nx, ny)
                break

    if preferred is None:
        return jug.pos

    # Unobstructed move!
    if preferred != other_pos and preferred != player_pos:
        jug.last_dir = (preferred[0] - x, preferred[1] - y)
        return preferred

    # Touched the other N!
    if preferred == other_pos and bump_mode == "turn_back":
        heading_opening = cache.next_opening_along_north(jug.pos, eff_mask)
        if heading_opening is not None:
            alt_mask = mask | (1 << heading_opening)
            if cache.dist_north(alt_mask)[y][x] is not None:
                jug.avoid_opening = heading_opening
        # Step back opposite to the bump direction (or south / free side).
        bdx, bdy = preferred[0] - x, preferred[1] - y
        retreat_dirs = ((-bdx, -bdy), (0, 1), (-bdy, bdx), (bdy, -bdx))
        for rdx, rdy in retreat_dirs:
            rx, ry = x + rdx, y + rdy
            if (
                not cache.is_blocked(rx, ry, mask)
                and (rx, ry) != other_pos
                and (rx, ry) != player_pos
            ):
                jug.last_dir = (rdx, rdy)
                return (rx, ry)
        return jug.pos

    # Reroute around player / other N.
    alt = cache.dynamic_first_step(
        jug.pos,
        set(cache.north_goals),
        eff_mask,
        extra_blocked={other_pos, player_pos},
    )
    if alt is not None and alt != other_pos and alt != player_pos:
        jug.last_dir = (alt[0] - x, alt[1] - y)
        return alt
    return jug.pos


def _choose_player_step(
    cache: LayoutCache,
    player_pos: Point,
    target_id: int,
    mask: int,
    n_positions: set[Point],
) -> Point | None:
    """One step for the simulated player toward target_id (0..4=opening, 5=mason).
    Note: player may currently be standing on a freshly built barricade cell,
    whose own dist entry is None, so we always inspect adjacent cells' distances."""
    dist = cache.dist_target(mask, target_id)
    x, y = player_pos
    best_step: Point | None = None
    best_d: int | None = None
    for dx, dy in DIRECTIONS:
        nx, ny = x + dx, y + dy
        if 0 <= ny < cache.layout.height and 0 <= nx < cache.layout.total_width:
            dn = dist[ny][nx]
            if dn is not None and (nx, ny) not in n_positions and (best_d is None or dn < best_d):
                best_d = dn
                best_step = (nx, ny)
    if best_step is not None:
        return best_step
    # Fallback dynamic BFS avoiding N cells (only if an N blocked all shortest neighbors).
    target_pt = cache.layout.mason_pos if target_id == 5 else cache.openings[target_id]
    target_mask = mask if target_id == 5 else (mask & ~(1 << target_id))
    step = cache.dynamic_first_step(player_pos, {target_pt}, target_mask, extra_blocked=n_positions)
    if step is not None and step not in n_positions:
        return step
    return None


def render_frame(
    cache: LayoutCache,
    turn: int,
    lp: int,
    player_pos: Point,
    has_mason: bool,
    jugs: list[MiniJuggernaut],
    mask: int,
) -> str:
    grid = [row.copy() for row in cache.base_grid]
    for i, (ox, oy) in enumerate(cache.openings):
        grid[oy][ox] = BARRICADE if (mask & (1 << i)) else "."
    if not has_mason:
        mx, my = cache.layout.mason_pos
        grid[my][mx] = "M"
    for jug in jugs:
        grid[jug.pos[1]][jug.pos[0]] = "N"
    grid[player_pos[1]][player_pos[0]] = "@"
    header = f"turn={turn:2d} LP={lp:3d} mason={'Y' if has_mason else 'N'} mask={mask:05b}"
    return header + "\n" + "\n".join("".join(row) for row in grid)


def simulate(
    cache: LayoutCache,
    n_starts: tuple[Point, Point],
    plan_name: str,
    plan_seq: tuple[int, ...],
    *,
    bump_mode: str = "turn_back",
    record_trace: bool = False,
) -> SimResult:
    layout = cache.layout
    player_pos = layout.player_start
    has_mason = player_pos == layout.mason_pos
    jugs = [MiniJuggernaut(n_starts[0]), MiniJuggernaut(n_starts[1])]
    mask = 0
    lp = LP_INIT
    turn = 0
    plan_idx = 0
    frames: list[str] = []
    if record_trace:
        frames.append(render_frame(cache, turn, lp, player_pos, has_mason, jugs, mask))

    while lp > 0:
        # Advance plan_idx past already-barricaded openings.
        while plan_idx < len(plan_seq) and (mask & (1 << plan_seq[plan_idx])):
            plan_idx += 1

        if not has_mason:
            target_id = 5
        elif plan_idx < len(plan_seq):
            target_id = plan_seq[plan_idx]
        else:
            # Every planned opening is barricaded yet at least one N still has a
            # path north — this fixed plan cannot win.
            return SimResult(False, "plan_exhausted", turn, lp, mask, plan_name, tuple(frames))

        n_positions = {jugs[0].pos, jugs[1].pos}
        nxt = _choose_player_step(cache, player_pos, target_id, mask, n_positions)
        if nxt is None:
            return SimResult(False, "stalled", turn, lp, mask, plan_name, tuple(frames))

        player_pos = nxt
        turn += 1
        lp -= 1

        if not has_mason and player_pos == layout.mason_pos:
            has_mason = True
        elif has_mason:
            idx = cache.opening_index.get(player_pos)
            if idx is not None:
                # Toggle barricade (stage 9 rule); N cannot be on player_pos anyway.
                mask ^= 1 << idx

        # Check clear immediately after player action (before N advances).
        if (
            cache.dist_north(mask)[jugs[0].pos[1]][jugs[0].pos[0]] is None
            and cache.dist_north(mask)[jugs[1].pos[1]][jugs[1].pos[0]] is None
        ):
            if record_trace:
                frames.append(render_frame(cache, turn, lp, player_pos, has_mason, jugs, mask))
            return SimResult(True, "contained", turn, lp, mask, plan_name, tuple(frames))

        # Mini-Juggernauts move on schedule.
        if turn >= layout.start_turn and (turn - layout.start_turn) % layout.move_interval == 0:
            for i in (0, 1):
                other = jugs[1 - i].pos
                jugs[i].pos = _choose_n_step(cache, jugs[i], other, player_pos, mask, bump_mode)
                if jugs[i].pos[1] == 0:
                    if record_trace:
                        frames.append(render_frame(cache, turn, lp, player_pos, has_mason, jugs, mask))
                    return SimResult(False, "escaped", turn, lp, mask, plan_name, tuple(frames))

        if record_trace:
            frames.append(render_frame(cache, turn, lp, player_pos, has_mason, jugs, mask))

    return SimResult(False, "starved", turn, lp, mask, plan_name, tuple(frames))


def sample_n_pairs(
    layout: Layout, count: int, seed: int, min_dx: int = 2, min_row_gap: int = 1,
) -> list[tuple[Point, Point]]:
    """Sample distinct (N1, N2) spawn pairs below lower_y."""
    cells = layout.spawn_cells(min_row_gap=min_row_gap)
    rng = random.Random(seed)
    pairs: list[tuple[Point, Point]] = []
    seen: set[tuple[Point, Point]] = set()
    attempts = 0
    while len(pairs) < count and attempts < count * 30:
        attempts += 1
        a, b = rng.sample(cells, 2)
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) < min_dx:
            continue
        pair = (a, b) if a < b else (b, a)
        if pair in seen:
            continue
        seen.add(pair)
        pairs.append(pair)
    return pairs


@dataclass
class EvalSummary:
    layout: Layout
    total_pairs: int
    solvable: int
    best_fixed_name: str
    best_fixed_wins: int
    l1_only: int
    l2_only: int
    lower_both: int
    upper_only: int
    mixed_only: int
    min_turns: int
    median_turns: int
    max_turns: int
    strategy_wins: Counter[str]
    best_strategy_counts: Counter[str]

    @property
    def solvable_pct(self) -> float:
        return 100.0 * self.solvable / self.total_pairs if self.total_pairs else 0.0

    @property
    def best_fixed_pct(self) -> float:
        return 100.0 * self.best_fixed_wins / self.total_pairs if self.total_pairs else 0.0

    @property
    def score(self) -> float:
        """Heuristic balance score: want high solvability, low single-strategy dominance,
        meaningful L1-vs-L2 AND lower-vs-upper branching, and comfortable LP."""
        if self.solvable == 0:
            return -1000.0
        solv = self.solvable / self.total_pairs
        non_dom = 1.0 - (self.best_fixed_wins / self.total_pairs)
        branch_lr = min(self.l1_only, self.l2_only) / self.total_pairs
        branch_up = (self.upper_only + self.mixed_only) / self.total_pairs
        lp_penalty = max(0.0, (self.max_turns - 95) / 25.0)
        return (
            100.0 * solv
            + 60.0 * non_dom
            + 80.0 * branch_lr
            + 50.0 * min(branch_up, 0.35)
            - 40.0 * lp_penalty
        )


def evaluate_layout(
    layout: Layout, pairs: list[tuple[Point, Point]], *, bump_mode: str = "turn_back",
) -> EvalSummary:
    cache = LayoutCache(layout)
    strategy_wins: Counter[str] = Counter()
    best_strategy_counts: Counter[str] = Counter()
    solvable = 0
    l1_only = 0
    l2_only = 0
    lower_both = 0
    upper_only = 0
    mixed_only = 0
    opt_turns: list[int] = []

    for pair in pairs:
        wins: list[SimResult] = []
        win_names: set[str] = set()
        for name, seq in ALL_STRATEGIES:
            res = simulate(cache, pair, name, seq, bump_mode=bump_mode)
            if res.won:
                wins.append(res)
                win_names.add(name)
                strategy_wins[name] += 1
        if not wins:
            continue
        solvable += 1
        best = min(wins, key=lambda r: r.turns)
        opt_turns.append(best.turns)
        best_strategy_counts[best.plan_name] += 1

        has_l1 = "L1>L2" in win_names
        has_l2 = "L2>L1" in win_names
        has_upper = any(n.startswith("U") for n in win_names)
        if has_l1 and has_l2:
            lower_both += 1
        elif has_l1:
            l1_only += 1
        elif has_l2:
            l2_only += 1
        elif has_upper:
            upper_only += 1
        else:
            mixed_only += 1

    best_fixed_name, best_fixed_wins = (
        strategy_wins.most_common(1)[0] if strategy_wins else ("-", 0)
    )
    opt_turns.sort()
    min_t = opt_turns[0] if opt_turns else 0
    med_t = opt_turns[len(opt_turns) // 2] if opt_turns else 0
    max_t = opt_turns[-1] if opt_turns else 0
    return EvalSummary(
        layout=layout,
        total_pairs=len(pairs),
        solvable=solvable,
        best_fixed_name=best_fixed_name,
        best_fixed_wins=best_fixed_wins,
        l1_only=l1_only,
        l2_only=l2_only,
        lower_both=lower_both,
        upper_only=upper_only,
        mixed_only=mixed_only,
        min_turns=min_t,
        median_turns=med_t,
        max_turns=max_t,
        strategy_wins=strategy_wins,
        best_strategy_counts=best_strategy_counts,
    )


def candidate_layouts() -> list[Layout]:
    """Generate a diverse set of candidate Stage 8 geometries and speeds."""
    layouts: list[Layout] = []
    # Sweep inner_width, partition rows, mason placement, and N move_interval.
    configs = [
        # (tag, w, upper_y, lower_y, u_fracs, l_fracs, player_zone, mason_zone)
        ("w31-midM", 31, 9, 15, (0.20, 0.50, 0.80), (0.33, 0.67), "top", "mid_center"),
        ("w35-midM", 35, 9, 15, (0.18, 0.50, 0.82), (0.32, 0.68), "top", "mid_center"),
        ("w35-wideL", 35, 9, 15, (0.18, 0.50, 0.82), (0.24, 0.76), "top", "mid_center"),
        ("w35-topM", 35, 9, 15, (0.18, 0.50, 0.82), (0.30, 0.70), "top_left", "top_right"),
        ("w39-midM", 39, 9, 15, (0.16, 0.50, 0.84), (0.30, 0.70), "top", "mid_center"),
        ("w39-wideL", 39, 9, 15, (0.16, 0.50, 0.84), (0.22, 0.78), "top", "mid_center"),
        ("w39-low16", 39, 10, 16, (0.16, 0.50, 0.84), (0.26, 0.74), "top", "mid_center"),
        ("w43-wideL", 43, 9, 15, (0.15, 0.50, 0.85), (0.24, 0.76), "top", "mid_center"),
        ("w35-deep", 35, 8, 16, (0.18, 0.50, 0.82), (0.26, 0.74), "top", "mid_center"),
        ("w35-midP", 35, 9, 15, (0.18, 0.50, 0.82), (0.24, 0.76), "mid_left", "mid_right"),
    ]
    height = 22
    for tag, w, uy, ly, u_fr, l_fr, p_zone, m_zone in configs:
        uxs = tuple(max(2, min(w - 1, round(1 + f * (w - 1)))) for f in u_fr)
        lxs = tuple(max(2, min(w - 1, round(1 + f * (w - 1)))) for f in l_fr)
        cx = 1 + w // 2
        if p_zone == "top":
            p_start = (cx, uy // 2)
        elif p_zone == "top_left":
            p_start = (uxs[0], uy // 2)
        else:
            p_start = (lxs[0], (uy + ly) // 2)

        if m_zone == "mid_center":
            m_pos = (cx, (uy + ly) // 2)
        elif m_zone == "top_right":
            m_pos = (uxs[2], uy // 2)
        else:
            m_pos = (lxs[1], (uy + ly) // 2)

        for interval in (2, 3):
            layouts.append(Layout(
                name=f"{tag}-i{interval}",
                inner_width=w,
                height=height,
                upper_y=uy,
                lower_y=ly,
                upper_xs=uxs,  # type: ignore[arg-type]
                lower_xs=lxs,  # type: ignore[arg-type]
                player_start=p_start,
                mason_pos=m_pos,
                move_interval=interval,
                start_turn=interval,
            ))
    return layouts


def print_summary_table(summaries: list[EvalSummary]) -> None:
    print(
        f"{'#':>2} {'Layout':<15} {'Solv%':>6} {'BestFix':<11} {'Fix%':>5} "
        f"{'L1!':>4} {'L2!':>4} {'L12':>4} {'Up!':>4} {'Mix':>4} "
        f"{'Turns(min/med/max)':>18} {'Score':>6}"
    )
    print("-" * 98)
    for idx, s in enumerate(summaries):
        turns_str = f"{s.min_turns}/{s.median_turns}/{s.max_turns}"
        print(
            f"{idx:>2} {s.layout.name:<15} {s.solvable_pct:>5.1f}% "
            f"{s.best_fixed_name:<11} {s.best_fixed_pct:>4.1f}% "
            f"{s.l1_only:>4} {s.l2_only:>4} {s.lower_both:>4} {s.upper_only:>4} {s.mixed_only:>4} "
            f"{turns_str:>18} {s.score:>6.1f}"
        )


def inspect_layout(
    summary: EvalSummary, pairs: list[tuple[Point, Point]], *, bump_mode: str, replay: bool,
) -> None:
    layout = summary.layout
    cache = LayoutCache(layout)
    print(f"\n=== Inspect: {layout.name} (bump_mode={bump_mode}) ===")
    print(
        f"inner_width={layout.inner_width}, height={layout.height}, "
        f"upper_y={layout.upper_y} xs={layout.upper_xs}, "
        f"lower_y={layout.lower_y} xs={layout.lower_xs}"
    )
    print(
        f"player={layout.player_start}, mason={layout.mason_pos}, "
        f"move_interval={layout.move_interval}, start_turn={layout.start_turn}"
    )
    print(render_frame(cache, 0, LP_INIT, layout.player_start, False, [
        MiniJuggernaut(pairs[0][0]), MiniJuggernaut(pairs[0][1]),
    ], 0))

    print("\nTop winning strategies (overall win count):")
    for name, cnt in summary.strategy_wins.most_common(8):
        print(f"  {name:<15}: {cnt:3d}/{summary.total_pairs} ({100*cnt/summary.total_pairs:5.1f}%)")

    print("\nFastest (LP-optimal) strategy distribution:")
    for name, cnt in summary.best_strategy_counts.most_common(8):
        print(f"  {name:<15}: {cnt:3d}/{summary.solvable}")

    # Show concrete examples of each decision type.
    examples: dict[str, tuple[tuple[Point, Point], SimResult, list[str]]] = {}
    for pair in pairs:
        wins = []
        win_names = set()
        for name, seq in ALL_STRATEGIES:
            res = simulate(cache, pair, name, seq, bump_mode=bump_mode)
            if res.won:
                wins.append(res)
                win_names.add(name)
        if not wins:
            if "unsolvable" not in examples:
                fail = simulate(cache, pair, "L1>L2", (0, 1), bump_mode=bump_mode)
                examples["unsolvable"] = (pair, fail, [])
            continue
        best = min(wins, key=lambda r: r.turns)
        has_l1 = "L1>L2" in win_names
        has_l2 = "L2>L1" in win_names
        if has_l1 and not has_l2 and "L1_only" not in examples:
            examples["L1_only"] = (pair, best, sorted(win_names)[:4])
        elif has_l2 and not has_l1 and "L2_only" not in examples:
            examples["L2_only"] = (pair, best, sorted(win_names)[:4])
        elif not has_l1 and not has_l2 and "upper_or_mixed" not in examples:
            examples["upper_or_mixed"] = (pair, best, sorted(win_names)[:4])

    print("\nRepresentative (N1, N2) cases:")
    for label, (pair, best, names) in examples.items():
        print(f"  [{label:<14}] N={pair} -> best={best.plan_name} ({best.turns} turns, LP left={best.lp_left}) wins={names}")

    if replay and examples:
        label, (pair, best, _) = next(iter(examples.items()))
        seq = dict(ALL_STRATEGIES)[best.plan_name]
        traced = simulate(cache, pair, best.plan_name, seq, bump_mode=bump_mode, record_trace=True)
        print(f"\n--- Replay sample [{label}] N={pair} plan={best.plan_name} ({traced.reason}) ---")
        for i in range(0, len(traced.trace), max(1, len(traced.trace) // 6)):
            print(traced.trace[i])
            print()
        if traced.trace:
            print(traced.trace[-1])


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 8 balance experiment")
    parser.add_argument("--pairs", type=int, default=120, help="Number of sampled (N1, N2) pairs")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed for pair sampling")
    parser.add_argument(
        "--bump-mode", choices=("turn_back", "reroute"), default="turn_back",
        help="Behavior when an N touches the other N",
    )
    parser.add_argument(
        "--min-row-gap", type=int, default=1,
        help="Minimum rows below lower_y where N may spawn (1 = anywhere below lower_y)",
    )
    parser.add_argument(
        "--min-n-dist", type=int, default=2,
        help="Minimum Manhattan distance between the two N starting cells",
    )
    parser.add_argument("--inspect", type=int, default=None, help="Rank index to inspect in detail")
    parser.add_argument("--replay", action="store_true", help="Print sample replay frames when inspecting")
    args = parser.parse_args()

    layouts = candidate_layouts()
    summaries: list[EvalSummary] = []
    pairs_by_layout: dict[str, list[tuple[Point, Point]]] = {}
    for layout in layouts:
        pairs = sample_n_pairs(
            layout, args.pairs, args.seed,
            min_dx=args.min_n_dist, min_row_gap=args.min_row_gap,
        )
        pairs_by_layout[layout.name] = pairs
        summaries.append(evaluate_layout(layout, pairs, bump_mode=args.bump_mode))

    summaries.sort(key=lambda s: s.score, reverse=True)
    print(
        f"Bump mode: {args.bump_mode} | pairs={args.pairs} "
        f"| min_row_gap={args.min_row_gap} | min_n_dist={args.min_n_dist}\n"
    )
    print_summary_table(summaries)

    target_idx = 0 if args.inspect is None else args.inspect
    if 0 <= target_idx < len(summaries):
        chosen = summaries[target_idx]
        inspect_layout(
            chosen,
            pairs_by_layout[chosen.layout.name],
            bump_mode=args.bump_mode,
            replay=args.replay,
        )


if __name__ == "__main__":
    main()
