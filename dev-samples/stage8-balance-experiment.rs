//! Fast multi-threaded Stage 8 balance simulator.
//!
//! Models Mason recruitment distance via `player_delay`: the player starts at
//! the post-Mason position with barricade ability active, after `player_delay`
//! turns of initial LP drain and Mini-Juggernaut movement.
//!
//! Build & run:
//!   rustc -O dev-samples/stage8-balance-experiment.rs -o /tmp/stage8-balance-experiment
//!   /tmp/stage8-balance-experiment --pairs 300 --min-row-gap 2 --min-solv 95

use std::env;
use std::thread;
use std::time::Instant;

const WALL: u8 = b'#';
const FLOOR: u8 = b' ';
const INF: u16 = u16::MAX;
const LP_INIT: i32 = 120;
const DIRS: [(isize, isize); 4] = [(0, -1), (-1, 0), (1, 0), (0, 1)]; // N, W, E, S

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum BumpMode {
    TurnBack,
    Reroute,
}

#[derive(Clone, Debug)]
struct Layout {
    name: String,
    inner_width: usize,
    height: usize,
    upper_y: usize,
    lower_y: usize,
    upper_xs: [usize; 3],
    lower_xs: [usize; 2],
    player_start: (usize, usize),
    player_delay: usize,
    move_interval: usize,
    start_turn: usize,
}

impl Layout {
    fn total_width(&self) -> usize {
        self.inner_width + 2
    }

    fn openings(&self) -> [(usize, usize); 5] {
        [
            (self.lower_xs[0], self.lower_y),
            (self.lower_xs[1], self.lower_y),
            (self.upper_xs[0], self.upper_y),
            (self.upper_xs[1], self.upper_y),
            (self.upper_xs[2], self.upper_y),
        ]
    }

    fn make_base_grid(&self) -> Vec<u8> {
        let w = self.total_width();
        let h = self.height;
        let mut grid = vec![FLOOR; w * h];
        for y in 0..h {
            grid[y * w] = WALL;
            grid[y * w + w - 1] = WALL;
        }
        for x in 0..w {
            grid[(h - 1) * w + x] = WALL;
        }
        for x in 1..w - 1 {
            grid[self.upper_y * w + x] = WALL;
            grid[self.lower_y * w + x] = WALL;
        }
        for (ox, oy) in self.openings() {
            grid[oy * w + ox] = FLOOR;
        }
        grid
    }

    fn spawn_cells(&self, min_row_gap: usize) -> Vec<(usize, usize)> {
        let start_y = (self.lower_y + min_row_gap.max(1)).min(self.height - 2);
        let mut cells = Vec::new();
        for y in start_y..self.height - 1 {
            for x in 1..self.total_width() - 1 {
                if (x, y) != self.player_start {
                    cells.push((x, y));
                }
            }
        }
        cells
    }
}

struct LayoutCache {
    layout: Layout,
    w: usize,
    h: usize,
    openings: [(usize, usize); 5],
    opening_idx_grid: Vec<i8>,
    blocked: [Vec<bool>; 32],
    dist_north: [Vec<u16>; 32],
    dist_target: [[Vec<u16>; 5]; 32],
}

impl LayoutCache {
    fn new(layout: Layout) -> Self {
        let w = layout.total_width();
        let h = layout.height;
        let base_grid = layout.make_base_grid();
        let openings = layout.openings();
        let mut opening_idx_grid = vec![-1i8; w * h];
        for (i, &(ox, oy)) in openings.iter().enumerate() {
            opening_idx_grid[oy * w + ox] = i as i8;
        }

        let blocked: [Vec<bool>; 32] = std::array::from_fn(|mask| {
            let mut b: Vec<bool> = base_grid.iter().map(|&c| c == WALL).collect();
            for (i, &(ox, oy)) in openings.iter().enumerate() {
                if (mask & (1 << i)) != 0 {
                    b[oy * w + ox] = true;
                }
            }
            b
        });

        let north_goals: Vec<usize> = (1..w - 1).collect();
        let dist_north: [Vec<u16>; 32] =
            std::array::from_fn(|mask| bfs_multi(&north_goals, &blocked[mask], w, h));

        let dist_target: [[Vec<u16>; 5]; 32] = std::array::from_fn(|mask| {
            std::array::from_fn(|tid| {
                let (tx, ty) = openings[tid];
                let tmask = mask & !(1 << tid);
                bfs_multi(&[ty * w + tx], &blocked[tmask], w, h)
            })
        });

        Self {
            layout,
            w,
            h,
            openings,
            opening_idx_grid,
            blocked,
            dist_north,
            dist_target,
        }
    }

    #[inline]
    fn idx(&self, x: usize, y: usize) -> usize {
        y * self.w + x
    }

    fn dynamic_first_step_north(
        &self,
        start: usize,
        mask: usize,
        extra1: usize,
        extra2: usize,
        buf_prev: &mut [u16],
        buf_q: &mut Vec<usize>,
    ) -> Option<usize> {
        let w = self.w;
        let h = self.h;
        let blocked = &self.blocked[mask];
        buf_prev.fill(INF);
        buf_prev[start] = start as u16;
        buf_q.clear();
        buf_q.push(start);
        let mut head = 0;
        while head < buf_q.len() {
            let cur = buf_q[head];
            head += 1;
            let cx = cur % w;
            let cy = cur / w;
            for (dx, dy) in DIRS {
                let nx = cx as isize + dx;
                let ny = cy as isize + dy;
                if nx < 0 || ny < 0 || nx >= w as isize || ny >= h as isize {
                    continue;
                }
                let nidx = ny as usize * w + nx as usize;
                if buf_prev[nidx] != INF || blocked[nidx] || nidx == extra1 || nidx == extra2 {
                    continue;
                }
                buf_prev[nidx] = cur as u16;
                if ny == 0 {
                    let mut step = nidx;
                    while buf_prev[step] as usize != start {
                        step = buf_prev[step] as usize;
                    }
                    return Some(step);
                }
                buf_q.push(nidx);
            }
        }
        None
    }

    fn dynamic_first_step_goal(
        &self,
        start: usize,
        goal: usize,
        mask: usize,
        extra1: usize,
        extra2: usize,
        buf_prev: &mut [u16],
        buf_q: &mut Vec<usize>,
    ) -> Option<usize> {
        if start == goal {
            return Some(start);
        }
        let w = self.w;
        let h = self.h;
        let blocked = &self.blocked[mask];
        buf_prev.fill(INF);
        buf_prev[start] = start as u16;
        buf_q.clear();
        buf_q.push(start);
        let mut head = 0;
        while head < buf_q.len() {
            let cur = buf_q[head];
            head += 1;
            let cx = cur % w;
            let cy = cur / w;
            for (dx, dy) in DIRS {
                let nx = cx as isize + dx;
                let ny = cy as isize + dy;
                if nx < 0 || ny < 0 || nx >= w as isize || ny >= h as isize {
                    continue;
                }
                let nidx = ny as usize * w + nx as usize;
                if buf_prev[nidx] != INF {
                    continue;
                }
                if nidx != goal && (blocked[nidx] || nidx == extra1 || nidx == extra2) {
                    continue;
                }
                if nidx == extra1 || nidx == extra2 {
                    continue;
                }
                buf_prev[nidx] = cur as u16;
                if nidx == goal {
                    let mut step = nidx;
                    while buf_prev[step] as usize != start {
                        step = buf_prev[step] as usize;
                    }
                    return Some(step);
                }
                buf_q.push(nidx);
            }
        }
        None
    }

    fn next_opening_along_north(&self, start: usize, mask: usize) -> Option<usize> {
        let w = self.w;
        let h = self.h;
        let dist = &self.dist_north[mask];
        let mut cur = start;
        let mut d_cur = dist[cur];
        if d_cur == INF {
            return None;
        }
        for _ in 0..d_cur {
            let oid = self.opening_idx_grid[cur];
            if oid >= 0 {
                return Some(oid as usize);
            }
            let cx = cur % w;
            let cy = cur / w;
            let mut moved = false;
            for (dx, dy) in DIRS {
                let nx = cx as isize + dx;
                let ny = cy as isize + dy;
                if nx >= 0 && ny >= 0 && nx < w as isize && ny < h as isize {
                    let nidx = ny as usize * w + nx as usize;
                    if dist[nidx] == d_cur - 1 {
                        cur = nidx;
                        d_cur -= 1;
                        moved = true;
                        break;
                    }
                }
            }
            if !moved {
                break;
            }
        }
        let oid = self.opening_idx_grid[cur];
        if oid >= 0 {
            Some(oid as usize)
        } else {
            None
        }
    }
}

