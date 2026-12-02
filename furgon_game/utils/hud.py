# -*- coding: utf-8 -*-
"""
hud.py — общий HUD и мишень в стиле The Final Station (ЭТАП 1).

Приёмы TFS, которые воспроизводим процедурно:
 - две тонкие полоски слева внизу: красная HP + синяя stamina;
 - справа внизу счётчик патронов в формате «маг | общий запас»;
 - перекрестие-мишень следует за мышью (в координатах пиксель-буфера);
 - всё рисуется поверх тьмы, приглушёнными цветами; никаких рамок/панелей.
"""

import pygame

import config as C


def draw_bars(buf, font, hp, hp_max, stamina, sta_max):
    """Полоски HP (красная) и выносливости (синяя), как в TFS."""
    x = C.HUD_BARS_X
    y_hp = C.PIXEL_H - C.HUD_BARS_BOTTOM_PAD - C.HUD_BAR_H * 2 - 2
    y_st = y_hp + C.HUD_BAR_H + 2
    w, h = C.HUD_BAR_W, C.HUD_BAR_H

    for (y, frac, col) in ((y_hp, max(0.0, hp / hp_max), C.HEALTH_RED),
                           (y_st, max(0.0, stamina / sta_max), C.STAMINA_BLUE)):
        # фон-углубление
        pygame.draw.rect(buf, (14, 15, 18), (x - 1, y - 1, w + 2, h + 2))
        pygame.draw.rect(buf, (36, 38, 42), (x, y, w, h))
        fw = int(w * min(1.0, frac))
        if fw > 0:
            pygame.draw.rect(buf, col, (x, y, fw, h))
    # подпись HP числом (мелко, приглушённо)
    lbl = font.render(f"{int(max(0, hp))}", True, C.UI_DIM)
    buf.blit(lbl, (x + w + 4, y_hp - 1))


def draw_ammo(buf, font, mag, reserve, reloading=False):
    """Счётчик патронов справа внизу: «маг / склад». При перезарядке — мигание."""
    txt = "..." if reloading else f"{mag} / {reserve}"
    col = C.UI_TEXT if not reloading else C.CODE_COLOR
    if not reloading and mag == 0:
        col = C.DANGER
    t = font.render(txt, True, col)
    x = C.PIXEL_W - C.HUD_AMMO_RIGHT_PAD - t.get_width()
    y = C.PIXEL_H - 14
    bg = pygame.Surface((t.get_width() + 6, t.get_height() + 2), pygame.SRCALPHA)
    bg.fill((0, 0, 0, 120))
    buf.blit(bg, (x - 3, y - 1))
    buf.blit(t, (x, y))


def draw_crosshair(buf, mouse_px, hit=False):
    """Простое перекрестие (дамп 7, решение 18): 4 луча + пустой центр."""
    mx, my = int(mouse_px[0]), int(mouse_px[1])
    col = C.DANGER if hit else C.CROSS_COLOR
    g, a = C.CROSS_GAP, C.CROSS_ARM
    pygame.draw.line(buf, col, (mx - g - a, my), (mx - g, my))
    pygame.draw.line(buf, col, (mx + g, my), (mx + g + a, my))
    pygame.draw.line(buf, col, (mx, my - g - a), (mx, my - g))
    pygame.draw.line(buf, col, (mx, my + g), (mx, my + g + a))


def draw_hurt_vignette(buf, intensity):
    """Красная виньетка при уронe (лёгкий намёк на эффект TFS)."""
    if intensity <= 0:
        return
    alpha = int(min(1.0, intensity / 0.25) * 70)
    surf = pygame.Surface((C.PIXEL_W, C.PIXEL_H), pygame.SRCALPHA)
    pygame.draw.rect(surf, (120, 20, 16, alpha), (0, 0, C.PIXEL_W, 3))
    pygame.draw.rect(surf, (120, 20, 16, alpha), (0, C.PIXEL_H - 3, C.PIXEL_W, 3))
    pygame.draw.rect(surf, (120, 20, 16, alpha), (0, 0, 3, C.PIXEL_H))
    pygame.draw.rect(surf, (120, 20, 16, alpha), (C.PIXEL_W - 3, 0, 3, C.PIXEL_H))
    buf.blit(surf, (0, 0))


def draw_message(buf, font, text, t):
    """Центральное сообщение с тёмной подложкой (общее для сцен)."""
    if t <= 0 or not text:
        return
    m = font.render(text, True, C.WHITE)
    rect = m.get_rect(center=(C.PIXEL_W // 2, 36))
    bg = pygame.Surface((rect.w + 8, rect.h + 4), pygame.SRCALPHA)
    bg.fill((0, 0, 0, 170))
    buf.blit(bg, (rect.x - 4, rect.y - 2))
    buf.blit(m, rect)
