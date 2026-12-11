//! Stage 8 Option-3 experiment: test Upper-3 vs Upper-4 openings and move_interval=2 vs 3
//! specifically optimizing for BOTH:
//!   - LowReq > 0 (NO upper-only permutation can win; player MUST use the lower partition!)
//!   - UpReq  > 0 (NO lower-only order can win; player MUST use the upper partition!)
//!   - High Solv% (near 100%) and comfortable LP (<= 100 turns out of 120).
//!
//! Build & run:
//!   rustc -O dev-samples/stage8-dual-experiment.rs -o /tmp/stage8-dual-experiment
//!   /tmp/stage8-dual-experiment --upper-count 4 --interval 2 --max-n-dx 12

use std::env;
use std::thread;
use std::time::Instant;

const WALL: u8 = b'#';
const FLOOR: u8 = b' ';
const INF: u16 = u16::MAX;
const LP_INIT: i32 = 120;
const DIRS: [(isize, isize); 4] = [(0, -1), (-1, 0), (1, 0), (0, 1)]; // N, W, E, S

#[derive(Clone, Debug)]
struct Layout {
    name: String,
    inner_width: usize,
    height: usize,
    upper_y: usize,
    lower_y: usize,
    lower_xs: [usize; 2],
    upper_xs: Vec<usize>, // len 3 or 4
    player_start: (usize, usize),
    player_delay: usize,
    move_interval: usize,
    start_turn: usize,
}

impl Layout {
    fn total_width(&self) -> usize {
        self.inner_width + 2
    }