fn bfs_multi(starts: &[usize], blocked: &[bool], w: usize, h: usize) -> Vec<u16> {
    let mut dist = vec![INF; w * h];
    let mut q = Vec::with_capacity(w * h);
    for &s in starts {
        if !blocked[s] && dist[s] == INF {
            dist[s] = 0;
            q.push(s);
        }
    }
    let mut head = 0;
    while head < q.len() {
        let cur = q[head];
        head += 1;
        let nd = dist[cur] + 1;
        let cx = cur % w;
        let cy = cur / w;
        if cy > 0 {
            let n = cur - w;
            if dist[n] == INF && !blocked[n] {
                dist[n] = nd;
                q.push(n);
            }
        }
        if cx > 0 {
            let n = cur - 1;
            if dist[n] == INF && !blocked[n] {
                dist[n] = nd;
                q.push(n);
            }
        }
        if cx + 1 < w {
            let n = cur + 1;
            if dist[n] == INF && !blocked[n] {
                dist[n] = nd;
                q.push(n);
            }
        }
        if cy + 1 < h {
            let n = cur + w;
            if dist[n] == INF && !blocked[n] {
                dist[n] = nd;
                q.push(n);
            }
        }
    }
    dist
}

#[derive(Clone, Copy)]
struct Strategy {
    name: &'static str,
    seq: &'static [usize],
    kind: u8, // 0=L1>L2, 1=L2>L1, 2=Upper, 3=Mixed
}

const STRATEGIES: [Strategy; 20] = [
    Strategy { name: "L1>L2", seq: &[0, 1], kind: 0 },
    Strategy { name: "L2>L1", seq: &[1, 0], kind: 1 },
    Strategy { name: "U1>U2>U3", seq: &[2, 3, 4], kind: 2 },
    Strategy { name: "U1>U3>U2", seq: &[2, 4, 3], kind: 2 },
    Strategy { name: "U2>U1>U3", seq: &[3, 2, 4], kind: 2 },
    Strategy { name: "U2>U3>U1", seq: &[3, 4, 2], kind: 2 },
    Strategy { name: "U3>U1>U2", seq: &[4, 2, 3], kind: 2 },
    Strategy { name: "U3>U2>U1", seq: &[4, 3, 2], kind: 2 },
    Strategy { name: "L1>U1>U2>U3", seq: &[0, 2, 3, 4], kind: 3 },
    Strategy { name: "L1>U1>U3>U2", seq: &[0, 2, 4, 3], kind: 3 },
    Strategy { name: "L1>U2>U1>U3", seq: &[0, 3, 2, 4], kind: 3 },
    Strategy { name: "L1>U2>U3>U1", seq: &[0, 3, 4, 2], kind: 3 },
    Strategy { name: "L1>U3>U1>U2", seq: &[0, 4, 2, 3], kind: 3 },
    Strategy { name: "L1>U3>U2>U1", seq: &[0, 4, 3, 2], kind: 3 },
    Strategy { name: "L2>U1>U2>U3", seq: &[1, 2, 3, 4], kind: 3 },
    Strategy { name: "L2>U1>U3>U2", seq: &[1, 2, 4, 3], kind: 3 },
    Strategy { name: "L2>U2>U1>U3", seq: &[1, 3, 2, 4], kind: 3 },
    Strategy { name: "L2>U2>U3>U1", seq: &[1, 3, 4, 2], kind: 3 },
    Strategy { name: "L2>U3>U1>U2", seq: &[1, 4, 2, 3], kind: 3 },
    Strategy { name: "L2>U3>U2>U1", seq: &[1, 4, 3, 2], kind: 3 },
];

#[derive(Clone, Copy)]
struct Jug {
    pos: usize,
    avoid_opening: Option<usize>,
}

struct Scratch {
    prev: Vec<u16>,
    q: Vec<usize>,
}

impl Scratch {
    fn new(size: usize) -> Self {
        Self {
            prev: vec![INF; size],
            q: Vec::with_capacity(size),
        }
    }
}

#[derive(Clone, Copy)]
struct SimResult {
    won: bool,
    turns: usize,
    bumped: bool,
}

fn step_jug(
    cache: &LayoutCache,
    jug: &mut Jug,
    other_pos: usize,
    player_pos: usize,
    mask: usize,
    bump_mode: BumpMode,
    scratch: &mut Scratch,
) -> (usize, bool) {
    let w = cache.w;
    let h = cache.h;
    let x = jug.pos % w;
    let y = jug.pos / w;

    if let Some(oid) = jug.avoid_opening {
        if y < cache.openings[oid].1 {
            jug.avoid_opening = None;
        }
    }

    let mut eff_mask = mask;
    if let Some(oid) = jug.avoid_opening {
        let alt_mask = mask | (1 << oid);
        if cache.dist_north[alt_mask][jug.pos] != INF {
            eff_mask = alt_mask;
        } else {
            jug.avoid_opening = None;
        }
    }

    let dist = &cache.dist_north[eff_mask];
    let d_cur = dist[jug.pos];
    if d_cur == INF || d_cur == 0 {
        return (jug.pos, false);
    }

    let mut preferred = None;
    for (dx, dy) in DIRS {
        let nx = x as isize + dx;
        let ny = y as isize + dy;
        if nx >= 0 && ny >= 0 && nx < w as isize && ny < h as isize {
            let nidx = ny as usize * w + nx as usize;
            if dist[nidx] == d_cur - 1 {
                preferred = Some(nidx);
                break;
            }
        }
    }

    let pref = match preferred {
        Some(p) => p,
        None => return (jug.pos, false),
    };

    if pref != other_pos && pref != player_pos {
        return (pref, false);
    }

    let bumped_other = pref == other_pos;
    if bumped_other && bump_mode == BumpMode::TurnBack {
        if let Some(oid) = cache.next_opening_along_north(jug.pos, eff_mask) {
            let alt_mask = mask | (1 << oid);
            if cache.dist_north[alt_mask][jug.pos] != INF {
                jug.avoid_opening = Some(oid);
            }
        }
        let bdx = (pref % w) as isize - x as isize;
        let bdy = (pref / w) as isize - y as isize;
        let retreat_dirs = [(-bdx, -bdy), (0, 1), (-bdy, bdx), (bdy, -bdx)];
        let blocked = &cache.blocked[mask];
        for (rdx, rdy) in retreat_dirs {
            let rx = x as isize + rdx;
            let ry = y as isize + rdy;
            if rx >= 0 && ry >= 0 && rx < w as isize && ry < h as isize {
                let ridx = ry as usize * w + rx as usize;
                if !blocked[ridx] && ridx != other_pos && ridx != player_pos {
                    return (ridx, true);
                }
            }
        }
        return (jug.pos, true);
    }

    if let Some(alt) = cache.dynamic_first_step_north(
        jug.pos,
        eff_mask,
        other_pos,
        player_pos,
        &mut scratch.prev,
        &mut scratch.q,
    ) {
        if alt != other_pos && alt != player_pos {
            return (alt, bumped_other);
        }
    }
    (jug.pos, bumped_other)
}

fn step_player(
    cache: &LayoutCache,
    player_pos: usize,
    target_id: usize,
    mask: usize,
    n0: usize,
    n1: usize,
    scratch: &mut Scratch,
) -> Option<usize> {
    let w = cache.w;
    let h = cache.h;
    let x = player_pos % w;
    let y = player_pos / w;
    let dist = &cache.dist_target[mask][target_id];
    let mut best_step = None;
    let mut best_d = INF;
    for (dx, dy) in DIRS {
        let nx = x as isize + dx;
        let ny = y as isize + dy;
        if nx >= 0 && ny >= 0 && nx < w as isize && ny < h as isize {
            let nidx = ny as usize * w + nx as usize;
            let dn = dist[nidx];
            if dn < best_d && nidx != n0 && nidx != n1 {
                best_d = dn;
                best_step = Some(nidx);
            }
        }
    }
    if best_step.is_some() {
        return best_step;
    }
    let (tx, ty) = cache.openings[target_id];
    let tmask = mask & !(1 << target_id);
    cache.dynamic_first_step_goal(
        player_pos,
        ty * w + tx,
        tmask,
        n0,
        n1,
        &mut scratch.prev,
        &mut scratch.q,
    )
}

