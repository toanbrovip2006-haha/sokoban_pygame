"""Sinh màn Sokoban ngẫu nhiên bằng cách KÉO hộp ngược từ trạng thái hoàn thành.

Đảo ngược chuỗi nước kéo hợp lệ = chuỗi nước đẩy hợp lệ => màn luôn có lời giải.
"""
from __future__ import annotations

import random
from collections import deque

from .core import Level, NEIGHBORS


def _carve_room(rng, w, h):
    floor = set()
    n_rect = rng.randint(2, 4)
    for i in range(n_rect):
        rw = rng.randint(3, max(3, w - 3))
        rh = rng.randint(3, max(3, h - 3))
        if i == 0 or not floor:
            cx, cy = rng.randint(1, w - 2), rng.randint(1, h - 2)
        else:
            cx, cy = rng.choice(sorted(floor))
        x0 = max(1, min(w - 1 - rw, cx - rw // 2))
        y0 = max(1, min(h - 1 - rh, cy - rh // 2))
        for x in range(x0, min(w - 1, x0 + rw)):
            for y in range(y0, min(h - 1, y0 + rh)):
                floor.add((x, y))
    # vài cột chắn bên trong để màn có "cấu trúc"
    for _ in range(rng.randint(1, 3)):
        p = rng.choice(sorted(floor))
        trial = set(floor)
        trial.discard(p)
        if _connected(trial):
            floor = trial
    return floor


def _connected(cells):
    if not cells:
        return False
    start = next(iter(cells))
    seen = {start}
    dq = deque([start])
    while dq:
        c = dq.popleft()
        for dx, dy in NEIGHBORS:
            n = (c[0] + dx, c[1] + dy)
            if n in cells and n not in seen:
                seen.add(n)
                dq.append(n)
    return len(seen) == len(cells)


def _pull_scramble(rng, floor, boxes, player, n_pulls):
    boxes = set(boxes)
    last = None   # (ô mới của hộp, ô cũ của hộp) của nước kéo trước, để không kéo ngược lại ngay
    for _ in range(n_pulls):
        # vùng người đi được
        seen = {player}
        dq = deque([player])
        while dq:
            c = dq.popleft()
            for dx, dy in NEIGHBORS:
                n = (c[0] + dx, c[1] + dy)
                if n in floor and n not in boxes and n not in seen:
                    seen.add(n)
                    dq.append(n)
        # mọi nước kéo có thể: người ở p, hộp ở p+d, ô p-d trống
        cand = []
        for p in seen:
            for dx, dy in NEIGHBORS:
                b = (p[0] + dx, p[1] + dy)
                q = (p[0] - dx, p[1] - dy)
                if b in boxes and q in floor and q not in boxes:
                    cand.append((p, b, q))
        if last is not None:
            filtered = [c for c in cand if not (c[1] == last[0] and c[0] == last[1])]
            cand = filtered or cand
        if not cand:
            break
        p, b, q = rng.choice(cand)
        boxes.remove(b)
        boxes.add(p)
        last = (p, b)
        player = q
    return boxes, player


def generate_level(seed, w=9, h=8, n_boxes=3, pulls=40, name=None):
    """Trả về Level hoặc None nếu lần thử này không đạt."""
    rng = random.Random(seed)
    floor = _carve_room(rng, w, h)
    if len(floor) < n_boxes * 3 + 4:
        return None
    cells = sorted(floor)
    goals = set(rng.sample(cells, n_boxes))
    rest = [c for c in cells if c not in goals]
    player = rng.choice(rest)
    boxes, player = _pull_scramble(rng, floor, goals, player, pulls)
    if len(boxes & goals) > n_boxes // 3:
        return None
    walls = set()
    for (x, y) in floor:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                p = (x + dx, y + dy)
                if p not in floor:
                    walls.add(p)
    # dựng lại qua dạng văn bản để Level tự cắt gọn khung
    xs = [p[0] for p in walls | floor]
    ys = [p[1] for p in walls | floor]
    x0, y0 = min(xs), min(ys)
    W, H = max(xs) - x0 + 1, max(ys) - y0 + 1

    def sh(p):
        return (p[0] - x0, p[1] - y0)

    lv = Level({sh(p) for p in walls}, {sh(p) for p in goals}, {sh(p) for p in boxes},
               sh(player), W, H, name or f"Ngẫu nhiên {seed}")
    return lv if lv.is_valid() else None