    fn openings(&self) -> Vec<(usize, usize)> {
        let mut v = Vec::with_capacity(2 + self.upper_xs.len());
        v.push((self.lower_xs[0], self.lower_y));
        v.push((self.lower_xs[1], self.lower_y));
        for &ux in &self.upper_xs {
            v.push((ux, self.upper_y));
        }
        v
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
    openings: Vec<(usize, usize)>,
    opening_idx_grid: Vec<i8>,
    blocked: Vec<Vec<bool>>,
    dist_north: Vec<Vec<u16>>,
    dist_target: Vec<Vec<Vec<u16>>>, // [mask][tid][cell]
}

impl LayoutCache {
    fn new(layout: Layout) -> Self {
        let w = layout.total_width();
        let h = layout.height;
        let base_grid = layout.make_base_grid();
        let openings = layout.openings();
        let n_open = openings.len();
        let n_masks = 1usize << n_open;

        let mut opening_idx_grid = vec![-1i8; w * h];
        for (i, &(ox, oy)) in openings.iter().enumerate() {
            opening_idx_grid[oy * w + ox] = i as i8;
        }

        let blocked: Vec<Vec<bool>> = (0..n_masks)
            .map(|mask| {
                let mut b: Vec<bool> = base_grid.iter().map(|&c| c == WALL).collect();
                for (i, &(ox, oy)) in openings.iter().enumerate() {
                    if (mask & (1 << i)) != 0 {
                        b[oy * w + ox] = true;
                    }
                }
                b
            })
            .collect();

        let north_goals: Vec<usize> = (1..w - 1).collect();
        let dist_north: Vec<Vec<u16>> = (0..n_masks)
            .map(|mask| bfs_multi(&north_goals, &blocked[mask], w, h))
            .collect();

        let dist_target: Vec<Vec<Vec<u16>>> = (0..n_masks)
            .map(|mask| {
                (0..n_open)
                    .map(|tid| {
                        let (tx, ty) = openings[tid];
                        let tmask = mask & !(1 << tid);
                        bfs_multi(&[ty * w + tx], &blocked[tmask], w, h)
                    })
                    .collect()
            })
            .collect();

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
                if buf_prev[nidx] != INF || nidx == extra1 || nidx == extra2 {
                    continue;
                }
                if nidx != goal && blocked[nidx] {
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
        if oid >= 0 { Some(oid as usize) } else { None }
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

#[derive(Clone)]
struct Strategy {
    name: String,
    seq: Vec<usize>,
    kind: u8, // 0=Lower(L1>L2), 1=Lower(L2>L1), 2=Upper, 3=Mixed
}

fn perms(items: &[usize]) -> Vec<Vec<usize>> {
    if items.len() <= 1 {
        return vec![items.to_vec()];
    }
    let mut out = Vec::new();
    for i in 0..items.len() {
        let mut rest = items.to_vec();
        let x = rest.remove(i);
        for mut p in perms(&rest) {
            p.insert(0, x);
            out.push(p);
        }
    }
    out
}

fn opening_label(oid: usize) -> String {
    if oid < 2 {
        format!("L{}", oid + 1)
    } else {
        format!("U{}", oid - 1)
    }
}

fn build_strategies(upper_count: usize) -> Vec<Strategy> {
    let mut out = Vec::new();
    out.push(Strategy { name: "L1>L2".into(), seq: vec![0, 1], kind: 0 });
    out.push(Strategy { name: "L2>L1".into(), seq: vec![1, 0], kind: 1 });
    let u_ids: Vec<usize> = (2..2 + upper_count).collect();
    let u_perms = perms(&u_ids);
    for p in &u_perms {
        let name = p.iter().map(|&i| opening_label(i)).collect::<Vec<_>>().join(">");
        out.push(Strategy { name, seq: p.clone(), kind: 2 });
    }
    // Mixed: seal 1 lower opening, then seal upper openings (all sweeps + center-out orders).
    for low in [0usize, 1] {
        let mixed_upper: Vec<Vec<usize>> = if upper_count == 3 {
            u_perms.clone()
        } else {
            // For upper_count == 4, include the key sweep/center-out orders (10 orders per low).
            vec![
                vec![2, 3, 4, 5],
                vec![5, 4, 3, 2],
                vec![3, 2, 4, 5],
                vec![4, 5, 3, 2],
                vec![3, 4, 2, 5],
                vec![4, 3, 5, 2],
                vec![3, 4, 5, 2],
                vec![4, 3, 2, 5],
                vec![2, 5, 3, 4],
                vec![5, 2, 4, 3],
            ]
        };
        for p in mixed_upper {
            let mut seq = vec![low];
            seq.extend(p);
            let name = seq.iter().map(|&i| opening_label(i)).collect::<Vec<_>>().join(">");
            out.push(Strategy { name, seq, kind: 3 });
        }
    }
    out
}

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
        Self { prev: vec![INF; size], q: Vec::with_capacity(size) }
    }
}

fn step_jug(
    cache: &LayoutCache,
    jug: &mut Jug,
    other_pos: usize,
    player_pos: usize,
    mask: usize,
    scratch: &mut Scratch,
) -> usize {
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
        return jug.pos;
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
        None => return jug.pos,
    };

    if pref != other_pos && pref != player_pos {
        return pref;
    }

    if pref == other_pos {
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
                    return ridx;
                }
            }
        }
        return jug.pos;
    }

    if let Some(alt) = cache.dynamic_first_step_north(
        jug.pos, eff_mask, other_pos, player_pos, &mut scratch.prev, &mut scratch.q,
    ) {
        if alt != other_pos && alt != player_pos {
            return alt;
        }
    }
    jug.pos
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
    cache.dynamic_first_step_goal(player_pos, ty * w + tx, tmask, n0, n1, &mut scratch.prev, &mut scratch.q)
}