fn simulate(
    cache: &LayoutCache,
    n_starts: (usize, usize),
    plan: &[usize],
    bump_mode: BumpMode,
    scratch: &mut Scratch,
) -> SimResult {
    let layout = &cache.layout;
    let mut player_pos = cache.idx(layout.player_start.0, layout.player_start.1);
    let mut jugs = [
        Jug { pos: n_starts.0, avoid_opening: None },
        Jug { pos: n_starts.1, avoid_opening: None },
    ];
    let mut mask: usize = 0;
    let mut lp: i32 = LP_INIT;
    let mut turn: usize = 0;
    let mut plan_idx: usize = 0;
    let mut bumped = false;

    // Phase 1: initial delay (models walking to Mason).
    // During these turns the player is not on the partition/lower area, so we pass
    // an out-of-band sentinel for player_pos while N advances.
    let sentinel = usize::MAX;
    for _ in 0..layout.player_delay {
        turn += 1;
        lp -= 1;
        if lp <= 0 {
            return SimResult { won: false, turns: turn, bumped };
        }
        if turn >= layout.start_turn && (turn - layout.start_turn) % layout.move_interval == 0 {
            for i in 0..2 {
                let other = jugs[1 - i].pos;
                let (npos, b) =
                    step_jug(cache, &mut jugs[i], other, sentinel, mask, bump_mode, scratch);
                jugs[i].pos = npos;
                bumped |= b;
                if jugs[i].pos / cache.w == 0 {
                    return SimResult { won: false, turns: turn, bumped };
                }
            }
        }
    }

    // Phase 2: player moves from start_pos with barricade ability active.
    while lp > 0 {
        while plan_idx < plan.len() && (mask & (1 << plan[plan_idx])) != 0 {
            plan_idx += 1;
        }
        if plan_idx >= plan.len() {
            return SimResult { won: false, turns: turn, bumped };
        }
        let target_id = plan[plan_idx];
        let nxt = match step_player(
            cache,
            player_pos,
            target_id,
            mask,
            jugs[0].pos,
            jugs[1].pos,
            scratch,
        ) {
            Some(p) => p,
            None => return SimResult { won: false, turns: turn, bumped },
        };

        player_pos = nxt;
        turn += 1;
        lp -= 1;

        let oid = cache.opening_idx_grid[player_pos];
        if oid >= 0 {
            mask ^= 1 << (oid as usize);
        }

        // Clear check immediately after player action.
        if cache.dist_north[mask][jugs[0].pos] == INF && cache.dist_north[mask][jugs[1].pos] == INF
        {
            return SimResult { won: true, turns: turn, bumped };
        }

        // Mini-Juggernauts move on schedule.
        if turn >= layout.start_turn && (turn - layout.start_turn) % layout.move_interval == 0 {
            for i in 0..2 {
                let other = jugs[1 - i].pos;
                let (npos, b) =
                    step_jug(cache, &mut jugs[i], other, player_pos, mask, bump_mode, scratch);
                jugs[i].pos = npos;
                bumped |= b;
                if jugs[i].pos / cache.w == 0 {
                    return SimResult { won: false, turns: turn, bumped };
                }
            }
        }
    }

    SimResult { won: false, turns: turn, bumped }
}

// Deterministic xorshift64* RNG (no external crates).
struct Rng(u64);
impl Rng {
    fn next_u64(&mut self) -> u64 {
        let mut x = self.0;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        self.0 = x;
        x.wrapping_mul(0x2545F4914F6CDD1D)
    }
    fn gen_range(&mut self, n: usize) -> usize {
        (self.next_u64() as usize) % n
    }
}

fn sample_pairs(
    layout: &Layout,
    count: usize,
    seed: u64,
    min_row_gap: usize,
    min_n_dist: usize,
    max_n_dx: usize,
) -> Vec<((usize, usize), (usize, usize))> {
    let cells = layout.spawn_cells(min_row_gap);
    if cells.len() < 2 {
        return Vec::new();
    }
    let mut valid_all = Vec::new();
    for i in 0..cells.len() {
        for j in (i + 1)..cells.len() {
            let a = cells[i];
            let b = cells[j];
            let dist = a.0.abs_diff(b.0) + a.1.abs_diff(b.1);
            if dist >= min_n_dist && a.0.abs_diff(b.0) <= max_n_dx {
                valid_all.push((a, b));
            }
        }
    }
    if valid_all.len() <= count {
        return valid_all;
    }

    let mut rng = Rng(seed ^ 0x9E3779B97F4A7C15);
    // Partial Fisher-Yates shuffle to pick `count` distinct pairs uniformly.
    let n = valid_all.len();
    for i in 0..count {
        let j = i + rng.gen_range(n - i);
        valid_all.swap(i, j);
    }
    valid_all.truncate(count);
    valid_all
}

struct EvalSummary {
    layout: Layout,
    total_pairs: usize,
    solvable: usize,
    best_fixed_idx: usize,
    best_fixed_wins: usize,
    l1_only: usize,
    l2_only: usize,
    _lower_both: usize,
    upper_only: usize,
    mixed_only: usize,
    any_upper: usize,
    any_lower: usize,
    lower_req: usize, // lower wins AND NO upper-only strategy wins
    bumped_games: usize,
    min_turns: usize,
    med_turns: usize,
    max_turns: usize,
    strat_wins: [usize; 20],
    best_strat_counts: [usize; 20],
    score: f64,
}

impl EvalSummary {
    fn solv_pct(&self) -> f64 {
        100.0 * self.solvable as f64 / self.total_pairs.max(1) as f64
    }
    fn fix_pct(&self) -> f64 {
        100.0 * self.best_fixed_wins as f64 / self.total_pairs.max(1) as f64
    }
}

fn evaluate(
    layout: Layout,
    pair_count: usize,
    seed: u64,
    min_row_gap: usize,
    min_n_dist: usize,
    max_n_dx: usize,
    bump_mode: BumpMode,
) -> EvalSummary {
    let pairs = sample_pairs(&layout, pair_count, seed, min_row_gap, min_n_dist, max_n_dx);
    let cache = LayoutCache::new(layout.clone());
    let mut scratch = Scratch::new(cache.w * cache.h);

    let mut strat_wins = [0usize; 20];
    let mut best_strat_counts = [0usize; 20];
    let mut solvable = 0usize;
    let mut l1_only = 0usize;
    let mut l2_only = 0usize;
    let mut lower_both = 0usize;
    let mut upper_only = 0usize;
    let mut mixed_only = 0usize;
    let mut any_upper = 0usize;
    let mut any_lower = 0usize;
    let mut lower_req = 0usize;
    let mut bumped_games = 0usize;
    let mut opt_turns = Vec::with_capacity(pairs.len());

    for &(a, b) in &pairs {
        let na = cache.idx(a.0, a.1);
        let nb = cache.idx(b.0, b.1);
        let mut best_t = usize::MAX;
        let mut best_s = 0usize;
        let mut has_l1 = false;
        let mut has_l2 = false;
        let mut has_upper = false;
        let mut any_win = false;
        let mut pair_bumped = false;

        for (si, st) in STRATEGIES.iter().enumerate() {
            let res = simulate(&cache, (na, nb), st.seq, bump_mode, &mut scratch);
            pair_bumped |= res.bumped;
            if res.won {
                any_win = true;
                strat_wins[si] += 1;
                if res.turns < best_t {
                    best_t = res.turns;
                    best_s = si;
                }
                match st.kind {
                    0 => has_l1 = true,
                    1 => has_l2 = true,
                    2 => has_upper = true,
                    _ => {}
                }
            }
        }
        if pair_bumped {
            bumped_games += 1;
        }
        if !any_win {
            continue;
        }
        solvable += 1;
        opt_turns.push(best_t);
        best_strat_counts[best_s] += 1;
        let has_lower = has_l1 || has_l2;
        if has_upper {
            any_upper += 1;
        }
        if has_lower {
            any_lower += 1;
        }
        if has_lower && !has_upper {
            lower_req += 1;
        }
        if has_l1 && has_l2 {
            lower_both += 1;
        } else if has_l1 {
            l1_only += 1;
        } else if has_l2 {
            l2_only += 1;
        } else if has_upper {
            upper_only += 1;
        } else {
            mixed_only += 1;
        }
    }

    let mut best_fixed_idx = 0usize;
    let mut best_fixed_wins = 0usize;
    for (i, &w) in strat_wins.iter().enumerate() {
        if w > best_fixed_wins {
            best_fixed_wins = w;
            best_fixed_idx = i;
        }
    }

    opt_turns.sort_unstable();
    let (min_t, med_t, max_t) = if opt_turns.is_empty() {
        (0, 0, 0)
    } else {
        (opt_turns[0], opt_turns[opt_turns.len() / 2], *opt_turns.last().unwrap())
    };

    let total = pairs.len().max(1) as f64;
    let score = if solvable == 0 {
        -1000.0
    } else {
        let solv = solvable as f64 / total;
        let non_dom = 1.0 - (best_fixed_wins as f64 / total);
        let branch_lr = (l1_only.min(l2_only) as f64) / total;
        let branch_up = ((upper_only + mixed_only) as f64) / total;
        let lp_pen = ((max_t as f64 - 90.0).max(0.0)) / 30.0;
        // Heavily reward near-100% solvability + low single-strategy dominance + balanced branching.
        140.0 * solv
            + 80.0 * non_dom
            + 90.0 * branch_lr
            + 50.0 * branch_up.min(0.40)
            - 40.0 * lp_pen
    };

    EvalSummary {
        layout,
        total_pairs: pairs.len(),
        solvable,
        best_fixed_idx,
        best_fixed_wins,
        l1_only,
        l2_only,
        _lower_both: lower_both,
        upper_only,
        mixed_only,
        any_upper,
        any_lower,
        lower_req,
        bumped_games,
        min_turns: min_t,
        med_turns: med_t,
        max_turns: max_t,
        strat_wins,
        best_strat_counts,
        score,
    }
}

