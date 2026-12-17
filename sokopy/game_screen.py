"""Màn hình chơi: di chuyển mượt, hoàn tác, AI giải / gợi ý, hiệu ứng."""
from __future__ import annotations

import math
import threading
import time
from collections import deque

import pygame

from .board import BoardView
from .core import DIRS, Game, Level
from .solver import ALGO_DESC, ALGO_NAME, solve
from .ui import C, Button, Particles, Slider, Toast, ease, mix, panel, text, wrap_text

MOVE_KEYS = {
    pygame.K_UP: "u", pygame.K_w: "u", pygame.K_DOWN: "d", pygame.K_s: "d",
    pygame.K_LEFT: "l", pygame.K_a: "l", pygame.K_RIGHT: "r", pygame.K_d: "r",
}
STATUS_MSG = {
    "nosol": "Màn này vô nghiệm (hoặc đã rơi vào thế kẹt).",
    "limit": "Quá giới hạn tài nguyên - thử thuật toán khác (Greedy / A* trọng số).",
    "invalid": "Màn chơi không hợp lệ cho thuật toán này.",
    "cancel": "Đã hủy.",
}
BASE_DUR = 0.115


class Anim:
    """Hoạt ảnh một bước: 'move' (tiến), 'undo' (lùi) hoặc 'bump' (đụng tường)."""

    def __init__(self, kind, mv, dur, d=None):
        self.kind, self.mv, self.dur, self.t, self.d = kind, mv, dur, 0.0, d or (mv.d if mv else "d")