fn simulate(
    cache: &LayoutCache,
    n_starts: (usize, usize),
    plan: &[usize],
    scratch: &mut Scratch,
) -> (bool, usize) {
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

    let sentinel = usize::MAX;
    for _ in 0..layout.player_delay {
        turn += 1;
        lp -= 1;
        if lp <= 0 {
            return (false, turn);
        }
        if turn >= layout.start_turn && (turn - layout.start_turn) % layout.move_interval == 0 {
            for i in 0..2 {
                let other = jugs[1 - i].pos;
                jugs[i].pos = step_jug(cache, &mut jugs[i], other, sentinel, mask, scratch);
                if jugs[i].pos / cache.w == 0 {
                    return (false, turn);
                }
            }
        }
    }

    while lp > 0 {
        while plan_idx < plan.len() && (mask & (1 << plan[plan_idx])) != 0 {
            plan_idx += 1;
        }
        if plan_idx >= plan.len() {
            return (false, turn);
        }
        let nxt = match step_player(cache, player_pos, plan[plan_idx], mask, jugs[0].pos, jugs[1].pos, scratch) {
            Some(p) => p,
            None => return (false, turn),
        };
        player_pos = nxt;
        turn += 1;
        lp -= 1;

        let oid = cache.opening_idx_grid[player_pos];
        if oid >= 0 {
            mask ^= 1 << (oid as usize);
        }

        if cache.dist_north[mask][jugs[0].pos] == INF && cache.dist_north[mask][jugs[1].pos] == INF {
            return (true, turn);
        }

        if turn >= layout.start_turn && (turn - layout.start_turn) % layout.move_interval == 0 {
            for i in 0..2 {
                let other = jugs[1 - i].pos;
                jugs[i].pos = step_jug(cache, &mut jugs[i], other, player_pos, mask, scratch);
                if jugs[i].pos / cache.w == 0 {
                    return (false, turn);
                }
            }
        }
    }
    (false, turn)
}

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
    let mut valid_all = Vec::new();
    for i in 0..cells.len() {
        for j in (i + 1)..cells.len() {
            let a = cells[i];
            let b = cells[j];
            if a.0.abs_diff(b.0) + a.1.abs_diff(b.1) >= min_n_dist
                && a.0.abs_diff(b.0) <= max_n_dx
            {
                valid_all.push((a, b));
            }
        }
    }
    if valid_all.len() <= count {
        return valid_all;
    }
    let mut rng = Rng(seed ^ 0x9E3779B97F4A7C15);
    let n = valid_all.len();
    for i in 0..count {
        let j = i + rng.gen_range(n - i);
        valid_all.swap(i, j);
    }
    valid_all.truncate(count);
    valid_all
}

struct Summary {
    layout: Layout,
    total: usize,
    solvable: usize,
    any_upper: usize,
    any_lower: usize,
    low_req: usize, // Lower wins AND NO upper-only permutation wins!
    up_req: usize,  // Upper wins AND NO lower-only order wins!
    mix_req: usize, // Neither pure upper nor pure lower wins, only mixed wins!
    l1_req: usize,  // Among low_req, L1>L2 wins & L2>L1 loses
    l2_req: usize,  // Among low_req, L2>L1 wins & L1>L2 loses
    best_fix_name: String,
    best_fix_wins: usize,
    min_t: usize,
    med_t: usize,
    max_t: usize,
}

