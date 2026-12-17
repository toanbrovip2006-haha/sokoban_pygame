"""Lõi trò chơi Sokoban: màn chơi, trạng thái, luật di chuyển, hoàn tác.

Không phụ thuộc pygame nên có thể test/chạy headless.
Ký hiệu bản đồ (chuẩn quốc tế):
    #  tường      (dấu cách) sàn   .  đích
    $  hộp        @  người chơi    +  người trên đích    *  hộp trên đích
Chuỗi lời giải: chữ thường = đi bộ, CHỮ HOA = đẩy hộp (u/d/l/r).
"""
from __future__ import annotations

from collections import deque, namedtuple

DIRS = {"u": (0, -1), "d": (0, 1), "l": (-1, 0), "r": (1, 0)}
DIR_OF = {v: k for k, v in DIRS.items()}
NEIGHBORS = tuple(DIRS.values())


class Level:
    """Màn chơi bất biến (đã cắt gọn về khung chữ nhật nhỏ nhất)."""

    def __init__(self, walls, goals, boxes, player, width, height, name="Màn chơi"):
        self.walls = frozenset(walls)
        self.goals = frozenset(goals)
        self.boxes = frozenset(boxes)
        self.player = player
        self.width = width
        self.height = height
        self.name = name
        self._interior = None

    # ---------- đọc / ghi ----------
    @classmethod
    def from_lines(cls, lines, name="Màn chơi"):
        lines = [ln.replace("﻿", "").rstrip("\r\n") for ln in lines]
        cells = [(x, y, ch) for y, ln in enumerate(lines) for x, ch in enumerate(ln) if ch != " "]
        if not cells:
            return cls(set(), set(), set(), None, 1, 1, name)
        x0 = min(c[0] for c in cells)
        y0 = min(c[1] for c in cells)
        x1 = max(c[0] for c in cells)
        y1 = max(c[1] for c in cells)
        walls, goals, boxes, player = set(), set(), set(), None
        for x, y, ch in cells:
            p = (x - x0, y - y0)
            if ch == "#":
                walls.add(p)
            elif ch == ".":
                goals.add(p)
            elif ch == "$":
                boxes.add(p)
            elif ch == "*":
                boxes.add(p)
                goals.add(p)
            elif ch == "@":
                player = p
            elif ch == "+":
                player = p
                goals.add(p)
        return cls(walls, goals, boxes, player, x1 - x0 + 1, y1 - y0 + 1, name)

    @classmethod
    def from_file(cls, path, name=None):
        import os
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.read().split("\n")
        return cls.from_lines(lines, name or os.path.splitext(os.path.basename(path))[0])

    def to_lines(self):
        out = []
        for y in range(self.height):
            row = []
            for x in range(self.width):
                p = (x, y)
                if p in self.walls:
                    row.append("#")
                elif p == self.player:
                    row.append("+" if p in self.goals else "@")
                elif p in self.boxes:
                    row.append("*" if p in self.goals else "$")
                elif p in self.goals:
                    row.append(".")
                else:
                    row.append(" ")
            out.append("".join(row).rstrip())
        return out

    def to_text(self):
        return "\n".join(self.to_lines()) + "\n"

    # ---------- phân tích ----------
    @property
    def interior(self):
        """Các ô sàn người chơi có thể tới (bỏ qua hộp) - phần 'bên trong' phòng."""
        if self._interior is None:
            seen = set()
            if self.player is not None:
                seen.add(self.player)
                dq = deque([self.player])
                while dq:
                    cx, cy = dq.popleft()
                    for dx, dy in NEIGHBORS:
                        n = (cx + dx, cy + dy)
                        if n in seen or n in self.walls:
                            continue
                        if not (0 <= n[0] < self.width and 0 <= n[1] < self.height):
                            continue
                        seen.add(n)
                        dq.append(n)
            self._interior = frozenset(seen)
        return self._interior

    def validate(self):
        """Trả về danh sách lỗi (tiếng Việt). Rỗng nghĩa là hợp lệ."""
        errs = []
        if self.player is None:
            errs.append("Chưa đặt vị trí người chơi.")
        if not self.boxes:
            errs.append("Chưa có hộp nào.")
        if len(self.boxes) != len(self.goals):
            errs.append(f"Số hộp ({len(self.boxes)}) khác số đích ({len(self.goals)}).")
        if self.player is not None:
            inside = self.interior
            # phòng hở: người đi được tới sát biên khung mà không có tường chặn
            for (x, y) in inside:
                if x in (0, self.width - 1) or y in (0, self.height - 1):
                    errs.append("Phòng chưa kín: có ô sàn nằm sát mép bản đồ không có tường bao.")
                    break
            if not self.boxes <= inside:
                errs.append("Có hộp nằm ngoài vùng người chơi tới được.")
            if not self.goals <= inside:
                errs.append("Có đích nằm ngoài vùng người chơi tới được.")
        return errs

    def is_valid(self):
        return not self.validate()


