"""Bộ giải Sokoban bằng thuật toán A* trên không gian trạng thái.

Trạng thái = (vị trí các hộp, ô 'chuẩn' của vùng người chơi tới được).
Mỗi bước mở rộng là MỘT lần đẩy hộp (người tự đi bộ tới vị trí đẩy bằng BFS),
nên chi phí g = số lần đẩy.

A* chọn nút có f = g + h nhỏ nhất (hòa thì ưu tiên h nhỏ hơn) -> lời giải tối ưu về số lần đẩy
vì h chấp nhận được & nhất quán.

h = tổng (khoảng cách đẩy tối thiểu từ mỗi hộp tới đích gần nhất), tính sẵn bằng BFS ngược.

Cắt tỉa trạng thái chết (deadlock):
    - ô chết (hộp ở đó không bao giờ tới được đích nào)
    - freeze deadlock (nhóm hộp khóa lẫn nhau)
    - 2x2 deadlock
"""
from __future__ import annotations

import heapq
import time
from collections import deque
from dataclasses import dataclass

INF = 1 << 30

ALGO_NAME = "A*"
ALGO_DESC = "A*: f = g + h (g = số lần đẩy, h = tổng khoảng cách đẩy tối thiểu tới đích). Lời giải tối ưu số lần đẩy."


@dataclass
class SolveResult:
    status: str            # ok | nosol | cancel | limit | invalid
    solution: str = ""
    pushes: int = 0
    moves: int = 0
    expanded: int = 0
    generated: int = 0
    elapsed: float = 0.0

    @property
    def ok(self):
        return self.status == "ok"


def _dir_char(d, W):
    return "r" if d == 1 else "l" if d == -1 else "d" if d == W else "u"


