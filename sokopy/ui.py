"""Thành phần giao diện dùng chung: màu sắc, font, sprite vẽ bằng code, hạt hiệu ứng, nút, slider."""
from __future__ import annotations

import math
import random
from array import array

import pygame

# ------------------------------------------------------------------ màu sắc
C = dict(
    bg1=(13, 15, 34), bg2=(33, 37, 78),
    panel=(23, 26, 52), panel2=(36, 40, 80), line=(62, 68, 118),
    text=(234, 236, 248), muted=(140, 146, 188),
    accent=(255, 183, 77), accent_d=(214, 138, 30),
    teal=(61, 214, 198), good=(96, 216, 142), bad=(255, 105, 130), blue=(112, 152, 255),
    floor_a=(44, 49, 92), floor_b=(48, 54, 100),
    wall_top=(112, 122, 178), wall_mid=(86, 95, 148), wall_dark=(52, 58, 100),
)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(int(lerp(a, b, t)) for a, b in zip(c1, c2))


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ font
class Fonts:
    NAMES = "segoeui,helveticaneue,arial,dejavusans,notosans,freesans,liberationsans"

    def __init__(self):
        self.cache = {}

    def get(self, size, bold=False):
        key = (size, bold)
        if key not in self.cache:
            try:
                f = pygame.font.SysFont(self.NAMES, size, bold=bold)
            except Exception:
                f = pygame.font.Font(None, int(size * 1.2))
            self.cache[key] = f
        return self.cache[key]


def text(surf, font, s, pos, color=None, anchor="topleft", shadow=False):
    color = color or C["text"]
    img = font.render(str(s), True, color)
    r = img.get_rect()
    setattr(r, anchor, pos)
    if shadow:
        sh = font.render(str(s), True, (0, 0, 0))
        sh.set_alpha(110)
        surf.blit(sh, (r.x + 2, r.y + 2))
    surf.blit(img, r)
    return r


def fit_text(font, s, max_w):
    """Cắt chuỗi cho vừa chiều rộng, thêm '…'."""
    if font.size(s)[0] <= max_w:
        return s
    while s and font.size(s + "…")[0] > max_w:
        s = s[:-1]
    return s + "…"


def wrap_text(font, s, max_w):
    words, lines, cur = s.split(" "), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if font.size(t)[0] <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def panel(surf, rect, color=None, radius=14, border=None, alpha=235):
    rect = pygame.Rect(rect)
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(layer, (*(color or C["panel"]), alpha), layer.get_rect(), border_radius=radius)
    if border:
        pygame.draw.rect(layer, (*border, 255), layer.get_rect(), width=1, border_radius=radius)
    surf.blit(layer, rect.topleft)


_bg_cache = {}


def background(surf):
    size = surf.get_size()
    if size not in _bg_cache:
        _bg_cache.clear()
        w, h = size
        bg = pygame.Surface((1, h))
        for y in range(h):
            bg.set_at((0, y), mix(C["bg1"], C["bg2"], (y / max(1, h - 1)) ** 1.2))
        _bg_cache[size] = pygame.transform.scale(bg, (w, h))
    surf.blit(_bg_cache[size], (0, 0))


# ------------------------------------------------------------------ sprite
def _ss(size, draw, k=3):
    """Vẽ ở độ phân giải gấp k rồi thu nhỏ -> mép mịn (anti-alias)."""
    big = pygame.Surface((size * k, size * k), pygame.SRCALPHA)
    draw(big, size * k)
    return pygame.transform.smoothscale(big, (size, size))