Move = namedtuple("Move", "d push pfrom pto bfrom bto")


class Game:
    """Trạng thái đang chơi: di chuyển, đẩy hộp, hoàn tác / làm lại."""

    def __init__(self, level):
        self.level = level
        self.reset()

    def reset(self):
        self.player = self.level.player
        self.boxes = set(self.level.boxes)
        self.moves = 0
        self.pushes = 0
        self.history = []
        self.redo_stack = []
        self.facing = "d"

    @property
    def solved(self):
        return bool(self.boxes) and self.boxes == self.level.goals

    @property
    def boxes_on_goal(self):
        return len(self.boxes & self.level.goals)

    def _wall(self, p):
        return p in self.level.walls or not (0 <= p[0] < self.level.width and 0 <= p[1] < self.level.height)

    def try_move(self, d):
        """d là 'u','d','l','r' (hoặc chữ hoa). Trả về Move nếu đi được, ngược lại None."""
        d = d.lower()
        dx, dy = DIRS[d]
        px, py = self.player
        nxt = (px + dx, py + dy)
        self.facing = d
        if self._wall(nxt):
            return None
        mv = None
        if nxt in self.boxes:
            beyond = (nxt[0] + dx, nxt[1] + dy)
            if self._wall(beyond) or beyond in self.boxes:
                return None
            self.boxes.remove(nxt)
            self.boxes.add(beyond)
            self.pushes += 1
            mv = Move(d, True, self.player, nxt, nxt, beyond)
        else:
            mv = Move(d, False, self.player, nxt, None, None)
        self.player = nxt
        self.moves += 1
        self.history.append(mv)
        self.redo_stack.clear()
        return mv

    def undo(self):
        if not self.history:
            return None
        mv = self.history.pop()
        if mv.push:
            self.boxes.remove(mv.bto)
            self.boxes.add(mv.bfrom)
            self.pushes -= 1
        self.player = mv.pfrom
        self.moves -= 1
        self.facing = mv.d
        self.redo_stack.append(mv)
        return mv

    def redo(self):
        if not self.redo_stack:
            return None
        mv = self.redo_stack.pop()
        saved = list(self.redo_stack)
        res = self.try_move(mv.d)
        self.redo_stack = saved
        return res

    def path_to(self, target):
        """Đường đi bộ ngắn nhất (chuỗi 'udlr') tới ô target, không đẩy hộp. None nếu không tới được."""
        if target == self.player:
            return ""
        prev = {self.player: None}
        dq = deque([self.player])
        while dq:
            c = dq.popleft()
            if c == target:
                break
            for d, (dx, dy) in DIRS.items():
                n = (c[0] + dx, c[1] + dy)
                if n in prev or self._wall(n) or n in self.boxes:
                    continue
                prev[n] = (c, d)
                dq.append(n)
        if target not in prev:
            return None
        out = []
        c = target
        while prev[c] is not None:
            c, d = prev[c]
            out.append(d)
        return "".join(reversed(out))

    def reachable(self):
        """Tập ô người đi bộ được (không đẩy)."""
        seen = {self.player}
        dq = deque([self.player])
        while dq:
            c = dq.popleft()
            for dx, dy in NEIGHBORS:
                n = (c[0] + dx, c[1] + dy)
                if n in seen or self._wall(n) or n in self.boxes:
                    continue
                seen.add(n)
                dq.append(n)
        return seen

    def apply_solution(self, sol):
        """Chạy cả chuỗi lời giải, trả về True nếu mọi nước hợp lệ và màn được giải."""
        for ch in sol:
            if self.try_move(ch) is None:
                return False
        return self.solved


def verify_solution(level, sol):
    g = Game(level)
    return g.apply_solution(sol)
