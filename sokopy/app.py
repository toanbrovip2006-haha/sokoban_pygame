"""Ứng dụng chính: vòng lặp pygame, quản lý màn hình, danh sách màn, tiến trình, menu."""
from __future__ import annotations

import glob
import json
import math
import os
import random
import re

import pygame

from .board import draw_mini
from .core import Level
from .editor_screen import EditorScreen
from .game_screen import GameScreen
from .generator import generate_level
from .ui import C, Button, Fonts, Sound, Sprites, Toast, background, panel, text

from .paths import BASE, CUSTOM_DIR, LEVEL_DIR, natural as _natural

PROGRESS_FILE = os.path.join(BASE, "progress.json")


class LevelBook:
    """Danh sách màn: các màn có sẵn trong levels/ và màn tự tạo trong levels/custom/."""

    def __init__(self):
        self.items = []
        self.reload()

    def reload(self):
        items = []
        for i, f in enumerate(sorted(glob.glob(os.path.join(LEVEL_DIR, "*.txt")), key=_natural)):
            try:
                lv = Level.from_file(f, f"Màn {len(items) + 1}")
            except Exception:
                continue
            if lv.is_valid():
                items.append({"key": os.path.basename(f), "level": lv, "custom": False})
        n = 0
        for f in sorted(glob.glob(os.path.join(CUSTOM_DIR, "*.txt")), key=_natural):
            try:
                n += 1
                lv = Level.from_file(f, f"Của tôi {n}")
            except Exception:
                continue
            if lv.is_valid():
                items.append({"key": "custom/" + os.path.basename(f), "level": lv, "custom": True})
        self.items = items

    def index(self, key):
        for i, it in enumerate(self.items):
            if it["key"] == key:
                return i
        return -1

    def next_after(self, key):
        i = self.index(key)
        return self.items[i + 1] if 0 <= i < len(self.items) - 1 else None

    def prev_before(self, key):
        i = self.index(key)
        return self.items[i - 1] if i > 0 else None


class Progress:
    def __init__(self):
        self.data = {}
        try:
            with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
                self.data = json.load(f)
        except Exception:
            self.data = {}

    def best(self, key):
        return self.data.get(key)

    def done(self, key):
        return key in self.data

    def last_key(self):
        return self.data.get("_last")

    def set_last(self, key):
        self.data["_last"] = key
        self._save()

    def record(self, key, moves, pushes, secs, ai_used):
        cur = self.data.get(key)
        new = False
        if cur is None:
            self.data[key] = {"moves": moves if not ai_used else 10 ** 6, "pushes": pushes, "time": round(secs, 1),
                              "ai_only": ai_used}
            new = not ai_used
        elif not ai_used and (cur.get("ai_only") or moves < cur["moves"]):
            self.data[key] = {"moves": moves, "pushes": pushes, "time": round(secs, 1), "ai_only": False}
            new = True
        self._save()
        return new

    def _save(self):
        try:
            with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
        except Exception:
            pass