class Sprites:
    """Toàn bộ hình ảnh ô vuông, tạo một lần cho mỗi kích thước ô."""

    def __init__(self, tile):
        self.tile = t = int(tile)
        self.floor = [self._floor(C["floor_a"]), self._floor(C["floor_b"])]
        self.wall = {True: self._wall(True), False: self._wall(False)}
        self.goal = self._goal()
        self.box = self._box(False)
        self.box_ok = self._box(True)
        self.player = {d: self._player(d) for d in "udlr"}
        self.shadow = self._shadow()
        self.t = t

    def _floor(self, col):
        s = pygame.Surface((self.tile, self.tile))
        s.fill(col)
        pygame.draw.rect(s, mix(col, (0, 0, 0), 0.18), s.get_rect(), width=1)
        hi = mix(col, (255, 255, 255), 0.06)
        pygame.draw.line(s, hi, (1, 1), (self.tile - 2, 1))
        return s

    def _wall(self, front):
        t = self.tile
        s = pygame.Surface((t, t))
        s.fill(C["wall_mid"])
        # gạch: 2 hàng, so le
        rows = 2
        rh = t / rows
        line = mix(C["wall_mid"], (0, 0, 0), 0.3)
        for r in range(rows):
            y = int(r * rh)
            pygame.draw.line(s, line, (0, y), (t, y))
            xs = (t // 2,) if r % 2 == 0 else (t // 4, (3 * t) // 4)
            for x in xs:
                pygame.draw.line(s, line, (x, y), (x, int(y + rh)))
        pygame.draw.rect(s, C["wall_top"], pygame.Rect(0, 0, t, max(2, t // 9)))
        pygame.draw.rect(s, mix(C["wall_mid"], (255, 255, 255), 0.12), pygame.Rect(0, 0, max(2, t // 14), t))
        if front:  # mặt trước tối khi bên dưới là sàn
            pygame.draw.rect(s, C["wall_dark"], pygame.Rect(0, t - max(3, t // 6), t, max(3, t // 6)))
        return s

    def _goal(self):
        def draw(b, S):
            c = S // 2
            pygame.draw.polygon(b, (*C["teal"], 60), [(c, S * .18), (S * .82, c), (c, S * .82), (S * .18, c)])
            pygame.draw.polygon(b, (*C["teal"], 255), [(c, S * .22), (S * .78, c), (c, S * .78), (S * .22, c)],
                                width=max(2, S // 28))
            pygame.draw.circle(b, (*C["teal"], 255), (c, c), S * .08)
        return _ss(self.tile, draw)

    def _shadow(self):
        t = self.tile
        s = pygame.Surface((t, t), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (0, 0, 0, 70), pygame.Rect(t * .14, t * .66, t * .72, t * .22))
        return s

    def _box(self, on_goal):
        base = (84, 196, 128) if on_goal else (214, 148, 72)
        dark = mix(base, (0, 0, 0), 0.42)
        light = mix(base, (255, 255, 255), 0.35)

        def draw(b, S):
            m = S * .09
            r = pygame.Rect(m, m * .7, S - 2 * m, S - 2 * m * .9)
            pygame.draw.rect(b, dark, r.move(0, S * .035), border_radius=int(S * .1))
            pygame.draw.rect(b, base, r, border_radius=int(S * .1))
            pygame.draw.rect(b, light, r, width=max(2, int(S * .035)), border_radius=int(S * .1))
            inner = r.inflate(-S * .2, -S * .2)
            pygame.draw.rect(b, mix(base, (0, 0, 0), 0.18), inner, border_radius=int(S * .05))
            lw = max(3, int(S * .05))
            pygame.draw.line(b, dark, inner.topleft, inner.bottomright, lw)
            pygame.draw.line(b, dark, inner.topright, inner.bottomleft, lw)
            pygame.draw.rect(b, dark, inner, width=lw, border_radius=int(S * .05))
            for cx, cy in (r.topleft, r.topright, r.bottomleft, r.bottomright):
                nx = cx + (S * .07 if cx == r.left else -S * .07)
                ny = cy + (S * .07 if cy == r.top else -S * .07)
                pygame.draw.circle(b, light, (nx, ny), S * .022)
            if on_goal:
                cx, cy = r.center
                pts = [(cx - S * .13, cy), (cx - S * .03, cy + S * .1), (cx + S * .15, cy - S * .1)]
                pygame.draw.lines(b, (255, 255, 255), False, pts, max(3, int(S * .05)))
        return _ss(self.tile, draw)

    def _player(self, d):
        body = C["blue"]
        belly = mix(body, (255, 255, 255), 0.45)

        def draw(b, S):
            c = S / 2
            pygame.draw.ellipse(b, mix(body, (0, 0, 0), 0.4), pygame.Rect(S * .22, S * .74, S * .22, S * .14))
            pygame.draw.ellipse(b, mix(body, (0, 0, 0), 0.4), pygame.Rect(S * .56, S * .74, S * .22, S * .14))
            pygame.draw.circle(b, mix(body, (0, 0, 0), 0.35), (c, c + S * .05), S * .37)
            pygame.draw.circle(b, body, (c, c + S * .02), S * .36)
            pygame.draw.ellipse(b, belly, pygame.Rect(c - S * .2, c + S * .02, S * .4, S * .3))
            # mũ
            pygame.draw.arc(b, C["accent"], pygame.Rect(c - S * .31, c - S * .39, S * .62, S * .5),
                            math.radians(12), math.radians(168), max(4, int(S * .1)))
            pygame.draw.circle(b, C["accent"], (c, c - S * .4), S * .06)
            ex = {"l": -.07, "r": .07}.get(d, 0.0)
            ey = {"u": -.05, "d": .03}.get(d, 0.0)
            if d != "u":
                for sx in (-.12, .12):
                    pygame.draw.circle(b, (255, 255, 255), (c + S * (sx + ex * .6), c - S * .06 + S * ey), S * .085)
                    pygame.draw.circle(b, (20, 22, 50), (c + S * (sx + ex), c - S * .06 + S * (ey + .01)), S * .045)
            else:
                pygame.draw.circle(b, mix(body, (0, 0, 0), 0.25), (c, c - S * .02), S * .08)
        return _ss(self.tile, draw)


# ------------------------------------------------------------------ hạt hiệu ứng
class Particles:
    def __init__(self):
        self.items = []

    def burst(self, x, y, color, n=16, speed=150, life=0.7, size=4, gravity=260):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            v = random.uniform(.3, 1) * speed
            self.items.append([x, y, math.cos(a) * v, math.sin(a) * v - speed * .3,
                               random.uniform(.6, 1) * life, life, color, size * random.uniform(.6, 1.2), gravity])

    def confetti(self, w, n=140):
        cols = [C["accent"], C["teal"], C["bad"], C["blue"], C["good"], (255, 255, 255)]
        for _ in range(n):
            self.items.append([random.uniform(0, w), random.uniform(-200, -10), random.uniform(-40, 40),
                               random.uniform(80, 260), random.uniform(2.5, 4.5), 4.5, random.choice(cols),
                               random.uniform(4, 8), 30])

    def update(self, dt):
        for p in self.items:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += p[8] * dt
            p[4] -= dt
        self.items = [p for p in self.items if p[4] > 0]

    def draw(self, surf):
        for x, y, vx, vy, life, total, col, size, g in self.items:
            k = max(0.0, life / total)
            r = max(1, int(size * (0.4 + 0.6 * k)))
            pygame.draw.circle(surf, mix(C["bg1"], col, min(1.0, k * 1.6)), (int(x), int(y)), r)


# ------------------------------------------------------------------ widget
class Button:
    def __init__(self, label, cb, kind="normal", hint="", hotkey=None):
        self.label, self.cb, self.kind, self.hint = label, cb, kind, hint
        self.rect = pygame.Rect(0, 0, 100, 36)
        self.enabled = True
        self.active = False       # nút dạng bật/tắt (đang chọn)
        self.hover = False
        self.press = 0.0
        self.visible = True

    def handle(self, ev):
        if not self.visible:
            return False
        if ev.type == pygame.MOUSEMOTION:
            self.hover = self.rect.collidepoint(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.rect.collidepoint(ev.pos):
            if self.enabled:
                self.press = 1.0
                self.cb()
            return True
        return False

    def update(self, dt):
        self.press = max(0.0, self.press - dt * 6)

    def draw(self, surf, fonts, size=16):
        if not self.visible:
            return
        r = self.rect
        if self.kind == "primary":
            base, fg = C["accent"], (40, 26, 4)
        elif self.kind == "danger":
            base, fg = C["bad"], (50, 8, 20)
        elif self.kind == "teal":
            base, fg = C["teal"], (4, 40, 36)
        else:
            base, fg = C["panel2"], C["text"]
        if self.active:
            base, fg = C["blue"], (10, 16, 50)
        if not self.enabled:
            base, fg = mix(C["panel2"], C["bg1"], .4), C["muted"]
        elif self.hover:
            base = mix(base, (255, 255, 255), 0.14)
        rr = r.move(0, int(self.press * 2))
        if self.enabled and self.kind in ("primary", "danger", "teal") or self.active:
            pygame.draw.rect(surf, mix(base, (0, 0, 0), 0.45), rr.move(0, 3), border_radius=10)
        pygame.draw.rect(surf, base, rr, border_radius=10)
        if self.kind == "normal" and not self.active:
            pygame.draw.rect(surf, C["line"], rr, width=1, border_radius=10)
        f = fonts.get(size, True)
        text(surf, f, fit_text(f, self.label, r.w - 12), rr.center, fg, "center")


class Slider:
    def __init__(self, label, lo, hi, value, fmt="{:.1f}x"):
        self.label, self.lo, self.hi, self.value, self.fmt = label, lo, hi, value, fmt
        self.rect = pygame.Rect(0, 0, 200, 22)
        self.drag = False

    def _set(self, x):
        k = (x - self.rect.x) / max(1, self.rect.w)
        self.value = self.lo + max(0.0, min(1.0, k)) * (self.hi - self.lo)

    def handle(self, ev):
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.rect.inflate(0, 16).collidepoint(ev.pos):
            self.drag = True
            self._set(ev.pos[0])
            return True
        if ev.type == pygame.MOUSEMOTION and self.drag:
            self._set(ev.pos[0])
            return True
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.drag:
            self.drag = False
            return True
        return False

    def draw(self, surf, fonts):
        r = self.rect
        k = (self.value - self.lo) / (self.hi - self.lo)
        f = fonts.get(14)
        text(surf, f, self.label, (r.x, r.y - 20), C["muted"])
        text(surf, f, self.fmt.format(self.value), (r.right, r.y - 20), C["text"], "topright")
        pygame.draw.rect(surf, C["panel2"], pygame.Rect(r.x, r.centery - 3, r.w, 6), border_radius=3)
        pygame.draw.rect(surf, C["accent"], pygame.Rect(r.x, r.centery - 3, int(r.w * k), 6), border_radius=3)
        pygame.draw.circle(surf, (255, 255, 255), (r.x + int(r.w * k), r.centery), 9)
        pygame.draw.circle(surf, C["accent"], (r.x + int(r.w * k), r.centery), 6)


class Toast:
    def __init__(self):
        self.msg, self.t, self.color = "", 0.0, C["text"]

    def show(self, msg, color=None, secs=2.6):
        self.msg, self.t, self.color = msg, secs, color or C["text"]

    def update(self, dt):
        self.t = max(0.0, self.t - dt)

    def draw(self, surf, fonts):
        if self.t <= 0 or not self.msg:
            return
        f = fonts.get(16, True)
        w = f.size(self.msg)[0] + 40
        a = min(1.0, self.t * 3)
        r = pygame.Rect(0, 0, w, 40)
        r.midbottom = (surf.get_width() // 2, surf.get_height() - 24 + int((1 - a) * 20))
        panel(surf, r, C["panel2"], 12, self.color, int(240 * a))
        text(surf, f, self.msg, r.center, self.color, "center")


# ------------------------------------------------------------------ âm thanh (tổng hợp bằng code, không cần file)
class Sound:
    def __init__(self):
        self.ok = False
        self.muted = False
        self.fx = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 1, 512)
            self.fx = {
                "push": self._tone([(140, .07)], vol=.35, decay=True),
                "goal": self._tone([(660, .08), (880, .12)], vol=.3, decay=True),
                "win": self._tone([(523, .12), (659, .12), (784, .12), (1047, .3)], vol=.3, decay=True),
                "bad": self._tone([(160, .1)], vol=.25, decay=True),
            }
            self.ok = True
        except Exception:
            self.ok = False

    @staticmethod
    def _tone(parts, vol=.3, decay=True, rate=22050):
        buf = array("h")
        for freq, dur in parts:
            n = int(rate * dur)
            for i in range(n):
                env = (1 - i / n) if decay else 1.0
                buf.append(int(32767 * vol * env * math.sin(2 * math.pi * freq * i / rate)))
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def play(self, name):
        if self.ok and not self.muted:
            try:
                self.fx[name].play()
            except Exception:
                pass