#[derive(Clone, Debug)]
struct RealLayout {
    name: String,
    layout: Layout,
    mason_pos: (usize, usize),
}

fn simulate_real_mason(
    cache: &LayoutCache,
    mason_idx: usize,
    dist_mason: &[u16],
    n_starts: (usize, usize),
    plan: &[usize],
    bump_mode: BumpMode,
    scratch: &mut Scratch,
) -> SimResult {
    let layout = &cache.layout;
    let mut player_pos = cache.idx(layout.player_start.0, layout.player_start.1);
    let mut has_mason = player_pos == mason_idx;
    let mut jugs = [
        Jug { pos: n_starts.0, avoid_opening: None },
        Jug { pos: n_starts.1, avoid_opening: None },
    ];
    let mut mask: usize = 0;
    let mut lp: i32 = LP_INIT;
    let mut turn: usize = 0;
    let mut plan_idx: usize = 0;
    let mut bumped = false;

    while lp > 0 {
        let nxt = if !has_mason {
            // Walk shortest path to Mason (before Mason joins, mask == 0).
            let w = cache.w;
            let h = cache.h;
            let x = player_pos % w;
            let y = player_pos / w;
            let mut best_step = None;
            let mut best_d = INF;
            for (dx, dy) in DIRS {
                let nx = x as isize + dx;
                let ny = y as isize + dy;
                if nx >= 0 && ny >= 0 && nx < w as isize && ny < h as isize {
                    let nidx = ny as usize * w + nx as usize;
                    let dn = dist_mason[nidx];
                    if dn < best_d && nidx != jugs[0].pos && nidx != jugs[1].pos {
                        best_d = dn;
                        best_step = Some(nidx);
                    }
                }
            }
            match best_step {
                Some(p) => p,
                None => return SimResult { won: false, turns: turn, bumped },
            }
        } else {
            while plan_idx < plan.len() && (mask & (1 << plan[plan_idx])) != 0 {
                plan_idx += 1;
            }
            if plan_idx >= plan.len() {
                return SimResult { won: false, turns: turn, bumped };
            }
            match step_player(
                cache,
                player_pos,
                plan[plan_idx],
                mask,
                jugs[0].pos,
                jugs[1].pos,
                scratch,
            ) {
                Some(p) => p,
                None => return SimResult { won: false, turns: turn, bumped },
            }
        };

        player_pos = nxt;
        turn += 1;
        lp -= 1;

        if !has_mason {
            if player_pos == mason_idx {
                has_mason = true;
            }
        } else {
            let oid = cache.opening_idx_grid[player_pos];
            if oid >= 0 {
                mask ^= 1 << (oid as usize);
            }
        }

        if cache.dist_north[mask][jugs[0].pos] == INF && cache.dist_north[mask][jugs[1].pos] == INF
        {
            return SimResult { won: true, turns: turn, bumped };
        }

        if turn >= layout.start_turn && (turn - layout.start_turn) % layout.move_interval == 0 {
            for i in 0..2 {
                let other = jugs[1 - i].pos;
                let (npos, b) =
                    step_jug(cache, &mut jugs[i], other, player_pos, mask, bump_mode, scratch);
                jugs[i].pos = npos;
                bumped |= b;
                if jugs[i].pos / cache.w == 0 {
                    return SimResult { won: false, turns: turn, bumped };
                }
            }
        }
    }

    SimResult { won: false, turns: turn, bumped }
}

fn verify_real_layout(
    rl: &RealLayout,
    min_row_gap: usize,
    min_n_dist: usize,
    max_n_dx: usize,
    bump_mode: BumpMode,
) -> (EvalSummary, Vec<((usize, usize), (usize, usize))>) {
    let cells = rl.layout.spawn_cells(min_row_gap);
    let mut all_pairs = Vec::new();
    for i in 0..cells.len() {
        for j in (i + 1)..cells.len() {
            let a = cells[i];
            let b = cells[j];
            if a.0.abs_diff(b.0) + a.1.abs_diff(b.1) >= min_n_dist
                && a.0.abs_diff(b.0) <= max_n_dx
            {
                all_pairs.push((a, b));
            }
        }
    }
    let cache = LayoutCache::new(rl.layout.clone());
    let mason_idx = cache.idx(rl.mason_pos.0, rl.mason_pos.1);
    let dist_mason = bfs_multi(&[mason_idx], &cache.blocked[0], cache.w, cache.h);
    let mut scratch = Scratch::new(cache.w * cache.h);

    let mut strat_wins = [0usize; 20];
    let mut best_strat_counts = [0usize; 20];
    let mut solvable = 0usize;
    let mut l1_only = 0usize;
    let mut l2_only = 0usize;
    let mut lower_both = 0usize;
    let mut upper_only = 0usize;
    let mut mixed_only = 0usize;
    let mut any_upper = 0usize;
    let mut any_lower = 0usize;
    let mut lower_req = 0usize;
    let mut bumped_games = 0usize;
    let mut opt_turns = Vec::with_capacity(all_pairs.len());
    let mut unsolvable_samples = Vec::new();

    for &(a, b) in &all_pairs {
        let na = cache.idx(a.0, a.1);
        let nb = cache.idx(b.0, b.1);
        let mut best_t = usize::MAX;
        let mut best_s = 0usize;
        let mut has_l1 = false;
        let mut has_l2 = false;
        let mut has_upper = false;
        let mut any_win = false;
        let mut pair_bumped = false;

        for (si, st) in STRATEGIES.iter().enumerate() {
            let res =
                simulate_real_mason(&cache, mason_idx, &dist_mason, (na, nb), st.seq, bump_mode, &mut scratch);
            pair_bumped |= res.bumped;
            if res.won {
                any_win = true;
                strat_wins[si] += 1;
                if res.turns < best_t {
                    best_t = res.turns;
                    best_s = si;
                }
                match st.kind {
                    0 => has_l1 = true,
                    1 => has_l2 = true,
                    2 => has_upper = true,
                    _ => {}
                }
            }
        }
        if pair_bumped {
            bumped_games += 1;
        }
        if !any_win {
            if unsolvable_samples.len() < 8 {
                unsolvable_samples.push((a, b));
            }
            continue;
        }
        solvable += 1;
        opt_turns.push(best_t);
        best_strat_counts[best_s] += 1;
        let has_lower = has_l1 || has_l2;
        if has_upper {
            any_upper += 1;
        }
        if has_lower {
            any_lower += 1;
        }
        if has_lower && !has_upper {
            lower_req += 1;
        }
        if has_l1 && has_l2 {
            lower_both += 1;
        } else if has_l1 {
            l1_only += 1;
        } else if has_l2 {
            l2_only += 1;
        } else if has_upper {
            upper_only += 1;
        } else {
            mixed_only += 1;
        }
    }

    let mut best_fixed_idx = 0usize;
    let mut best_fixed_wins = 0usize;
    for (i, &w) in strat_wins.iter().enumerate() {
        if w > best_fixed_wins {
            best_fixed_wins = w;
            best_fixed_idx = i;
        }
    }
    opt_turns.sort_unstable();
    let (min_t, med_t, max_t) = if opt_turns.is_empty() {
        (0, 0, 0)
    } else {
        (opt_turns[0], opt_turns[opt_turns.len() / 2], *opt_turns.last().unwrap())
    };
    let summary = EvalSummary {
        layout: rl.layout.clone(),
        total_pairs: all_pairs.len(),
        solvable,
        best_fixed_idx,
        best_fixed_wins,
        l1_only,
        l2_only,
        _lower_both: lower_both,
        upper_only,
        mixed_only,
        any_upper,
        any_lower,
        lower_req,
        bumped_games,
        min_turns: min_t,
        med_turns: med_t,
        max_turns: max_t,
        strat_wins,
        best_strat_counts,
        score: 0.0,
    };
    (summary, unsolvable_samples)
}