fn evaluate(
    layout: Layout,
    strategies: &[Strategy],
    pair_count: usize,
    seed: u64,
    min_row_gap: usize,
    min_n_dist: usize,
    max_n_dx: usize,
) -> Summary {
    let pairs = sample_pairs(&layout, pair_count, seed, min_row_gap, min_n_dist, max_n_dx);
    let cache = LayoutCache::new(layout.clone());
    let mut scratch = Scratch::new(cache.w * cache.h);
    let mut strat_wins = vec![0usize; strategies.len()];
    let mut solvable = 0usize;
    let mut any_upper = 0usize;
    let mut any_lower = 0usize;
    let mut low_req = 0usize;
    let mut up_req = 0usize;
    let mut mix_req = 0usize;
    let mut l1_req = 0usize;
    let mut l2_req = 0usize;
    let mut opt_turns = Vec::with_capacity(pairs.len());

    for &(a, b) in &pairs {
        let na = cache.idx(a.0, a.1);
        let nb = cache.idx(b.0, b.1);
        let mut has_l1 = false;
        let mut has_l2 = false;
        let mut has_u = false;
        let mut has_m = false;
        let mut best_t = usize::MAX;

        for (si, st) in strategies.iter().enumerate() {
            let (won, turns) = simulate(&cache, (na, nb), &st.seq, &mut scratch);
            if won {
                strat_wins[si] += 1;
                if turns < best_t {
                    best_t = turns;
                }
                match st.kind {
                    0 => has_l1 = true,
                    1 => has_l2 = true,
                    2 => has_u = true,
                    _ => has_m = true,
                }
            }
        }
        let has_l = has_l1 || has_l2;
        if !(has_l || has_u || has_m) {
            continue;
        }
        solvable += 1;
        opt_turns.push(best_t);
        if has_u {
            any_upper += 1;
        }
        if has_l {
            any_lower += 1;
        }
        if has_l && !has_u {
            low_req += 1;
            if has_l1 && !has_l2 {
                l1_req += 1;
            } else if has_l2 && !has_l1 {
                l2_req += 1;
            }
        } else if has_u && !has_l {
            up_req += 1;
        } else if !has_u && !has_l && has_m {
            mix_req += 1;
        }
    }

    let (best_si, best_fix_wins) = strat_wins
        .iter()
        .copied()
        .enumerate()
        .max_by_key(|&(_, c)| c)
        .unwrap_or((0, 0));
    opt_turns.sort_unstable();
    let (min_t, med_t, max_t) = if opt_turns.is_empty() {
        (0, 0, 0)
    } else {
        (opt_turns[0], opt_turns[opt_turns.len() / 2], *opt_turns.last().unwrap())
    };
    Summary {
        layout,
        total: pairs.len(),
        solvable,
        any_upper,
        any_lower,
        low_req,
        up_req,
        mix_req,
        l1_req,
        l2_req,
        best_fix_name: strategies[best_si].name.clone(),
        best_fix_wins,
        min_t,
        med_t,
        max_t,
    }
}