def solve(level, cancel=None, max_nodes=1_500_000, max_time=None, progress=None):
    """Tìm lời giải cho `level` (đối tượng core.Level) bằng A*."""
    t0 = time.perf_counter()

    def result(status, **kw):
        return SolveResult(status=status, elapsed=time.perf_counter() - t0, **kw)

    if level.validate():
        return result("invalid")

    inside = level.interior
    W = level.width + 2
    H = level.height + 2
    N = W * H

    def idx(p):
        return (p[1] + 1) * W + p[0] + 1

    # Lưới có viền tường bao quanh -> không cần kiểm tra biên khi cộng chỉ số
    wall = bytearray([1]) * N
    for p in inside:
        wall[idx(p)] = 0
    goals = {idx(p) for p in level.goals}
    boxes0 = tuple(sorted(idx(p) for p in level.boxes))
    player0 = idx(level.player)
    goal_t = tuple(sorted(goals))
    D4 = (1, -1, W, -W)

    # ----- ô chết: BFS ngược (kéo hộp) từ mọi đích -----
    term = [INF] * N
    for g in goals:
        dist = {g: 0}
        dq = deque([g])
        while dq:
            c = dq.popleft()
            d1 = dist[c] + 1
            for d in D4:
                b = c - d
                p = c - 2 * d
                if wall[b] or wall[p] or b in dist:
                    continue
                dist[b] = d1
                dq.append(b)
        for i, v in dist.items():
            if v < term[i]:
                term[i] = v

    if any(term[b] >= INF for b in boxes0):
        return result("nosol")
    if boxes0 == goal_t:
        return result("ok", solution="")

    # ----- deadlock -----
    def freeze_deadlock(box, occ):
        treated = {box}

        def blocked(b, axis):
            if axis == 0:
                i1, i2 = b - 1, b + 1
            else:
                i1, i2 = b - W, b + W
            if wall[i1] or i1 in treated or wall[i2] or i2 in treated:
                return True, ()
            if term[i1] >= INF and term[i2] >= INF:
                return True, ()
            for i in (i1, i2):
                if occ[i] and i not in treated:
                    treated.add(i)
                    res, cl = blocked(i, 1 - axis)
                    if res:
                        return True, cl + (i,)
            return False, ()

        ok1, c1 = blocked(box, 0)
        if not ok1:
            return False
        ok2, c2 = blocked(box, 1)
        if not ok2:
            return False
        for i in c1 + c2 + (box,):
            if i not in goals:
                return True
        return False

    def deadlock_2x2(box, occ):
        for a in (box - W - 1, box - W, box - 1, box):  # góc trên-trái của 4 khối 2x2 chứa box
            cells = (a, a + 1, a + W, a + W + 1)
            off = False
            filled = True
            for i in cells:
                if wall[i]:
                    continue
                if occ[i]:
                    if i not in goals:
                        off = True
                else:
                    filled = False
                    break
            if filled and off:
                return True
        return False

    def reach_and_pushes(player, occ):
        seen = bytearray(N)
        seen[player] = 1
        stack = [player]
        minc = player
        pushes = []
        while stack:
            c = stack.pop()
            if c < minc:
                minc = c
            for d in D4:
                n = c + d
                if seen[n] or wall[n]:
                    continue
                if occ[n]:
                    t = n + d
                    if not wall[t] and not occ[t] and term[t] < INF:
                        pushes.append((n, d))
                else:
                    seen[n] = 1
                    stack.append(n)
        return minc, pushes

    # ----- hàm ưu tiên của A*: f = g + h, hòa thì ưu tiên h nhỏ -----
    def prio(g, h): return (g + h, h)

    occ0 = bytearray(N)
    for b in boxes0:
        occ0[b] = 1
    minc0, _ = reach_and_pushes(player0, occ0)
    key0 = (boxes0, minc0)
    h0 = sum(term[b] for b in boxes0)

    parents = {key0: None}
    gbest = {key0: 0}
    cnt = 0
    p0 = prio(0, h0)
    heap = [(p0[0], p0[1], cnt, 0, h0, key0, player0)]
    expanded = 0

    def build_solution(end_key):
        pushes = []
        k = end_key
        while parents[k] is not None:
            pk, bf, d = parents[k]
            pushes.append((bf, d))
            k = pk
        pushes.reverse()
        boxes = set(boxes0)
        player = player0
        out = []
        for bf, d in pushes:
            target = bf - d
            if player != target:
                prev = {player: 0}
                dq = deque([player])
                while dq and target not in prev:
                    c = dq.popleft()
                    for dd in D4:
                        n = c + dd
                        if n in prev or wall[n] or n in boxes:
                            continue
                        prev[n] = c
                        dq.append(n)
                seg = []
                c = target
                while c != player:
                    pc = prev[c]
                    seg.append(_dir_char(c - pc, W))
                    c = pc
                out.append("".join(reversed(seg)))
            out.append(_dir_char(d, W).upper())
            boxes.remove(bf)
            boxes.add(bf + d)
            player = bf
        sol = "".join(out)
        return sol, len(pushes)

    while heap:
        _, _, _, g, h, key, real_p = heapq.heappop(heap)
        if g > gbest.get(key, INF):
            continue
        boxes = key[0]
        expanded += 1

        if boxes == goal_t:
            sol, npush = build_solution(key)
            return result("ok", solution=sol, pushes=npush, moves=len(sol),
                          expanded=expanded, generated=len(parents))

        if expanded & 1023 == 0:
            if cancel is not None and cancel.is_set():
                return result("cancel", expanded=expanded, generated=len(parents))
            if max_time is not None and time.perf_counter() - t0 > max_time:
                return result("limit", expanded=expanded, generated=len(parents))
            if progress is not None:
                progress(expanded, len(parents), time.perf_counter() - t0)

        occ = bytearray(N)
        for b in boxes:
            occ[b] = 1
        _, pushes = reach_and_pushes(real_p, occ)

        for bf, d in pushes:
            bt = bf + d
            occ[bf] = 0
            occ[bt] = 1
            if not freeze_deadlock(bt, occ) and not deadlock_2x2(bt, occ):
                lst = list(boxes)
                lst[lst.index(bf)] = bt
                lst.sort()
                nb = tuple(lst)
                canon, _ = reach_and_pushes(bf, occ)
                nkey = (nb, canon)
                ng = g + 1
                if ng < gbest.get(nkey, INF):
                    gbest[nkey] = ng
                    parents[nkey] = (key, bf, d)
                    nh = h - term[bf] + term[bt]
                    pr = prio(ng, nh)
                    cnt += 1
                    heapq.heappush(heap, (pr[0], pr[1], cnt, ng, nh, nkey, bf))
            occ[bt] = 0
            occ[bf] = 1

        if len(parents) > max_nodes:
            return result("limit", expanded=expanded, generated=len(parents))

    return result("nosol", expanded=expanded, generated=len(parents))