fn print_ascii_real(rl: &RealLayout) {
    let w = rl.layout.total_width();
    let mut grid = rl.layout.make_base_grid();
    for (ox, oy) in rl.layout.openings() {
        grid[oy * w + ox] = b'.';
    }
    grid[rl.mason_pos.1 * w + rl.mason_pos.0] = b'M';
    grid[rl.layout.player_start.1 * w + rl.layout.player_start.0] = b'@';
    for y in 0..rl.layout.height {
        let row = &grid[y * w..(y + 1) * w];
        println!("{}", std::str::from_utf8(row).unwrap());
    }
}

fn run_step2(min_row_gap: usize, min_n_dist: usize, max_n_dx: usize, bump_mode: BumpMode) {
    let candidates = vec![
        // Candidate A: w47, upper_y=9 [7,24,41], lower_y=15 [11,37], Mason at (24,13), dist=6
        RealLayout {
            name: "A1: w47 player=(24,7)  mason=(24,13) [d=6, north->mid]".into(),
            layout: Layout {
                name: "A1".into(),
                inner_width: 47,
                height: 22,
                upper_y: 9,
                lower_y: 15,
                upper_xs: [7, 24, 41],
                lower_xs: [11, 37],
                player_start: (24, 7),
                player_delay: 0,
                move_interval: 3,
                start_turn: 3,
            },
            mason_pos: (24, 13),
        },
        RealLayout {
            name: "A2: w47 player=(18,13) mason=(24,13) [d=6, mid-west]".into(),
            layout: Layout {
                name: "A2".into(),
                inner_width: 47,
                height: 22,
                upper_y: 9,
                lower_y: 15,
                upper_xs: [7, 24, 41],
                lower_xs: [11, 37],
                player_start: (18, 13),
                player_delay: 0,
                move_interval: 3,
                start_turn: 3,
            },
            mason_pos: (24, 13),
        },
        // Candidate B (d=2): w59, upper_y=9 [10,30,50], lower_y=15 [14,46], Mason at (30,13), dist=2
        RealLayout {
            name: "B1: w59 player=(30,11) mason=(30,13) [d=2, mid-north]".into(),
            layout: Layout {
                name: "B1".into(),
                inner_width: 59,
                height: 22,
                upper_y: 9,
                lower_y: 15,
                upper_xs: [10, 30, 50],
                lower_xs: [14, 46],
                player_start: (30, 11),
                player_delay: 0,
                move_interval: 3,
                start_turn: 3,
            },
            mason_pos: (30, 13),
        },
        // Candidate B (d=4): w59, upper_y=9 [10,30,50], lower_y=15 [14,46], Mason at (30,11), dist=4
        RealLayout {
            name: "B2: w59 player=(30,7)  mason=(30,11) [d=4, north->mid]".into(),
            layout: Layout {
                name: "B2".into(),
                inner_width: 59,
                height: 22,
                upper_y: 9,
                lower_y: 15,
                upper_xs: [10, 30, 50],
                lower_xs: [14, 46],
                player_start: (30, 7),
                player_delay: 0,
                move_interval: 3,
                start_turn: 3,
            },
            mason_pos: (30, 11),
        },
    ];

    let t0 = Instant::now();
    let results: Vec<(RealLayout, EvalSummary, Vec<((usize, usize), (usize, usize))>)> =
        thread::scope(|s| {
            let handles: Vec<_> = candidates
                .into_iter()
                .map(|rl| {
                    s.spawn(move || {
                        let (sum, uns) =
                            verify_real_layout(&rl, min_row_gap, min_n_dist, max_n_dx, bump_mode);
                        (rl, sum, uns)
                    })
                })
                .collect();
            handles.into_iter().map(|h| h.join().unwrap()).collect()
        });

    println!(
        "=== Step 2: Real (player_start, mason_pos) Exhaustive Verification ({:.2}s) ===",
        t0.elapsed().as_secs_f64()
    );
    println!("Params: bump_mode={bump_mode:?}, min_row_gap={min_row_gap}, min_n_dist={min_n_dist}, max_n_dx={max_n_dx}\n");

    for (rl, v, uns) in &results {
        println!("--- {} ---", rl.name);
        let _bmp_pct = 100.0 * v.bumped_games as f64 / v.total_pairs.max(1) as f64;
        println!(
            "Solvable: {}/{} ({:.2}%) | AnyUpper={:.1}% AnyLower={:.1}% | LowReq={} ({:.1}%) UpReq={} ({:.1}%) Mix={} | BestFix: {} ({:.1}%) | Turns={}/{}/{}",
            v.solvable,
            v.total_pairs,
            v.solv_pct(),
            100.0 * v.any_upper as f64 / v.total_pairs.max(1) as f64,
            100.0 * v.any_lower as f64 / v.total_pairs.max(1) as f64,
            v.lower_req,
            100.0 * v.lower_req as f64 / v.total_pairs.max(1) as f64,
            v.upper_only,
            100.0 * v.upper_only as f64 / v.total_pairs.max(1) as f64,
            v.mixed_only,
            STRATEGIES[v.best_fixed_idx].name,
            v.fix_pct(),
            v.min_turns,
            v.med_turns,
            v.max_turns,
        );
        print_ascii_real(rl);
        let mut bc: Vec<(usize, usize)> = v.best_strat_counts.iter().copied().enumerate().collect();
        bc.sort_by(|a, b| b.1.cmp(&a.1));
        print!("LP-optimal split: ");
        for &(si, cnt) in bc.iter().take(5) {
            if cnt == 0 {
                continue;
            }
            print!(
                "{}={} ({:.1}%)  ",
                STRATEGIES[si].name,
                cnt,
                100.0 * cnt as f64 / v.solvable.max(1) as f64
            );
        }
        println!();
        if !uns.is_empty() {
            println!("Unsolvable samples: {:?}", uns);
        }
        println!();
    }
}