class GameScreen:
    def __init__(self, app):
        self.app = app
        self.fonts = app.fonts
        self.toast = Toast()
        self.particles = Particles()
        self.level = None
        self.key = None
        self.speed = Slider("Tốc độ phát", 0.5, 12.0, 3.0)
        self.btn = {}
        self._make_buttons()
        self.job = None
        self.ai = None
        self.last_result = None
        self.walk = deque()
        self.queue = deque()
        self.held_dir = None

    # ------------------------------------------------------------ khởi tạo
    def _make_buttons(self):
        b = self.btn
        b["undo"] = Button("Hoàn tác", lambda: self.push_cmd("Z"))
        b["redo"] = Button("Tiến lại", lambda: self.push_cmd("Y"))
        b["reset"] = Button("Đặt lại", self.restart)
        b["solve"] = Button("Giải bằng A*", self.start_solve, "primary")
        b["hint"] = Button("Gợi ý", lambda: self.start_solve(hint=True), "teal")
        b["pause"] = Button("Tạm dừng", self.toggle_pause)
        b["stop"] = Button("Dừng", self.stop_ai, "danger")
        b["menu"] = Button("Menu", lambda: self.app.goto("menu"))
        b["next"] = Button("Màn tiếp theo", self.next_level, "primary")
        b["retry"] = Button("Chơi lại", self.restart)
        b["wmenu"] = Button("Danh sách màn", lambda: self.app.goto("select"))

    def load(self, level, key=None):
        self.cancel_job()
        self.level = level
        self.key = key
        self.game = Game(level)
        self.board = BoardView(level)
        self.anim = None
        self.state = "play"          # play | won
        self.ai = None
        self.walk.clear()
        self.queue.clear()
        self.particles.items.clear()
        self.elapsed = 0.0
        self.started = False
        self.ai_used = False
        self.last_result = None
        self.new_record = False
        self.reach = self.game.reachable()
        self.held_dir = None
        self.t_total = 0.0
        self.layout()

    def restart(self):
        self.load(self.level, self.key)

    def enter(self):
        pass

    # ------------------------------------------------------------ bố cục
    def layout(self):
        w, h = self.app.size
        pw = 330 if w >= 1150 else 290
        self.panel = pygame.Rect(w - pw - 16, 16, pw, h - 32)
        self.area = pygame.Rect(16, 16, w - pw - 48, h - 32)
        self.board.layout(pygame.Rect(self.area.x, self.area.y + 56, self.area.w, self.area.h - 70))
        p = self.panel
        x, wd = p.x + 16, p.w - 32
        y = p.y + 150
        # hàng hoàn tác / tiến lại / đặt lại
        gap = 8
        bw = (wd - 2 * gap) // 3
        for i, k in enumerate(("undo", "redo", "reset")):
            self.btn[k].rect = pygame.Rect(x + i * (bw + gap), y, bw, 36)
        y += 36 + 20 + 22  # nhãn mục AI
        self.ai_label_y = y - 22
        half = (wd - gap) // 2
        self.desc_y = y
        y += 44
        self.btn["solve"].rect = pygame.Rect(x, y, half, 40)
        self.btn["hint"].rect = pygame.Rect(x + half + gap, y, half, 40)
        y += 40 + 10
        self.ctrl_y = y
        self.btn["pause"].rect = pygame.Rect(x, y, half, 34)
        self.btn["stop"].rect = pygame.Rect(x + half + gap, y, half, 34)
        self.speed.rect = pygame.Rect(x, y + 92, wd, 22)
        bottom = p.bottom - 16 - 36
        self.btn["menu"].rect = pygame.Rect(x, bottom, wd, 36)
        # nút trên bảng chiến thắng
        cx, cy = self.board.rect.centerx, self.board.rect.centery
        ow = 400
        self.win_rect = pygame.Rect(0, 0, ow, 250)
        self.win_rect.center = (cx, cy)
        r = self.win_rect
        self.btn["next"].rect = pygame.Rect(r.x + 24, r.bottom - 104, r.w - 48, 42)
        self.btn["retry"].rect = pygame.Rect(r.x + 24, r.bottom - 52, (r.w - 56) // 2, 38)
        self.btn["wmenu"].rect = pygame.Rect(r.x + 32 + (r.w - 56) // 2, r.bottom - 52, (r.w - 56) // 2, 38)

    # ------------------------------------------------------------ điều khiển
    def push_cmd(self, c):
        if self.state != "play":
            return
        self.stop_ai(silent=True)
        self.walk.clear()
        if len(self.queue) < 3:
            self.queue.append(c)

    def toggle_pause(self):
        if self.ai:
            self.ai["paused"] = not self.ai["paused"]

    def stop_ai(self, silent=False):
        if self.ai and not silent:
            self.toast.show("Đã dừng AI.", C["muted"])
        self.ai = None

    def cancel_job(self):
        if self.job:
            self.job["cancel"].set()
            self.job = None

    def next_level(self):
        nxt = self.app.book.next_after(self.key)
        if nxt:
            self.app.play(nxt)
        else:
            self.app.goto("select")

    # ------------------------------------------------------------ AI
    def start_solve(self, hint=False):
        if self.state != "play" or self.job:
            return
        self.stop_ai(silent=True)
        self.queue.clear()
        self.walk.clear()
        g = self.game
        lv = Level(self.level.walls, self.level.goals, g.boxes, g.player, self.level.width, self.level.height,
                   self.level.name)
        job = {"cancel": threading.Event(), "info": {"exp": 0, "gen": 0, "t": 0.0}, "res": None,
               "hint": hint, "t0": time.perf_counter()}

        def prog(e, gen, t):
            job["info"].update(exp=e, gen=gen, t=t)

        def run():
            try:
                job["res"] = solve(lv, job["cancel"], max_nodes=1_500_000, max_time=90, progress=prog)
            except Exception as ex:   # không để luồng chết im lặng
                job["err"] = str(ex)

        th = threading.Thread(target=run, daemon=True)
        job["thread"] = th
        self.job = job
        th.start()

    def poll_job(self):
        job = self.job
        if not job or job["thread"].is_alive():
            return
        self.job = None
        res = job.get("res")
        if res is None:
            self.toast.show("AI gặp lỗi: " + job.get("err", "không rõ"), C["bad"])
            return
        if res.status == "cancel":
            return
        if not res.ok:
            self.app.sound.play("bad")
            self.toast.show(STATUS_MSG.get(res.status, "Không tìm thấy lời giải."), C["bad"], 3.6)
            self.last_result = res
            return
        self.last_result = res
        sol = res.solution
        if job["hint"]:
            cut = next((i for i, ch in enumerate(sol) if ch.isupper()), len(sol) - 1)
            sol = sol[:cut + 1]
        if not sol:
            return
        self.begin_playback(sol, hint=job["hint"])

    def begin_playback(self, sol, hint=False):
        self.ai = {"seq": sol, "i": 0, "paused": False, "hint": hint}
        self.ai_used = True
        self.btn["pause"].label = "Tạm dừng"

    # ------------------------------------------------------------ sự kiện
    def handle(self, ev):
        if ev.type == pygame.KEYDOWN:
            k = ev.key
            if k in MOVE_KEYS and self.state == "play":
                self.walk.clear()
                self.stop_ai(silent=True)
                self.held_dir = MOVE_KEYS[k]
                if len(self.queue) < 2:
                    self.queue.append(MOVE_KEYS[k])
                return
            mod = ev.mod & pygame.KMOD_CTRL
            if k == pygame.K_z:
                self.push_cmd("Z")
            elif k == pygame.K_y:
                self.push_cmd("Y")
            elif k == pygame.K_r and not mod:
                self.restart()
            elif k == pygame.K_h:
                self.start_solve(hint=True)
            elif k == pygame.K_SPACE:
                if self.ai:
                    self.toggle_pause()
                else:
                    self.start_solve()
            elif k == pygame.K_n:
                self.next_level()
            elif k == pygame.K_p:
                prv = self.app.book.prev_before(self.key)
                if prv:
                    self.app.play(prv)
            elif k == pygame.K_e:
                self.app.goto("editor", level=self.level)
            elif k == pygame.K_m:
                self.app.sound.muted = not self.app.sound.muted
                self.toast.show("Âm thanh: " + ("tắt" if self.app.sound.muted else "bật"), C["muted"])
            elif k == pygame.K_ESCAPE:
                if self.job:
                    self.cancel_job()
                    self.toast.show("Đã hủy tìm kiếm.", C["muted"])
                elif self.ai:
                    self.stop_ai()
                else:
                    self.app.goto("menu")
            return
        if ev.type == pygame.KEYUP:
            if MOVE_KEYS.get(ev.key) == self.held_dir:
                self.held_dir = None
            return

        if self.speed.handle(ev):
            return
        order = ["undo", "redo", "reset", "solve", "hint", "menu"]
        if self.ai:
            order += ["pause", "stop"]
        if self.state == "won":
            order = ["next", "retry", "wmenu"]
        for k in order:
            if self.btn[k].handle(ev):
                return
        if self.state == "play" and ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            c = self.board.cell_at(ev.pos)
            if c is not None and not self.anim:
                path = self.game.path_to(c)
                if path:
                    self.stop_ai(silent=True)
                    self.queue.clear()
                    self.walk = deque(path)

    # ------------------------------------------------------------ cập nhật
    def update(self, dt):
        self.toast.update(dt)
        self.particles.update(dt)
        for b in self.btn.values():
            b.update(dt)
        self.t_total += dt
        self.poll_job()
        if self.started and self.state == "play":
            self.elapsed += dt
        # trạng thái nút
        g = self.game
        self.btn["undo"].enabled = bool(g.history) and self.state == "play"
        self.btn["redo"].enabled = bool(g.redo_stack) and self.state == "play"
        busy = self.job is not None
        self.btn["solve"].enabled = self.state == "play" and not busy
        self.btn["hint"].enabled = self.state == "play" and not busy
        self.btn["pause"].label = "Tiếp tục" if (self.ai and self.ai["paused"]) else "Tạm dừng"

        # hoạt ảnh hiện tại
        if self.anim:
            a = self.anim
            a.t += dt / a.dur
            if a.t >= 1.0:
                self._finish_anim()
        # nhận lệnh kế tiếp ngay khi rảnh (có thể nhiều bước/khung hình khi tốc độ cao)
        guard = 0
        while self.anim is None and self.state == "play" and guard < 6:
            guard += 1
            if not self._next_command():
                break
            if self.anim is not None:
                break

    def _ai_scale(self):
        return 1.0 / max(0.3, self.speed.value)

    def _next_command(self):
        """Lấy một lệnh từ hàng đợi tay / đường đi chuột / AI / phím giữ. True nếu bắt đầu hoạt ảnh."""
        cmd, from_ai = None, False
        if self.queue:
            cmd = self.queue.popleft()
        elif self.walk:
            cmd = self.walk.popleft()
        elif self.ai and not self.ai["paused"]:
            ai = self.ai
            if ai["i"] >= len(ai["seq"]):
                self.ai = None
                return False
            cmd = ai["seq"][ai["i"]]
            ai["i"] += 1
            from_ai = True
        elif self.held_dir:
            cmd = self.held_dir
        if cmd is None:
            return False

        g = self.game
        if cmd == "Z":
            mv = g.undo()
            if mv:
                self.anim = Anim("undo", mv, BASE_DUR * 0.8)
                self.reach = None
            return mv is not None
        if cmd == "Y":
            mv = g.redo()
            if mv:
                self.anim = Anim("move", mv, BASE_DUR)
                self.reach = None
            return mv is not None
        mv = g.try_move(cmd)
        if mv is None:
            if from_ai:
                self.ai = None
                self.toast.show("Lời giải không còn khớp với bàn chơi.", C["bad"])
            else:
                self.walk.clear()
                self.anim = Anim("bump", None, 0.12, d=cmd.lower())
            return self.anim is not None
        self.started = True
        self.reach = None
        dur = BASE_DUR * (self._ai_scale() if (from_ai or self.ai) else 1.0)
        if from_ai and self.speed.value >= 10:
            dur = 0.02
        dur = max(0.02, dur)
        self.anim = Anim("move", mv, dur)
        return True

    def _finish_anim(self):
        a, self.anim = self.anim, None
        if a.kind == "bump":
            return
        mv = a.mv
        if a.kind == "move" and mv.push:
            if mv.bto in self.level.goals:
                cx, cy = self.board.center(mv.bto)
                self.particles.burst(cx, cy, C["teal"], 18, 170, .7, 4.5)
                self.particles.burst(cx, cy, C["accent"], 8, 110, .5, 3.5)
                self.app.sound.play("goal")
            else:
                self.app.sound.play("push")
        if self.reach is None:
            self.reach = self.game.reachable()
        if self.game.solved and self.state == "play":
            self._win()

    def _win(self):
        self.state = "won"
        self.queue.clear()
        self.walk.clear()
        self.ai = None
        self.particles.confetti(self.app.size[0])
        self.app.sound.play("win")
        g = self.game
        self.new_record = False
        if self.key:
            self.new_record = self.app.progress.record(self.key, g.moves, g.pushes, self.elapsed, self.ai_used)

    # ------------------------------------------------------------ vẽ
    def _entity_positions(self):
        """Trả về (vị trí pixel người, danh sách (ô, pixel) cho hộp đang trượt, ô hộp cần bỏ khỏi vẽ tĩnh)."""
        g, b = self.game, self.board
        pp = b.px(g.player)
        moving_box, skip = None, None
        rnd = lambda v: (int(round(v[0])), int(round(v[1])))
        a = self.anim
        if a is not None:
            k = ease(a.t)
            if a.kind == "bump":
                dx, dy = DIRS[a.d]
                off = math.sin(math.pi * min(1.0, a.t)) * 0.14 * b.tile
                pp = rnd((pp[0] + dx * off, pp[1] + dy * off))
            else:
                mv = a.mv
                if a.kind == "move":
                    p0, p1 = mv.pfrom, mv.pto
                else:
                    p0, p1 = mv.pto, mv.pfrom
                x0, y0 = b.px(p0)
                x1, y1 = b.px(p1)
                pp = rnd((x0 + (x1 - x0) * k, y0 + (y1 - y0) * k))
                if mv.push:
                    if a.kind == "move":
                        f, t_ = mv.bfrom, mv.bto
                    else:
                        f, t_ = mv.bto, mv.bfrom
                    fx, fy = b.px(f)
                    tx, ty = b.px(t_)
                    skip = t_
                    moving_box = (t_, rnd((fx + (tx - fx) * k, fy + (ty - fy) * k)))
        return pp, moving_box, skip

    def draw(self, surf):
        from .ui import background
        background(surf)
        b, sp, g = self.board, self.board.sprites, self.game
        f = self.fonts
        # tiêu đề khu chơi
        text(surf, f.get(26, True), self.level.name, (self.area.x + 6, self.area.y + 2), C["text"])
        sub = f"{len(self.level.boxes)} hộp · {self.level.width}×{self.level.height}"
        text(surf, f.get(15), sub, (self.area.x + 8, self.area.y + 34), C["muted"])

        b.draw_static(surf)
        t = b.tile
        # nhịp đập của đích
        ph = (math.sin(self.t_total * 3.2) + 1) / 2
        for gl in self.level.goals:
            if gl not in g.boxes:
                cx, cy = b.center(gl)
                pygame.draw.circle(surf, mix(C["floor_a"], C["teal"], .25 + .35 * ph), (int(cx), int(cy)),
                                   int(t * (.30 + .1 * ph)), 2)
        # ô đang rê chuột (đi tới được)
        if self.reach is not None and self.state == "play" and not self.job:
            c = b.cell_at(pygame.mouse.get_pos())
            if c in self.reach and c != g.player:
                r = pygame.Rect(b.px(c), (t, t)).inflate(-4, -4)
                hl = pygame.Surface(r.size, pygame.SRCALPHA)
                pygame.draw.rect(hl, (255, 255, 255, 38), hl.get_rect(), border_radius=6)
                pygame.draw.rect(hl, (255, 255, 255, 110), hl.get_rect(), width=2, border_radius=6)
                surf.blit(hl, r.topleft)

        pp, moving_box, skip = self._entity_positions()
        # hộp tĩnh
        for bx in sorted(g.boxes, key=lambda c: c[1]):
            if bx == skip:
                continue
            x, y = b.px(bx)
            surf.blit(sp.shadow, (x, y))
            surf.blit(sp.box_ok if bx in self.level.goals else sp.box, (x, y))
        # người
        bob = 0
        if self.anim is not None and self.anim.kind in ("move", "undo"):
            bob = -math.sin(math.pi * min(1.0, self.anim.t)) * t * .07
        idle = math.sin(self.t_total * 3) * t * .012
        surf.blit(sp.shadow, pp)
        # hộp đang trượt vẽ dưới người nếu người ở phía trên, ngược lại vẽ sau để che đúng thứ tự
        if moving_box:
            cell, (mx, my) = moving_box
            surf.blit(sp.shadow, (mx, my))
            surf.blit(sp.box_ok if cell in self.level.goals else sp.box, (mx, my))
        surf.blit(sp.player[g.facing], (pp[0], int(pp[1] + bob + idle)))

        self.particles.draw(surf)
        self._draw_panel(surf)
        if self.job:
            self._draw_solving(surf)
        if self.state == "won":
            self._draw_win(surf)
        self.toast.draw(surf, f)

    def _draw_panel(self, surf):
        f, p, g = self.fonts, self.panel, self.game
        panel(surf, p, C["panel"], 18, C["line"])
        x, wd = p.x + 16, p.w - 32
        text(surf, f.get(13, True), "THỐNG KÊ", (x, p.y + 16), C["muted"])
        cols = [("Bước", g.moves), ("Đẩy", g.pushes), ("Thời gian", f"{int(self.elapsed) // 60:02d}:{int(self.elapsed) % 60:02d}")]
        cw = wd // 3
        for i, (lab, val) in enumerate(cols):
            cx = x + i * cw
            text(surf, f.get(28, True), val, (cx, p.y + 36), C["text"])
            text(surf, f.get(13), lab, (cx, p.y + 70), C["muted"])
        # thanh tiến độ hộp
        n, m = g.boxes_on_goal, len(self.level.goals)
        bar = pygame.Rect(x, p.y + 100, wd, 10)
        pygame.draw.rect(surf, C["panel2"], bar, border_radius=5)
        if m:
            pygame.draw.rect(surf, C["good"], pygame.Rect(bar.x, bar.y, int(bar.w * n / m), bar.h), border_radius=5)
        text(surf, f.get(14), f"Hộp đúng chỗ: {n}/{m}", (x, p.y + 116), C["text"])
        best = self.app.progress.best(self.key) if self.key else None
        if best and best.get("ai_only"):
            best = None
        text(surf, f.get(14), f"Kỷ lục: {best['moves']} bước" if best else "Kỷ lục: --", (p.right - 16, p.y + 116),
             C["accent"] if best else C["muted"], "topright")

        for k in ("undo", "redo", "reset"):
            self.btn[k].draw(surf, f, 15)
        text(surf, f.get(13, True), "AI TÌM LỜI GIẢI", (x, self.ai_label_y + 6), C["muted"])
        for i, ln in enumerate(wrap_text(f.get(13), ALGO_DESC, wd)[:3]):
            text(surf, f.get(13), ln, (x, self.desc_y + 4 + i * 15), C["muted"])
        self.btn["solve"].draw(surf, f, 16)
        self.btn["hint"].draw(surf, f, 16)

        # vùng điều khiển phát / kết quả
        y = self.ctrl_y
        if self.ai:
            self.btn["pause"].draw(surf, f, 15)
            self.btn["stop"].draw(surf, f, 15)
            self.speed.draw(surf, f)
            ai = self.ai
            tag = "Gợi ý" if ai["hint"] else ALGO_NAME
            text(surf, f.get(13), f"{tag}: bước {ai['i']}/{len(ai['seq'])}", (x, y + 44), C["text"])
            bar = pygame.Rect(x, y + 64, wd, 6)
            pygame.draw.rect(surf, C["panel2"], bar, border_radius=3)
            pygame.draw.rect(surf, C["accent"], pygame.Rect(bar.x, bar.y, int(bar.w * ai["i"] / max(1, len(ai["seq"]))),
                                                            bar.h), border_radius=3)
        elif self.last_result and self.last_result.ok:
            r = self.last_result
            text(surf, f.get(13, True), f"Kết quả {ALGO_NAME}", (x, y + 4), C["accent"])
            lines = [f"{r.pushes} lần đẩy · {r.moves} bước",
                     f"{r.expanded:,} nút mở rộng · {r.elapsed * 1000:.0f} ms" if r.elapsed < 1 else f"{r.expanded:,} nút mở rộng · {r.elapsed:.2f}s"]
            for i, ln in enumerate(lines):
                text(surf, f.get(14), ln, (x, y + 26 + i * 20), C["text"])
            self.speed.draw(surf, f)
        else:
            text(surf, f.get(13), "Phím: ←↑→↓ / WASD đi · Z hoàn tác · R đặt lại", (x, y + 6), C["muted"])
            text(surf, f.get(13), "Space: AI giải (A*) · H: gợi ý", (x, y + 24), C["muted"])
            text(surf, f.get(13), "Click ô sàn để tự đi tới · E: sửa màn", (x, y + 42), C["muted"])
        self.btn["menu"].draw(surf, f, 15)

    def _draw_solving(self, surf):
        job = self.job
        w, h = surf.get_size()
        shade = pygame.Surface((w, h), pygame.SRCALPHA)
        shade.fill((8, 10, 26, 150))
        surf.blit(shade, (0, 0))
        r = pygame.Rect(0, 0, 420, 170)
        r.center = self.board.rect.center
        panel(surf, r, C["panel"], 18, C["accent"])
        f = self.fonts
        info = job["info"]
        el = time.perf_counter() - job["t0"]
        text(surf, f.get(22, True), f"AI đang tìm lời giải · {ALGO_NAME}", (r.centerx, r.y + 34), C["text"], "center")
        for i in range(10):
            a = self.t_total * 5 + i * math.tau / 10
            k = ((i / 10) - (self.t_total * 1.6 % 1)) % 1
            pygame.draw.circle(surf, mix(C["panel2"], C["accent"], 1 - k),
                               (int(r.centerx + math.cos(a) * 0 + (i - 4.5) * 22), r.y + 72), 7)
        text(surf, f.get(15), f"{info['exp']:,} nút đã mở · {info['gen']:,} trạng thái · {el:.1f}s",
             (r.centerx, r.y + 110), C["muted"], "center")
        text(surf, f.get(13), "Nhấn Esc để hủy", (r.centerx, r.y + 140), C["muted"], "center")

    def _draw_win(self, surf):
        r, f = self.win_rect, self.fonts
        w, h = surf.get_size()
        shade = pygame.Surface((w, h), pygame.SRCALPHA)
        shade.fill((8, 10, 26, 120))
        surf.blit(shade, (0, 0))
        self.particles.draw(surf)
        panel(surf, r, C["panel"], 20, C["good"])
        text(surf, f.get(34, True), "Hoàn thành!", (r.centerx, r.y + 40), C["good"], "center", shadow=True)
        g = self.game
        msg = f"{g.moves} bước · {g.pushes} lần đẩy · {int(self.elapsed)}s"
        text(surf, f.get(17), msg, (r.centerx, r.y + 84), C["text"], "center")
        if self.ai_used:
            text(surf, f.get(14), "AI đã hỗ trợ - không tính kỷ lục", (r.centerx, r.y + 112), C["muted"], "center")
        elif self.new_record:
            text(surf, f.get(15, True), "★ Kỷ lục mới!", (r.centerx, r.y + 112), C["accent"], "center")
        self.btn["next"].draw(surf, f, 17)
        self.btn["retry"].draw(surf, f, 15)
        self.btn["wmenu"].draw(surf, f, 15)