# ====================================================================== menu
class MenuScreen:
    def __init__(self, app):
        self.app = app
        self.fonts = app.fonts
        self.t = 0.0
        self.btn = {
            "continue": Button("Tiếp tục", self.cont, "primary"),
            "select": Button("Chọn màn", lambda: app.goto("select")),
            "random": Button("Màn ngẫu nhiên (AI kiểm chứng)", self.random_level),
            "editor": Button("Trình soạn thảo", lambda: app.goto("editor")),
            "quit": Button("Thoát", app.quit),
        }
        self.toast = Toast()
        self.floaters = [(random.random(), random.random(), random.uniform(.4, 1.0), random.random() * 6.28,
                          random.choice((0, 1))) for _ in range(16)]
        self.sprites = None

    def enter(self):
        self.layout()

    def cont(self):
        book, prog = self.app.book, self.app.progress
        key = prog.last_key()
        it = book.items[book.index(key)] if key and book.index(key) >= 0 else None
        if it is None:
            it = next((x for x in book.items if not prog.done(x["key"])), book.items[0] if book.items else None)
        if it:
            self.app.play(it)

    def random_level(self):
        for _ in range(400):
            n = random.choice((2, 3, 3, 4))
            w, h = random.choice(((8, 7), (9, 8), (10, 8)))
            lv = generate_level(random.randrange(10 ** 6), w, h, n, 25 * n + 20, name="Ngẫu nhiên")
            if lv and lv.width <= 16 and lv.height <= 13:
                from .solver import solve
                r = solve(lv, max_time=1.0)
                if r.ok and r.pushes >= 8:
                    lv.name = f"Ngẫu nhiên · {n} hộp"
                    self.app.play_level(lv, None)
                    return
        self.toast.show("Không sinh được màn, thử lại nhé.", C["bad"])

    def layout(self):
        w, h = self.app.size
        bw, bh = 340, 50
        y0 = h // 2 - 30
        for i, k in enumerate(("continue", "select", "random", "editor", "quit")):
            self.btn[k].rect = pygame.Rect((w - bw) // 2, y0 + i * (bh + 12), bw, bh)

    def handle(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.cont()
            elif ev.key == pygame.K_ESCAPE:
                self.app.quit()
            return
        for b in self.btn.values():
            if b.handle(ev):
                return

    def update(self, dt):
        self.t += dt
        self.toast.update(dt)
        for b in self.btn.values():
            b.update(dt)

    def draw(self, surf):
        background(surf)
        w, h = surf.get_size()
        if self.sprites is None:
            self.sprites = Sprites(52)
        for fx, fy, sp, ph, kind in self.floaters:
            x = fx * w + math.sin(self.t * .4 * sp + ph) * 30
            y = (fy * (h + 120) - self.t * 18 * sp) % (h + 120) - 60
            img = (self.sprites.box if kind == 0 else self.sprites.box_ok).copy()
            img.set_alpha(34)
            surf.blit(img, (x, y))
        f = self.fonts
        text(surf, f.get(84, True), "SOKOBAN", (w // 2, h // 2 - 190), C["accent"], "center", shadow=True)
        text(surf, f.get(20), "Trò chơi đẩy hộp & ứng dụng AI tìm kiếm lời giải", (w // 2, h // 2 - 128), C["text"],
             "center")
        text(surf, f.get(15), "BFS · Greedy · A* · A* trọng số · Mạng nơ-ron", (w // 2, h // 2 - 98), C["muted"], "center")
        done = sum(1 for it in self.app.book.items if self.app.progress.done(it["key"]))
        tot = len(self.app.book.items)
        self.btn["continue"].label = "Tiếp tục" if done else "Bắt đầu chơi"
        for b in self.btn.values():
            b.draw(surf, f, 19)
        text(surf, f.get(14), f"Đã hoàn thành {done}/{tot} màn", (w // 2, h - 54), C["muted"], "center")
        text(surf, f.get(13), "F11: toàn màn hình · M: tắt/bật âm thanh", (w // 2, h - 30), C["muted"], "center")
        self.toast.draw(surf, f)


# ====================================================================== chọn màn
class SelectScreen:
    CW, CH = 210, 186

    def __init__(self, app):
        self.app = app
        self.fonts = app.fonts
        self.scroll = 0.0
        self.back = Button("Menu", lambda: app.goto("menu"))
        self.hover = -1

    def enter(self):
        self.app.book.reload()
        self.layout()

    def layout(self):
        w, h = self.app.size
        self.back.rect = pygame.Rect(w - 150, 24, 110, 38)
        self.cols = max(1, (w - 80) // (self.CW + 16))
        self.x0 = (w - (self.cols * (self.CW + 16) - 16)) // 2

    def card_rect(self, i):
        r, c = divmod(i, self.cols)
        return pygame.Rect(self.x0 + c * (self.CW + 16), 100 + r * (self.CH + 16) - int(self.scroll), self.CW, self.CH)

    def handle(self, ev):
        items = self.app.book.items
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.app.goto("menu")
        elif ev.type == pygame.MOUSEWHEEL:
            self.scroll = max(0, self.scroll - ev.y * 50)
        elif ev.type == pygame.MOUSEMOTION:
            self.hover = next((i for i in range(len(items)) if self.card_rect(i).collidepoint(ev.pos)
                               and ev.pos[1] > 90), -1)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and ev.pos[1] > 90:
            for i, it in enumerate(items):
                if self.card_rect(i).collidepoint(ev.pos):
                    self.app.play(it)
                    return
        self.back.handle(ev)

    def update(self, dt):
        self.back.update(dt)
        rows = (len(self.app.book.items) + self.cols - 1) // self.cols
        total = 100 + rows * (self.CH + 16)
        self.scroll = max(0, min(self.scroll, max(0, total - self.app.size[1] + 10)))

    def draw(self, surf):
        background(surf)
        f = self.fonts
        text(surf, f.get(32, True), "Chọn màn chơi", (40, 24), C["text"])
        prog = self.app.progress
        for i, it in enumerate(self.app.book.items):
            r = self.card_rect(i)
            if r.bottom < 90 or r.y > surf.get_height():
                continue
            done = prog.done(it["key"])
            hov = (i == self.hover)
            panel(surf, r.move(0, -4 if hov else 0), C["panel2"] if hov else C["panel"], 16,
                  C["good"] if done else (C["accent"] if hov else C["line"]))
            rr = r.move(0, -4 if hov else 0)
            draw_mini(surf, it["level"], pygame.Rect(rr.x + 12, rr.y + 12, rr.w - 24, 100))
            text(surf, f.get(17, True), it["level"].name, (rr.x + 14, rr.y + 124), C["text"])
            lv = it["level"]
            text(surf, f.get(13), f"{len(lv.boxes)} hộp · {lv.width}×{lv.height}", (rr.x + 14, rr.y + 148), C["muted"])
            b = prog.best(it["key"])
            if b and not b.get("ai_only"):
                text(surf, f.get(13, True), f"{b['moves']} bước", (rr.right - 14, rr.y + 148), C["accent"], "topright")
            if done:
                pygame.draw.circle(surf, C["good"], (rr.right - 22, rr.y + 24), 12)
                pygame.draw.lines(surf, (10, 40, 24), False,
                                  [(rr.right - 28, rr.y + 24), (rr.right - 23, rr.y + 29), (rr.right - 15, rr.y + 19)], 3)
        # che phần đầu khi cuộn
        pygame.draw.rect(surf, C["bg1"], (0, 0, surf.get_width(), 84))
        text(surf, f.get(32, True), "Chọn màn chơi", (40, 24), C["text"])
        self.back.draw(surf, f, 16)


# ====================================================================== ứng dụng
class App:
    MIN_W, MIN_H = 1000, 700

    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Sokoban · Trò chơi & AI tìm kiếm lời giải")
        self.screen = pygame.display.set_mode((1240, 780), pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.fonts = Fonts()
        self.sound = Sound()
        self.book = LevelBook()
        self.progress = Progress()
        self.custom_dir = CUSTOM_DIR
        self.running = True
        self.menu = MenuScreen(self)
        self.select = SelectScreen(self)
        self.game = GameScreen(self)
        self.editor = EditorScreen(self)
        self.cur = None
        self.goto("menu")

    @property
    def size(self):
        return self.screen.get_size()

    def goto(self, name, **kw):
        scr = {"menu": self.menu, "select": self.select, "game": self.game,
               "editor": self.editor}[name]
        if name == "game" and not self.game.level:
            name, scr = "menu", self.menu
        self.cur = scr
        scr.enter(**kw)
        scr.layout()

    def play(self, item):
        self.progress.set_last(item["key"])
        self.play_level(item["level"], item["key"])

    def play_level(self, level, key):
        self.game.load(level, key)
        self.cur = self.game

    def quit(self):
        self.running = False

    def relayout(self):
        for s in (self.menu, self.select, self.editor):
            s.layout()
        if self.game.level is not None:
            self.game.layout()

    def run(self):
        while self.running:
            dt = min(0.05, self.clock.tick(60) / 1000.0)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                elif ev.type == pygame.VIDEORESIZE:
                    w, h = max(self.MIN_W, ev.w), max(self.MIN_H, ev.h)
                    if (w, h) != (ev.w, ev.h):
                        self.screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)
                    else:
                        self.screen = pygame.display.get_surface()
                    self.relayout()
                elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                    self.screen = pygame.display.get_surface()
                    self.relayout()
                else:
                    self.cur.handle(ev)
            self.cur.update(dt)
            self.cur.draw(self.screen)
            pygame.display.flip()
        pygame.quit()


def main():
    App().run()