fn generate_dual_search() -> Vec<Layout> {
    let mut layouts = Vec::new();
    let height = 22usize;

    // Make Cost(Upper) - Cost(Lower) > ExtraTime(N: lower -> upper)
    // so BOTH LowReq (upper-only fails!) AND UpReq (lower-only fails!) are substantial.
    let widths = [43usize, 47, 51, 55, 59, 63];
    let partitions = [
        (10usize, 13usize), (10, 14), (11, 14), (11, 15),
        (12, 15), (12, 16), (9, 13), (9, 14), (10, 15),
    ];
    let opening_profiles: [(&str, [f64; 3], [f64; 2]); 6] = [
        ("u06_l40", [0.06, 0.50, 0.94], [0.40, 0.60]),
        ("u06_l36", [0.06, 0.50, 0.94], [0.36, 0.64]),
        ("u06_l32", [0.06, 0.50, 0.94], [0.32, 0.68]),
        ("u08_l38", [0.08, 0.50, 0.92], [0.38, 0.62]),
        ("u08_l34", [0.08, 0.50, 0.92], [0.34, 0.66]),
        ("u10_l36", [0.10, 0.50, 0.90], [0.36, 0.64]),
    ];
    let delays = [0usize, 2, 4, 6, 8, 10];
    let start_modes = [("loM", 1i8), ("mid", 0)];

    for &w in &widths {
        for &(uy, ly) in &partitions {
            for &(oprof, ufr, lfr) in &opening_profiles {
                let uxs = [
                    (1.0 + ufr[0] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + ufr[1] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + ufr[2] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                ];
                let lxs = [
                    (1.0 + lfr[0] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + lfr[1] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                ];
                if uxs[0] >= uxs[1] || uxs[1] >= uxs[2] || lxs[0] >= lxs[1] {
                    continue;
                }
                let cx = 1 + w / 2;
                let mid_y = (uy + ly) / 2;
                for &(stag, yoff) in &start_modes {
                    let py = (mid_y as isize + yoff as isize)
                        .clamp((uy + 1) as isize, (ly - 1) as isize) as usize;
                    for &delay in &delays {
                        layouts.push(Layout {
                            name: format!("w{w}-y{uy}_{ly}-{oprof}-{stag}-d{delay}-i3"),
                            inner_width: w,
                            height,
                            upper_y: uy,
                            lower_y: ly,
                            upper_xs: uxs,
                            lower_xs: lxs,
                            player_start: (cx, py),
                            player_delay: delay,
                            move_interval: 3,
                            start_turn: 3,
                        });
                    }
                }
            }
        }
    }
    layouts
}

fn generate_100_search() -> Vec<Layout> {
    let mut layouts = Vec::new();
    let height = 22usize;

    let widths = [31usize, 35, 39, 43, 47];
    let partitions = [
        (7usize, 14usize), (8, 14), (8, 15), (9, 15), (9, 16), (10, 16),
    ];
    // Explore narrow-L, standard-L, wide-L, and inverted (L outside U) opening geometries.
    let opening_profiles: [(&str, [f64; 3], [f64; 2]); 9] = [
        ("u14_l40", [0.14, 0.50, 0.86], [0.40, 0.60]),
        ("u14_l36", [0.14, 0.50, 0.86], [0.36, 0.64]),
        ("u14_l32", [0.14, 0.50, 0.86], [0.32, 0.68]),
        ("u18_l38", [0.18, 0.50, 0.82], [0.38, 0.62]),
        ("u18_l32", [0.18, 0.50, 0.82], [0.32, 0.68]),
        ("u16_l26", [0.16, 0.50, 0.84], [0.26, 0.74]),
        ("u22_l16", [0.22, 0.50, 0.78], [0.16, 0.84]),
        ("u24_l14", [0.24, 0.50, 0.76], [0.14, 0.86]),
        ("u10_l34", [0.10, 0.50, 0.90], [0.34, 0.66]),
    ];
    let delays = [0usize, 2, 4, 6, 8, 10];
    let start_modes = [("mid", 0i8), ("upM", -1), ("loM", 1)];

    for &w in &widths {
        for &(uy, ly) in &partitions {
            for &(oprof, ufr, lfr) in &opening_profiles {
                let uxs = [
                    (1.0 + ufr[0] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + ufr[1] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + ufr[2] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                ];
                let lxs = [
                    (1.0 + lfr[0] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + lfr[1] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                ];
                if uxs[0] >= uxs[1] || uxs[1] >= uxs[2] || lxs[0] >= lxs[1] {
                    continue;
                }
                let cx = 1 + w / 2;
                let mid_y = (uy + ly) / 2;
                for &(stag, yoff) in &start_modes {
                    let py = (mid_y as isize + yoff as isize)
                        .clamp((uy + 1) as isize, (ly - 1) as isize) as usize;
                    for &delay in &delays {
                        layouts.push(Layout {
                            name: format!("w{w}-y{uy}_{ly}-{oprof}-{stag}-d{delay}-i3"),
                            inner_width: w,
                            height,
                            upper_y: uy,
                            lower_y: ly,
                            upper_xs: uxs,
                            lower_xs: lxs,
                            player_start: (cx, py),
                            player_delay: delay,
                            move_interval: 3,
                            start_turn: 3,
                        });
                    }
                }
            }
        }
    }
    layouts
}

fn generate_refine_i3() -> Vec<Layout> {
    let mut layouts = Vec::new();
    let height = 22usize;

    let widths = [39usize, 43, 47, 51, 55, 59];
    let partitions = [
        (6usize, 13usize), (7, 13), (7, 14), (8, 14), (8, 15), (9, 15),
    ];
    // Finer opening profiles: (tag, [u1, u2, u3] fracs, [l1, l2] fracs)
    let opening_profiles: [(&str, [f64; 3], [f64; 2]); 6] = [
        ("u18_l32", [0.18, 0.50, 0.82], [0.32, 0.68]),
        ("u16_l26", [0.16, 0.50, 0.84], [0.26, 0.74]),
        ("u16_l22", [0.16, 0.50, 0.84], [0.22, 0.78]),
        ("u12_l26", [0.12, 0.50, 0.88], [0.26, 0.74]),
        ("u12_l22", [0.12, 0.50, 0.88], [0.22, 0.78]),
        ("u08_l24", [0.08, 0.50, 0.92], [0.24, 0.76]),
    ];
    let delays = [0usize, 2, 4, 6, 8, 10, 12];
    let start_modes = [("mid", 0i8), ("upM", -1), ("loM", 1)];

    for &w in &widths {
        for &(uy, ly) in &partitions {
            for &(oprof, ufr, lfr) in &opening_profiles {
                let uxs = [
                    (1.0 + ufr[0] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + ufr[1] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + ufr[2] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                ];
                let lxs = [
                    (1.0 + lfr[0] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + lfr[1] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                ];
                if uxs[0] >= uxs[1] || uxs[1] >= uxs[2] || lxs[0] >= lxs[1] {
                    continue;
                }
                let cx = 1 + w / 2;
                let mid_y = (uy + ly) / 2;
                for &(stag, yoff) in &start_modes {
                    let py = (mid_y as isize + yoff as isize)
                        .clamp((uy + 1) as isize, (ly - 1) as isize) as usize;
                    for &delay in &delays {
                        layouts.push(Layout {
                            name: format!("w{w}-y{uy}_{ly}-{oprof}-{stag}-d{delay}-i3"),
                            inner_width: w,
                            height,
                            upper_y: uy,
                            lower_y: ly,
                            upper_xs: uxs,
                            lower_xs: lxs,
                            player_start: (cx, py),
                            player_delay: delay,
                            move_interval: 3,
                            start_turn: 3,
                        });
                    }
                }
            }
        }
    }
    layouts
}

fn exhaustive_verify(
    layout: &Layout,
    min_row_gap: usize,
    min_n_dist: usize,
    max_n_dx: usize,
    bump_mode: BumpMode,
) -> (EvalSummary, Vec<((usize, usize), (usize, usize))>) {
    let cells = layout.spawn_cells(min_row_gap);
    let mut all_pairs = Vec::new();
    for i in 0..cells.len() {
        for j in (i + 1)..cells.len() {
            let a = cells[i];
            let b = cells[j];
            if a.0.abs_diff(b.0) + a.1.abs_diff(b.1) >= min_n_dist
                && a.0.abs_diff(b.0) <= max_n_dx
            {
                all_pairs.push((a, b));
            }
        }
    }
    let cache = LayoutCache::new(layout.clone());
    let mut scratch = Scratch::new(cache.w * cache.h);
    let mut strat_wins = [0usize; 20];
    let mut best_strat_counts = [0usize; 20];
    let mut solvable = 0usize;
    let mut l1_only = 0usize;
    let mut l2_only = 0usize;
    let mut lower_both = 0usize;
    let mut upper_only = 0usize;
    let mut mixed_only = 0usize;
    let mut any_upper = 0usize;
    let mut any_lower = 0usize;
    let mut lower_req = 0usize;
    let mut bumped_games = 0usize;
    let mut opt_turns = Vec::with_capacity(all_pairs.len());
    let mut unsolvable_samples = Vec::new();

    for &(a, b) in &all_pairs {
        let na = cache.idx(a.0, a.1);
        let nb = cache.idx(b.0, b.1);
        let mut best_t = usize::MAX;
        let mut best_s = 0usize;
        let mut has_l1 = false;
        let mut has_l2 = false;
        let mut has_upper = false;
        let mut any_win = false;
        let mut pair_bumped = false;

        for (si, st) in STRATEGIES.iter().enumerate() {
            let res = simulate(&cache, (na, nb), st.seq, bump_mode, &mut scratch);
            pair_bumped |= res.bumped;
            if res.won {
                any_win = true;
                strat_wins[si] += 1;
                if res.turns < best_t {
                    best_t = res.turns;
                    best_s = si;
                }
                match st.kind {
                    0 => has_l1 = true,
                    1 => has_l2 = true,
                    2 => has_upper = true,
                    _ => {}
                }
            }
        }
        if pair_bumped {
            bumped_games += 1;
        }
        if !any_win {
            if unsolvable_samples.len() < 8 {
                unsolvable_samples.push((a, b));
            }
            continue;
        }
        solvable += 1;
        opt_turns.push(best_t);
        best_strat_counts[best_s] += 1;
        let has_lower = has_l1 || has_l2;
        if has_upper {
            any_upper += 1;
        }
        if has_lower {
            any_lower += 1;
        }
        if has_lower && !has_upper {
            lower_req += 1;
        }
        if has_l1 && has_l2 {
            lower_both += 1;
        } else if has_l1 {
            l1_only += 1;
        } else if has_l2 {
            l2_only += 1;
        } else if has_upper {
            upper_only += 1;
        } else {
            mixed_only += 1;
        }
    }

    let mut best_fixed_idx = 0usize;
    let mut best_fixed_wins = 0usize;
    for (i, &w) in strat_wins.iter().enumerate() {
        if w > best_fixed_wins {
            best_fixed_wins = w;
            best_fixed_idx = i;
        }
    }
    opt_turns.sort_unstable();
    let (min_t, med_t, max_t) = if opt_turns.is_empty() {
        (0, 0, 0)
    } else {
        (opt_turns[0], opt_turns[opt_turns.len() / 2], *opt_turns.last().unwrap())
    };
    let summary = EvalSummary {
        layout: layout.clone(),
        total_pairs: all_pairs.len(),
        solvable,
        best_fixed_idx,
        best_fixed_wins,
        l1_only,
        l2_only,
        _lower_both: lower_both,
        upper_only,
        mixed_only,
        any_upper,
        any_lower,
        lower_req,
        bumped_games,
        min_turns: min_t,
        med_turns: med_t,
        max_turns: max_t,
        strat_wins,
        best_strat_counts,
        score: 0.0,
    };
    (summary, unsolvable_samples)
}

fn generate_grid(interval_filter: Option<usize>) -> Vec<Layout> {
    let mut layouts = Vec::new();
    let height = 22usize;

    let widths = [35usize, 39, 43, 47, 51, 55, 59, 63, 67, 71];
    let partitions = [
        (4usize, 11usize), (5, 11), (5, 12), (6, 12), (6, 13),
        (7, 13), (7, 14), (8, 14), (8, 15), (9, 15),
    ];
    let opening_profiles: [(&str, [f64; 3], [f64; 2]); 4] = [
        ("std", [0.18, 0.50, 0.82], [0.32, 0.68]),
        ("wideL", [0.16, 0.50, 0.84], [0.22, 0.78]),
        ("wideU", [0.08, 0.50, 0.92], [0.30, 0.70]),
        ("outLU", [0.08, 0.50, 0.92], [0.20, 0.80]),
    ];
    let delays = [0usize, 4, 8, 12, 16];
    let intervals: Vec<usize> = match interval_filter {
        Some(iv) => vec![iv],
        None => vec![3, 4, 5],
    };
    let start_modes = [("mid", 0i8), ("upM", -1), ("loM", 1)];

    for &w in &widths {
        for &(uy, ly) in &partitions {
            for &(oprof, ufr, lfr) in &opening_profiles {
                let uxs = [
                    (1.0 + ufr[0] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + ufr[1] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + ufr[2] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                ];
                let lxs = [
                    (1.0 + lfr[0] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + lfr[1] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                ];
                if uxs[0] >= uxs[1] || uxs[1] >= uxs[2] || lxs[0] >= lxs[1] {
                    continue;
                }
                let cx = 1 + w / 2;
                let mid_y = (uy + ly) / 2;
                for &(stag, yoff) in &start_modes {
                    let py = (mid_y as isize + yoff as isize)
                        .clamp((uy + 1) as isize, (ly - 1) as isize) as usize;
                    for &delay in &delays {
                        for &iv in &intervals {
                            layouts.push(Layout {
                                name: format!("w{w}-y{uy}_{ly}-{oprof}-{stag}-d{delay}-i{iv}"),
                                inner_width: w,
                                height,
                                upper_y: uy,
                                lower_y: ly,
                                upper_xs: uxs,
                                lower_xs: lxs,
                                player_start: (cx, py),
                                player_delay: delay,
                                move_interval: iv,
                                start_turn: iv,
                            });
                        }
                    }
                }
            }
        }
    }
    layouts
}

fn print_ascii(layout: &Layout) {
    let w = layout.total_width();
    let mut grid = layout.make_base_grid();
    for (ox, oy) in layout.openings() {
        grid[oy * w + ox] = b'.';
    }
    grid[layout.player_start.1 * w + layout.player_start.0] = b'@';
    for y in 0..layout.height {
        let row = &grid[y * w..(y + 1) * w];
        println!("{}", std::str::from_utf8(row).unwrap());
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let mut pair_count = 300usize;
    let mut seed = 42u64;
    let mut min_row_gap = 2usize;
    let mut min_n_dist = 2usize;
    let mut max_n_dx = 999usize;
    let mut min_solv = 95.0f64;
    let mut max_turns_limit = 95usize;
    let mut interval_filter: Option<usize> = None;
    let mut top_n = 20usize;
    let mut sort_by_fix = false;
    let mut sort_dual = false;
    let mut refine_i3 = false;
    let mut find_100 = false;
    let mut dual_search = false;
    let mut step2 = false;
    let mut verify_top = 0usize;
    let mut bump_mode = BumpMode::TurnBack;

    let mut i = 1;
    while i < args.len() {
        match args[i].as_str() {
            "--pairs" => {
                i += 1;
                pair_count = args[i].parse().unwrap();
            }
            "--seed" => {
                i += 1;
                seed = args[i].parse().unwrap();
            }
            "--min-row-gap" => {
                i += 1;
                min_row_gap = args[i].parse().unwrap();
            }
            "--min-n-dist" => {
                i += 1;
                min_n_dist = args[i].parse().unwrap();
            }
            "--max-n-dx" => {
                i += 1;
                max_n_dx = args[i].parse().unwrap();
            }
            "--min-solv" => {
                i += 1;
                min_solv = args[i].parse().unwrap();
            }
            "--max-turns" => {
                i += 1;
                max_turns_limit = args[i].parse().unwrap();
            }
            "--interval" => {
                i += 1;
                interval_filter = Some(args[i].parse().unwrap());
            }
            "--top" => {
                i += 1;
                top_n = args[i].parse().unwrap();
            }
            "--sort-fix" => {
                sort_by_fix = true;
            }
            "--sort-dual" => {
                sort_dual = true;
            }
            "--refine-i3" => {
                refine_i3 = true;
            }
            "--find-100" => {
                find_100 = true;
            }
            "--dual-search" => {
                dual_search = true;
            }
            "--step2" => {
                step2 = true;
            }
            "--verify-top" => {
                i += 1;
                verify_top = args[i].parse().unwrap();
            }
            "--bump-mode" => {
                i += 1;
                bump_mode = match args[i].as_str() {
                    "reroute" => BumpMode::Reroute,
                    _ => BumpMode::TurnBack,
                };
            }
            _ => {}
        }
        i += 1;
    }

    if step2 {
        run_step2(min_row_gap, min_n_dist, max_n_dx, bump_mode);
        return;
    }

    let t0 = Instant::now();
    let layouts = if dual_search {
        generate_dual_search()
    } else if find_100 {
        generate_100_search()
    } else if refine_i3 {
        generate_refine_i3()
    } else {
        generate_grid(interval_filter)
    };
    let total_layouts = layouts.len();
    let threads = thread::available_parallelism().map(|n| n.get()).unwrap_or(4);
    let chunk_size = (total_layouts + threads - 1) / threads;

    let mut all_summaries: Vec<EvalSummary> = thread::scope(|s| {
        let mut handles = Vec::new();
        for chunk in layouts.chunks(chunk_size) {
            handles.push(s.spawn(move || {
                chunk
                    .iter()
                    .map(|l| {
                        evaluate(
                            l.clone(), pair_count, seed, min_row_gap, min_n_dist, max_n_dx, bump_mode,
                        )
                    })
                    .collect::<Vec<_>>()
            }));
        }
        let mut out = Vec::with_capacity(total_layouts);
        for h in handles {
            out.extend(h.join().unwrap());
        }
        out
    });

    let elapsed = t0.elapsed().as_secs_f64();
    println!(
        "Evaluated {total_layouts} layouts x {pair_count} pairs x 20 strategies in {elapsed:.2}s ({threads} threads)"
    );
    println!(
        "Params: bump_mode={bump_mode:?}, min_row_gap={min_row_gap}, min_n_dist={min_n_dist}, filter min_solv>={min_solv:.1}%\n"
    );

    if sort_dual {
        all_summaries.sort_by(|a, b| {
            let da = a.lower_req.min(a.upper_only);
            let db = b.lower_req.min(b.upper_only);
            db.cmp(&da).then_with(|| a.any_upper.cmp(&b.any_upper))
        });
    } else if sort_by_fix {
        all_summaries.sort_by(|a, b| {
            a.fix_pct()
                .partial_cmp(&b.fix_pct())
                .unwrap()
                .then_with(|| b.score.partial_cmp(&a.score).unwrap())
        });
    } else {
        all_summaries.sort_by(|a, b| b.score.partial_cmp(&a.score).unwrap());
    }

    let filtered: Vec<&EvalSummary> = all_summaries
        .iter()
        .filter(|s| s.solv_pct() >= min_solv && s.max_turns <= max_turns_limit)
        .collect();

    println!(
        "Matching layouts (Solv% >= {min_solv:.1}%, max_turns <= {max_turns_limit}): {} / {total_layouts}\n",
        filtered.len()
    );
    println!(
        "{:>2} {:<28} {:>6} {:>6} {:>6} {:>5} {:>5} {:>4} {:>5} {:>11} {:>6}",
        "#", "Layout", "Solv%", "AnyUp%", "AnyLo%", "LoReq", "UpReq", "Mix", "Fix%", "Turns", "Score"
    );
    println!("{}", "-".repeat(104));
    for (idx, s) in filtered.iter().take(top_n).enumerate() {
        let turns = format!("{}/{}/{}", s.min_turns, s.med_turns, s.max_turns);
        let any_up = 100.0 * s.any_upper as f64 / s.total_pairs.max(1) as f64;
        let any_lo = 100.0 * s.any_lower as f64 / s.total_pairs.max(1) as f64;
        println!(
            "{:>2} {:<28} {:>5.1}% {:>5.1}% {:>5.1}% {:>5} {:>5} {:>4} {:>4.1}% {:>11} {:>6.1}",
            idx,
            s.layout.name,
            s.solv_pct(),
            any_up,
            any_lo,
            s.lower_req,
            s.upper_only,
            s.mixed_only,
            s.fix_pct(),
            turns,
            s.score,
        );
    }

    if verify_top > 0 {
        let to_verify: Vec<Layout> = filtered.iter().take(verify_top).map(|s| s.layout.clone()).collect();
        let vt0 = Instant::now();
        let verified: Vec<(EvalSummary, Vec<((usize, usize), (usize, usize))>)> = thread::scope(|s| {
            let handles: Vec<_> = to_verify
                .iter()
                .map(|l| {
                    s.spawn(move || {
                        exhaustive_verify(l, min_row_gap, min_n_dist, max_n_dx, bump_mode)
                    })
                })
                .collect();
            handles.into_iter().map(|h| h.join().unwrap()).collect()
        });
        println!(
            "\n=== Exhaustive Verification of Top {} (ALL valid (N1, N2) pairs, {:.2}s) ===",
            verified.len(),
            vt0.elapsed().as_secs_f64()
        );
        println!(
            "{:>2} {:<30} {:>11} {:>7} {:<11} {:>5} {:>5} {:>5} {:>5} {:>5} {:>11}",
            "#", "Layout", "Solv/All", "Solv%", "BestFix", "Fix%", "L1!", "L2!", "Up!", "Mix", "Turns"
        );
        println!("{}", "-".repeat(110));
        for (idx, (v, _)) in verified.iter().enumerate() {
            let ratio = format!("{}/{}", v.solvable, v.total_pairs);
            let turns = format!("{}/{}/{}", v.min_turns, v.med_turns, v.max_turns);
            println!(
                "{:>2} {:<30} {:>11} {:>6.2}% {:<11} {:>4.1}% {:>5} {:>5} {:>5} {:>5} {:>11}",
                idx,
                v.layout.name,
                ratio,
                v.solv_pct(),
                STRATEGIES[v.best_fixed_idx].name,
                v.fix_pct(),
                v.l1_only,
                v.l2_only,
                v.upper_only,
                v.mixed_only,
                turns,
            );
        }
        let mut perfect: Vec<&(EvalSummary, Vec<((usize, usize), (usize, usize))>)> = verified
            .iter()
            .filter(|(v, _)| v.solvable == v.total_pairs)
            .collect();
        perfect.sort_by(|a, b| a.0.fix_pct().partial_cmp(&b.0.fix_pct()).unwrap());
        println!("\nStrictly 100.00% exhaustively solvable among verified: {}/{}", perfect.len(), verified.len());
        for (idx, (v, _)) in perfect.iter().take(12).enumerate() {
            let ratio = format!("{}/{}", v.solvable, v.total_pairs);
            let turns = format!("{}/{}/{}", v.min_turns, v.med_turns, v.max_turns);
            println!(
                "  P{:>2} {:<30} {:>11} {:<11} {:>4.1}% L1!={:<5} L2!={:<5} Up!={:<5} Mix={:<4} Turns={}",
                idx,
                v.layout.name,
                ratio,
                STRATEGIES[v.best_fixed_idx].name,
                v.fix_pct(),
                v.l1_only,
                v.l2_only,
                v.upper_only,
                v.mixed_only,
                turns,
            );
        }
        // Print detailed info for the best 100%-solvable exhaustive candidate (lowest Fix%).
        if let Some((best_v, uns)) = perfect.first().copied().or_else(|| verified.first()) {
            let l = &best_v.layout;
            println!(
                "\n=== Best Exhaustively Verified Candidate: {} ({}/{} = {:.2}%) ===",
                l.name,
                best_v.solvable,
                best_v.total_pairs,
                best_v.solv_pct()
            );
            println!(
                "inner_width={}, height={}, upper_y={} xs={:?}, lower_y={} xs={:?}",
                l.inner_width, l.height, l.upper_y, l.upper_xs, l.lower_y, l.lower_xs
            );
            println!(
                "player_start={:?}, player_delay={}, move_interval={}, min_row_gap={}",
                l.player_start, l.player_delay, l.move_interval, min_row_gap
            );
            print_ascii(l);
            println!("\nTop fixed strategy win rates (exhaustive):");
            let mut sw: Vec<(usize, usize)> = best_v.strat_wins.iter().copied().enumerate().collect();
            sw.sort_by(|a, b| b.1.cmp(&a.1));
            for &(si, cnt) in sw.iter().take(8) {
                println!(
                    "  {:<12}: {:5}/{} ({:5.1}%)",
                    STRATEGIES[si].name,
                    cnt,
                    best_v.total_pairs,
                    100.0 * cnt as f64 / best_v.total_pairs as f64
                );
            }
            println!("\nFastest (LP-optimal) strategy counts (exhaustive):");
            let mut bc: Vec<(usize, usize)> =
                best_v.best_strat_counts.iter().copied().enumerate().collect();
            bc.sort_by(|a, b| b.1.cmp(&a.1));
            for &(si, cnt) in bc.iter().take(8) {
                if cnt == 0 {
                    continue;
                }
                println!(
                    "  {:<12}: {:5}/{} ({:5.1}%)",
                    STRATEGIES[si].name,
                    cnt,
                    best_v.solvable,
                    100.0 * cnt as f64 / best_v.solvable.max(1) as f64
                );
            }
            if !uns.is_empty() {
                println!("\nSample unsolvable pairs: {:?}", uns);
            }
        }
    } else if let Some(best) = filtered.first() {
        let l = &best.layout;
        println!("\n=== Top Candidate: {} ===", l.name);
        println!(
            "inner_width={}, height={}, upper_y={} xs={:?}, lower_y={} xs={:?}",
            l.inner_width, l.height, l.upper_y, l.upper_xs, l.lower_y, l.lower_xs
        );
        println!(
            "player_start={:?}, player_delay={} (Mason dist), move_interval={}, start_turn={}",
            l.player_start, l.player_delay, l.move_interval, l.start_turn
        );
        print_ascii(l);

        println!("\nTop fixed strategy win rates:");
        let mut sw: Vec<(usize, usize)> = best.strat_wins.iter().copied().enumerate().collect();
        sw.sort_by(|a, b| b.1.cmp(&a.1));
        for &(si, cnt) in sw.iter().take(8) {
            println!(
                "  {:<12}: {:3}/{} ({:5.1}%)",
                STRATEGIES[si].name,
                cnt,
                best.total_pairs,
                100.0 * cnt as f64 / best.total_pairs as f64
            );
        }

        println!("\nFastest (LP-optimal) strategy counts:");
        let mut bc: Vec<(usize, usize)> =
            best.best_strat_counts.iter().copied().enumerate().collect();
        bc.sort_by(|a, b| b.1.cmp(&a.1));
        for &(si, cnt) in bc.iter().take(8) {
            if cnt == 0 {
                continue;
            }
            println!("  {:<12}: {:3}/{}", STRATEGIES[si].name, cnt, best.solvable);
        }
    }
}
