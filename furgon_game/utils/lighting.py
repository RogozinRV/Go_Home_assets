# -*- coding: utf-8 -*-
"""
lighting.py — зонное освещение поверх пиксель-буфера.

Механика из дампа (раздел 9):
 - поверх зоны кладётся полупрозрачная чёрная «тьма» с альфой dark_alpha
   (OUTDOOR_DARK / INTERIOR_DARK / CLOSED_DARK);
 - фонари/лампы дают glow-круги, которые «высветляют» тьму:
   рисуем тьму на отдельном слое, в местах ламп вычитаем мягкие круги
   режимом BLEND_RGBA_SUBTRACT;
 - закрытая дверь = почти чёрный провал (CLOSED_DARK) + барьер; открытие
   двери (E) проявляет зону.
"""

import pygame

import config as C


def apply_darkness(buffer, dark_alpha, lamp_positions=None):
    """
    Наложить тьмуdark_alpha на весь buffer; lamp_positions — список
    (x, y) источников света (в координатах буфера), которые высветляются.
    """
    if dark_alpha <= 0:
        return
    dark = pygame.Surface((buffer.get_width(), buffer.get_height()), pygame.SRCALPHA)
    dark.fill((0, 0, 0, min(255, dark_alpha)))

    if lamp_positions:
        # На отдельном слое собираем glow и вычитаем его из тьмы.
        glow = pygame.Surface(dark.get_size(), pygame.SRCALPHA)
        r = C.LAMP_GLOW_RADIUS
        for (lx, ly) in lamp_positions:
            for rr in range(r, 0, -4):
                a = int(C.LAMP_GLOW_ALPHA * (1.0 - rr / r))
                pygame.draw.circle(glow, (0, 0, 0, a), (int(lx), int(ly)), rr)
        dark.blit(glow, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)

    buffer.blit(dark, (0, 0))


def draw_lamp_fixture(buffer, x, y):
    """Маленькая лампа/фонарь: точка света + короткий блик."""
    pygame.draw.circle(buffer, C.LAMP_COLOR, (int(x), int(y)), 2)
    pygame.draw.circle(buffer, (255, 235, 170), (int(x), int(y)), 1)
