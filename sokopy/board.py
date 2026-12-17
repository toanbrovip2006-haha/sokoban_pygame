"""Vẽ bàn chơi: bố cục ô vuông + bề mặt tĩnh (sàn, đích, tường) được cache."""
from __future__ import annotations

import pygame

from .ui import C, Sprites, mix


class BoardView:
    def __init__(self, level):
        self.level = level
        self.tile = 0
        self.sprites = None
        self.rect = pygame.Rect(0, 0, 10, 10)
        self.static = None

    def layout(self, area, max_tile=88, min_tile=18):
        lv = self.level
        tile = int(min(area.w / (lv.width + 0.4), area.h / (lv.height + 0.4)))
        tile = max(min_tile, min(max_tile, tile))
        if tile != self.tile or self.sprites is None:
            self.tile = tile
            self.sprites = Sprites(tile)
        self.rect = pygame.Rect(0, 0, tile * lv.width, tile * lv.height)
        self.rect.center = area.center
        self._build_static()

    def _visible_walls(self):
        lv = self.level
        inside = lv.interior
        out = []
        for (x, y) in lv.walls:
            near = any((x + dx, y + dy) in inside for dx in (-1, 0, 1) for dy in (-1, 0, 1))
            if near:
                out.append((x, y))
        return out

    def _build_static(self):
        lv, t, sp = self.level, self.tile, self.sprites
        surf = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        inside = lv.interior
        for (x, y) in inside:
            surf.blit(sp.floor[(x + y) & 1], (x * t, y * t))
        for (x, y) in lv.goals:
            surf.blit(sp.goal, (x * t, y * t))
        for (x, y) in sorted(self._visible_walls(), key=lambda p: p[1]):
            surf.blit(sp.wall[(x, y + 1) in inside], (x * t, y * t))
        self.static = surf
        r = self.rect.inflate(self.tile * .5, self.tile * .5)
        halo = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.rect(halo, (0, 0, 0, 70), halo.get_rect(), border_radius=int(self.tile * .4))
        self.halo = (halo, r.move(0, 6).topleft)

    # ---- chuyển đổi tọa độ ----
    def px(self, cell):
        return (self.rect.x + cell[0] * self.tile, self.rect.y + cell[1] * self.tile)

    def center(self, cell):
        return (self.rect.x + (cell[0] + 0.5) * self.tile, self.rect.y + (cell[1] + 0.5) * self.tile)

    def cell_at(self, pos):
        if not self.rect.collidepoint(pos):
            return None
        return ((pos[0] - self.rect.x) // self.tile, (pos[1] - self.rect.y) // self.tile)

    def draw_static(self, surf):
        surf.blit(self.halo[0], self.halo[1])
        surf.blit(self.static, self.rect.topleft)


def draw_mini(surf, level, rect, cell_max=18):
    """Xem trước thu nhỏ của một màn trong khung `rect` (dùng cho danh sách màn)."""
    t = max(3, int(min(rect.w / level.width, rect.h / level.height, cell_max)))
    ox = rect.x + (rect.w - t * level.width) // 2
    oy = rect.y + (rect.h - t * level.height) // 2
    inside = level.interior
    for (x, y) in inside:
        pygame.draw.rect(surf, C["floor_a"] if (x + y) & 1 else C["floor_b"], (ox + x * t, oy + y * t, t, t))
    for (x, y) in level.walls:
        if any((x + dx, y + dy) in inside for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
            pygame.draw.rect(surf, C["wall_mid"], (ox + x * t, oy + y * t, t, t))
    for (x, y) in level.goals:
        pygame.draw.circle(surf, C["teal"], (ox + x * t + t // 2, oy + y * t + t // 2), max(1, t // 4))
    for (x, y) in level.boxes:
        done = (x, y) in level.goals
        pygame.draw.rect(surf, (84, 196, 128) if done else (214, 148, 72),
                         (ox + x * t + 1, oy + y * t + 1, t - 2, t - 2), border_radius=max(1, t // 5))
    if level.player:
        x, y = level.player
        pygame.draw.circle(surf, C["blue"], (ox + x * t + t // 2, oy + y * t + t // 2), max(2, t // 3))