fn generate_layouts(upper_count: usize, interval: usize) -> Vec<Layout> {
    let mut layouts = Vec::new();
    let height = 22usize;
    let widths = [35usize, 39, 43, 47, 51, 55, 59];
    let partitions = [
        (7usize, 13usize), (8, 13), (8, 14), (9, 14), (9, 15),
        (10, 14), (10, 15), (10, 16), (11, 15), (11, 16), (12, 16),
    ];
    let profiles: Vec<(&str, Vec<f64>, [f64; 2])> = if upper_count == 4 {
        vec![
            ("u4wide_l36", vec![0.08, 0.36, 0.64, 0.92], [0.36, 0.64]),
            ("u4wide_l30", vec![0.08, 0.36, 0.64, 0.92], [0.30, 0.70]),
            ("u4wide_l24", vec![0.08, 0.36, 0.64, 0.92], [0.24, 0.76]),
            ("u4even_l32", vec![0.12, 0.37, 0.63, 0.88], [0.32, 0.68]),
            ("u4even_l24", vec![0.12, 0.37, 0.63, 0.88], [0.24, 0.76]),
            ("u4out_l38", vec![0.06, 0.32, 0.68, 0.94], [0.38, 0.62]),
        ]
    } else {
        vec![
            ("u3wide_l36", vec![0.08, 0.50, 0.92], [0.36, 0.64]),
            ("u3wide_l28", vec![0.08, 0.50, 0.92], [0.28, 0.72]),
            ("u3wide_l22", vec![0.08, 0.50, 0.92], [0.22, 0.78]),
            ("u3std_l32", vec![0.16, 0.50, 0.84], [0.32, 0.68]),
            ("u3std_l24", vec![0.16, 0.50, 0.84], [0.24, 0.76]),
        ]
    };
    let delays = [0usize, 2, 4, 6, 8];
    let start_modes = [("loM", 1i8), ("mid", 0)];

    for &w in &widths {
        for &(uy, ly) in &partitions {
            for (tag, ufr, lfr) in &profiles {
                let uxs: Vec<usize> = ufr
                    .iter()
                    .map(|&f| (1.0 + f * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize)
                    .collect();
                if uxs.windows(2).any(|ab| ab[0] >= ab[1]) {
                    continue;
                }
                let lxs = [
                    (1.0 + lfr[0] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                    (1.0 + lfr[1] * (w - 1) as f64).round().clamp(2.0, (w - 1) as f64) as usize,
                ];
                if lxs[0] >= lxs[1] {
                    continue;
                }
                let cx = 1 + w / 2;
                let mid_y = (uy + ly) / 2;
                for &(stag, yoff) in &start_modes {
                    let py = (mid_y as isize + yoff as isize)
                        .clamp((uy + 1) as isize, (ly - 1) as isize) as usize;
                    for &delay in &delays {
                        layouts.push(Layout {
                            name: format!("w{w}-y{uy}_{ly}-{tag}-{stag}-d{delay}-i{interval}"),
                            inner_width: w,
                            height,
                            upper_y: uy,
                            lower_y: ly,
                            lower_xs: lxs,
                            upper_xs: uxs.clone(),
                            player_start: (cx, py),
                            player_delay: delay,
                            move_interval: interval,
                            start_turn: interval,
                        });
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
        println!("{}", std::str::from_utf8(&grid[y * w..(y + 1) * w]).unwrap());
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let mut upper_count = 4usize;
    let mut interval = 2usize;
    let mut pair_count = 150usize;
    let mut seed = 42u64;
    let mut min_row_gap = 2usize;
    let min_n_dist = 2usize;
    let mut max_n_dx = 12usize;
    let mut min_solv = 95.0f64;
    let mut top_n = 15usize;
    let mut verify_c = false;
    let mut dump_c3 = false;

    let mut i = 1;
    while i < args.len() {
        match args[i].as_str() {
            "--upper-count" => { i += 1; upper_count = args[i].parse().unwrap(); }
            "--interval" => { i += 1; interval = args[i].parse().unwrap(); }
            "--pairs" => { i += 1; pair_count = args[i].parse().unwrap(); }
            "--seed" => { i += 1; seed = args[i].parse().unwrap(); }
            "--min-row-gap" => { i += 1; min_row_gap = args[i].parse().unwrap(); }
            "--max-n-dx" => { i += 1; max_n_dx = args[i].parse().unwrap(); }
            "--min-solv" => { i += 1; min_solv = args[i].parse().unwrap(); }
            "--top" => { i += 1; top_n = args[i].parse().unwrap(); }
            "--verify-c" => { verify_c = true; }
            "--dump-c3" => { dump_c3 = true; }
            _ => {}
        }
        i += 1;
    }

    if dump_c3 {
        let strategies = build_strategies(4);
        let layout = Layout {
            name: "C3-short".into(),
            inner_width: 35, height: 13, upper_y: 3, lower_y: 7,
            lower_xs: [14, 22], upper_xs: vec![3, 12, 24, 33],
            player_start: (18, 6), player_delay: 2, move_interval: 2, start_turn: 2,
        };
        let pairs = sample_pairs(&layout, 999_999, seed, min_row_gap, min_n_dist, max_n_dx);
        let cache = LayoutCache::new(layout.clone());
        let mut scratch = Scratch::new(cache.w * cache.h);
        let mut uns = Vec::new();
        for &(a, b) in &pairs {
            let na = cache.idx(a.0, a.1);
            let nb = cache.idx(b.0, b.1);
            if !strategies.iter().any(|st| simulate(&cache, (na, nb), &st.seq, &mut scratch).0) {
                uns.push((a, b));
            }
        }
        println!("Total pairs: {}, Unsolvable (by 46 strategies): {}", pairs.len(), uns.len());
        for (a, b) in &uns {
            let da1 = a.0.abs_diff(14) + a.1.abs_diff(7);
            let da2 = a.0.abs_diff(22) + a.1.abs_diff(7);
            let db1 = b.0.abs_diff(14) + b.1.abs_diff(7);
            let db2 = b.0.abs_diff(22) + b.1.abs_diff(7);
            println!(
                "  a=({:2},{:2}) b=({:2},{:2})  dx={:2}  d(a,L1/L2)=({:2},{:2})  d(b,L1/L2)=({:2},{:2})",
                a.0, a.1, b.0, b.1, a.0.abs_diff(b.0), da1, da2, db1, db2
            );
        }
        return;
    }

    if verify_c {
        let strategies = build_strategies(4);
        let cands = vec![
            Layout {
                name: "C1: w35 y10/14 u=[3,12,24,33] l=[14,22] d=2 i=2".into(),
                inner_width: 35, height: 22, upper_y: 10, lower_y: 14,
                lower_xs: [14, 22], upper_xs: vec![3, 12, 24, 33],
                player_start: (18, 13), player_delay: 2, move_interval: 2, start_turn: 2,
            },
            Layout {
                name: "C2: w35 y10/14 u=[3,12,24,33] l=[14,22] d=4 i=2".into(),
                inner_width: 35, height: 22, upper_y: 10, lower_y: 14,
                lower_xs: [14, 22], upper_xs: vec![3, 12, 24, 33],
                player_start: (18, 13), player_delay: 4, move_interval: 2, start_turn: 2,
            },
            Layout {
                name: "C3: w35 y12/16 h=22 u=[3,12,24,33] l=[14,22] d=2 i=2".into(),
                inner_width: 35, height: 22, upper_y: 12, lower_y: 16,
                lower_xs: [14, 22], upper_xs: vec![3, 12, 24, 33],
                player_start: (18, 15), player_delay: 2, move_interval: 2, start_turn: 2,
            },
            Layout {
                name: "C3-short: w35 y3/7 h=13 u=[3,12,24,33] l=[14,22] d=2 i=2".into(),
                inner_width: 35, height: 13, upper_y: 3, lower_y: 7,
                lower_xs: [14, 22], upper_xs: vec![3, 12, 24, 33],
                player_start: (18, 6), player_delay: 2, move_interval: 2, start_turn: 2,
            },
            Layout {
                name: "C4: w35 y12/16 u=[3,12,24,33] l=[14,22] d=0 i=2".into(),
                inner_width: 35, height: 22, upper_y: 12, lower_y: 16,
                lower_xs: [14, 22], upper_xs: vec![3, 12, 24, 33],
                player_start: (18, 15), player_delay: 0, move_interval: 2, start_turn: 2,
            },
        ];
        for cand in cands {
            // pair_count = 999999 -> exhaustive!
            let s = evaluate(cand, &strategies, 999_999, seed, min_row_gap, min_n_dist, max_n_dx);
            let tot = s.total.max(1) as f64;
            println!(
                "{}\n  Solv={}/{} ({:.2}%) | AnyUp={:.1}% AnyLo={:.1}% | LoReq={} ({:.1}%, L1r={}/L2r={}) UpReq={} ({:.1}%) Mix={} | BestFix={} ({:.1}%) | Turns={}/{}/{}",
                s.layout.name,
                s.solvable, s.total, 100.0 * s.solvable as f64 / tot,
                100.0 * s.any_upper as f64 / tot,
                100.0 * s.any_lower as f64 / tot,
                s.low_req, 100.0 * s.low_req as f64 / tot, s.l1_req, s.l2_req,
                s.up_req, 100.0 * s.up_req as f64 / tot,
                s.mix_req,
                s.best_fix_name, 100.0 * s.best_fix_wins as f64 / tot,
                s.min_t, s.med_t, s.max_t,
            );
        }
        return;
    }

    let t0 = Instant::now();
    let strategies = build_strategies(upper_count);
    let layouts = generate_layouts(upper_count, interval);
    let n_layouts = layouts.len();
    let threads = thread::available_parallelism().map(|n| n.get()).unwrap_or(4);
    let chunk_size = (n_layouts + threads - 1) / threads;

    let summaries: Vec<Summary> = thread::scope(|s| {
        let mut handles = Vec::new();
        for chunk in layouts.chunks(chunk_size) {
            let st_ref = &strategies;
            handles.push(s.spawn(move || {
                chunk
                    .iter()
                    .map(|l| evaluate(l.clone(), st_ref, pair_count, seed, min_row_gap, min_n_dist, max_n_dx))
                    .collect::<Vec<_>>()
            }));
        }
        let mut out = Vec::with_capacity(n_layouts);
        for h in handles {
            out.extend(h.join().unwrap());
        }
        out
    });

    println!(
        "upper_count={upper_count} interval={interval} max_n_dx={max_n_dx} | {n_layouts} layouts x {pair_count} pairs x {} strats in {:.2}s",
        strategies.len(),
        t0.elapsed().as_secs_f64()
    );

    let mut filtered: Vec<&Summary> = summaries
        .iter()
        .filter(|s| 100.0 * s.solvable as f64 / s.total.max(1) as f64 >= min_solv && s.max_t <= 100)
        .collect();

    // Sort by highest min(low_req, up_req) — TRUE dual-partition necessity!
    filtered.sort_by(|a, b| {
        let da = a.low_req.min(a.up_req);
        let db = b.low_req.min(b.up_req);
        db.cmp(&da)
            .then_with(|| b.low_req.cmp(&a.low_req))
            .then_with(|| a.any_upper.cmp(&b.any_upper))
    });

    println!(
        "Matching (Solv% >= {min_solv:.0}%, max_t <= 100): {} / {n_layouts} (with LowReq>0: {})\n",
        filtered.len(),
        filtered.iter().filter(|s| s.low_req > 0).count(),
    );
    println!(
        "{:>2} {:<30} {:>6} {:>6} {:>6} {:>5} {:>5} {:>4} {:>4}/{:<4} {:>5} {:>11}",
        "#", "Layout", "Solv%", "AnyUp%", "AnyLo%", "LoReq", "UpReq", "Mix", "L1r", "L2r", "Fix%", "Turns"
    );
    println!("{}", "-".repeat(108));
    for (idx, s) in filtered.iter().take(top_n).enumerate() {
        let tot = s.total.max(1) as f64;
        println!(
            "{:>2} {:<30} {:>5.1}% {:>5.1}% {:>5.1}% {:>5} {:>5} {:>4} {:>4}/{:<4} {:>4.1}% {:>3}/{:>3}/{:>3}",
            idx,
            s.layout.name,
            100.0 * s.solvable as f64 / tot,
            100.0 * s.any_upper as f64 / tot,
            100.0 * s.any_lower as f64 / tot,
            s.low_req,
            s.up_req,
            s.mix_req,
            s.l1_req,
            s.l2_req,
            100.0 * s.best_fix_wins as f64 / tot,
            s.min_t,
            s.med_t,
            s.max_t,
        );
    }

    if let Some(best) = filtered.first() {
        let l = &best.layout;
        println!("\n=== Top Dual-Necessity Candidate: {} ===", l.name);
        println!(
            "inner_width={}, upper_y={} xs={:?}, lower_y={} xs={:?}, start={:?}, delay={}, i={}",
            l.inner_width, l.upper_y, l.upper_xs, l.lower_y, l.lower_xs, l.player_start, l.player_delay, l.move_interval
        );
        println!(
            "BestFix={} ({:.1}%)",
            best.best_fix_name,
            100.0 * best.best_fix_wins as f64 / best.total.max(1) as f64
        );
        print_ascii(l);
    }
}
