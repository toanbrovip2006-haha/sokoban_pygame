"""Trình soạn thảo màn chơi: vẽ bằng chuột, kiểm tra hợp lệ, giải thử, lưu file."""
from __future__ import annotations

import os
import threading

import pygame

from .core import Level
from .solver import solve
from .ui import C, Button, Sprites, Toast, background, panel, text

GW, GH = 22, 15
TOOLS = [("wall", "Tường", "1"), ("floor", "Xóa / Sàn", "2"), ("goal", "Đích", "3"), ("box", "Hộp", "4"),
         ("player", "Người chơi", "5")]


class EditorScreen:
    def __init__(self, app):
        self.app = app
        self.fonts = app.fonts
        self.toast = Toast()
        self.tool = "wall"
        self.sprites = None
        self.tile = 0
        self.job = None
        self.btn = {}
        for k, lab, hk in TOOLS:
            self.btn[k] = Button(f"{lab}   [{hk}]", (lambda kk=k: self.set_tool(kk)))
        self.btn["play"] = Button("Chơi thử", self.play, "primary")
        self.btn["solve"] = Button("Giải thử bằng A*", self.try_solve, "teal")
        self.btn["save"] = Button("Lưu màn", self.save)
        self.btn["clear"] = Button("Xóa hết", self.clear, "danger")
        self.btn["menu"] = Button("Menu", lambda: self.cancel() or self.app.goto("menu"))
        self.clear()

    def set_tool(self, k):
        self.tool = k

    def enter(self, level=None):
        self.cancel()
        if level is not None:
            self.load_level(level)
        self.layout()

    def load_level(self, lv):
        self.clear(silent=True)
        ox, oy = (GW - lv.width) // 2, (GH - lv.height) // 2
        if ox < 0 or oy < 0:
            self.toast.show("Màn quá lớn so với khung soạn thảo.", C["bad"])
            return
        self.walls = {(x + ox, y + oy) for x, y in lv.walls}
        self.goals = {(x + ox, y + oy) for x, y in lv.goals}
        self.boxes = {(x + ox, y + oy) for x, y in lv.boxes}
        self.player = (lv.player[0] + ox, lv.player[1] + oy) if lv.player else None

    def clear(self, silent=False):
        self.walls, self.goals, self.boxes, self.player = set(), set(), set(), None
        if not silent:
            self.toast.show("Đã xóa bàn vẽ.", C["muted"])

    # ---------------------------------------------------------------- dữ liệu
    def build_level(self):
        tmp = Level(self.walls, self.goals, self.boxes, self.player, GW, GH, "Màn của tôi")
        lines = tmp.to_lines()
        return Level.from_lines(lines, "Màn của tôi")

    def check(self):
        if not self.walls and not self.boxes:
            self.toast.show("Bàn vẽ đang trống.", C["bad"])
            return None
        lv = self.build_level()
        errs = lv.validate()
        if errs:
            self.toast.show(errs[0], C["bad"], 3.4)
            return None
        return lv

    def play(self):
        lv = self.check()
        if lv:
            self.app.play_level(lv, None)

    def save(self):
        lv = self.check()
        if not lv:
            return
        os.makedirs(self.app.custom_dir, exist_ok=True)
        n = 1
        while os.path.exists(os.path.join(self.app.custom_dir, f"custom_{n:02d}.txt")):
            n += 1
        path = os.path.join(self.app.custom_dir, f"custom_{n:02d}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(lv.to_text())
        self.app.book.reload()
        self.toast.show(f"Đã lưu: levels/custom/custom_{n:02d}.txt", C["good"])

    def try_solve(self):
        if self.job:
            return
        lv = self.check()
        if not lv:
            return
        job = {"cancel": threading.Event(), "res": None}
        self.job = job
        self.toast.show("Đang kiểm tra bằng A*…", C["accent"], 30)

        def run():
            job["res"] = solve(lv, job["cancel"], max_nodes=1_000_000, max_time=40)
        job["th"] = threading.Thread(target=run, daemon=True)
        job["th"].start()

    def cancel(self):
        if self.job:
            self.job["cancel"].set()
            self.job = None

    # ---------------------------------------------------------------- bố cục
    def layout(self):
        w, h = self.app.size
        pw = 280
        self.panel = pygame.Rect(w - pw - 16, 16, pw, h - 32)
        area = pygame.Rect(16, 60, w - pw - 48, h - 90)
        t = max(16, min(56, int(min(area.w / GW, area.h / GH))))
        if t != self.tile:
            self.tile = t
            self.sprites = Sprites(t)
        self.grid = pygame.Rect(0, 0, t * GW, t * GH)
        self.grid.center = area.center
        x, wd = self.panel.x + 16, self.panel.w - 32
        y = self.panel.y + 52
        for k, _, _ in TOOLS:
            self.btn[k].rect = pygame.Rect(x, y, wd, 36)
            y += 42
        y += 18
        for k in ("play", "solve", "save", "clear"):
            self.btn[k].rect = pygame.Rect(x, y, wd, 38)
            y += 46
        self.btn["menu"].rect = pygame.Rect(x, self.panel.bottom - 54, wd, 38)

    # ---------------------------------------------------------------- sự kiện
    def cell(self, pos):
        if not self.grid.collidepoint(pos):
            return None
        return ((pos[0] - self.grid.x) // self.tile, (pos[1] - self.grid.y) // self.tile)

    def paint(self, c, erase=False):
        if c is None:
            return
        tool = "floor" if erase else self.tool
        if tool == "floor":
            self.walls.discard(c)
            self.goals.discard(c)
            self.boxes.discard(c)
            if self.player == c:
                self.player = None
        elif tool == "wall":
            self.goals.discard(c)
            self.boxes.discard(c)
            if self.player == c:
                self.player = None
            self.walls.add(c)
        elif tool == "goal":
            self.walls.discard(c)
            self.goals.add(c)
        elif tool == "box":
            self.walls.discard(c)
            self.boxes.add(c)
        elif tool == "player":
            self.walls.discard(c)
            self.boxes.discard(c)
            self.player = c

    def handle(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.cancel()
                self.app.goto("menu")
            for i, (k, _, _) in enumerate(TOOLS):
                if ev.key == pygame.K_1 + i:
                    self.tool = k
            return
        for b in self.btn.values():
            if b.handle(ev):
                return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            c = self.cell(ev.pos)
            if c is not None:
                self.paint(c, erase=(ev.button == 3))
        elif ev.type == pygame.MOUSEMOTION and (ev.buttons[0] or ev.buttons[2]):
            c = self.cell(ev.pos)
            if c is not None and self.tool != "player":
                self.paint(c, erase=bool(ev.buttons[2]))
            elif c is not None and ev.buttons[2]:
                self.paint(c, erase=True)

    def update(self, dt):
        self.toast.update(dt)
        for b in self.btn.values():
            b.update(dt)
        for k, _, _ in TOOLS:
            self.btn[k].active = (k == self.tool)
        job = self.job
        if job and not job["th"].is_alive():
            self.job = None
            r = job["res"]
            if r is None:
                self.toast.show("Có lỗi khi giải thử.", C["bad"])
            elif r.ok:
                self.toast.show(f"Có lời giải: {r.pushes} lần đẩy, {r.moves} bước ({r.elapsed:.2f}s)", C["good"], 4)
            elif r.status == "nosol":
                self.toast.show("Màn này VÔ NGHIỆM.", C["bad"], 4)
            else:
                self.toast.show("Chưa kết luận được (quá giới hạn). Màn có thể rất khó.", C["accent"], 4)
        self.btn["solve"].enabled = self.job is None

    # ---------------------------------------------------------------- vẽ
    def draw(self, surf):
        background(surf)
        f, t, sp = self.fonts, self.tile, self.sprites
        text(surf, f.get(26, True), "Trình soạn thảo màn chơi", (20, 14), C["text"])
        text(surf, f.get(14), "Chuột trái: vẽ · Chuột phải: xóa · kéo để vẽ liên tục", (22, 42), C["muted"])
        g = self.grid
        pygame.draw.rect(surf, (10, 12, 28), g.inflate(10, 10), border_radius=10)
        for x in range(GW):
            for y in range(GH):
                c = (x, y)
                px = (g.x + x * t, g.y + y * t)
                if c in self.walls:
                    surf.blit(sp.wall[False], px)
                    continue
                surf.blit(sp.floor[(x + y) & 1], px)
                pygame.draw.rect(surf, (34, 38, 76), (*px, t, t), 1)
                if c in self.goals:
                    surf.blit(sp.goal, px)
                if c in self.boxes:
                    surf.blit(sp.box_ok if c in self.goals else sp.box, px)
        if self.player:
            surf.blit(sp.player["d"], (g.x + self.player[0] * t, g.y + self.player[1] * t))
        hc = self.cell(pygame.mouse.get_pos())
        if hc:
            pygame.draw.rect(surf, C["accent"], (g.x + hc[0] * t, g.y + hc[1] * t, t, t), 2, border_radius=4)
        panel(surf, self.panel, C["panel"], 18, C["line"])
        text(surf, f.get(13, True), "CÔNG CỤ", (self.panel.x + 16, self.panel.y + 22), C["muted"])
        for b in self.btn.values():
            b.draw(surf, f, 15)
        lv_info = f"Hộp {len(self.boxes)} · Đích {len(self.goals)}"
        text(surf, f.get(14), lv_info, (self.panel.x + 16, self.panel.bottom - 80), C["muted"])
        self.toast.draw(surf, f)
