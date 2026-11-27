# -*- coding: utf-8 -*-
"""
main_menu.py — главное меню (ВРЕМЕННО НЕ пикселизовано: рендер напрямую
в окно 1280x720, как в исходном коде до рестайла). ENTER — старт (вылазка
на улицу Fuchsbau), ESC — выход.
"""

import pygame

import config as C
from scenes.scene import Scene


class MainMenuScene(Scene):
    def __init__(self, game):
        super().__init__(game, pixel=False)
        self.title_font = pygame.font.SysFont("consolas", 54, bold=True)
        self.sub_font = pygame.font.SysFont("consolas", 20)
        self.hint_font = pygame.font.SysFont("consolas", 16)
        self.blink_t = 0.0
        # выбор карты из data/room_levels.py (стрелки ↑/↓) — демо data-driven:
        # новые уровни появляются в меню автоматически
        from data.room_levels import ROOM_LEVELS, validate_level
        self.level_ids = list(ROOM_LEVELS.keys())
        for lid in self.level_ids:                 # целостность связей при загрузке
            validate_level(ROOM_LEVELS[lid])
        self.sel = 0

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                # ЕДИНАЯ СЦЕНА ЛОКАЦИИ (интерьеры вписаны в мир, TFS 1-в-1)
                from scenes.location import LevelScene
                self.game.change_scene(LevelScene(self.game, self.level_ids[self.sel]))
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.sel = (self.sel - 1) % len(self.level_ids)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.sel = (self.sel + 1) % len(self.level_ids)
            elif event.key == pygame.K_ESCAPE:
                pygame.quit()
                raise SystemExit

    def update(self, dt):
        self.blink_t += dt

    def draw(self, surface):
        surface.fill(C.BLACK)
        # мрачный градиент неба напрямую в экран
        for i in range(surface.get_height()):
            t = i / surface.get_height()
            col = tuple(int(C.SKY_TOP[j] * (1 - t)) for j in range(3))
            pygame.draw.line(surface, col, (0, i), (surface.get_width(), i))

        title = self.title_font.render("FURGON", True, C.UI_TEXT)
        sub = self.sub_font.render("SCHWARZES GOLD", True, C.UI_DIM)
        hint = self.hint_font.render("ENTER — вылазка · ↑/↓ — выбор карты · ESC — выход",
                                     True, C.UI_TEXT)
        cx = surface.get_width() // 2
        surface.blit(title, title.get_rect(center=(cx, 240)))
        surface.blit(sub, sub.get_rect(center=(cx, 290)))
        # список карт (data-driven: берётся из data/room_levels.ROOM_LEVELS)
        from data.room_levels import ROOM_LEVELS
        y = 350
        for i, lid in enumerate(self.level_ids):
            lv = ROOM_LEVELS[lid]
            mark = "▶" if i == self.sel else " "
            line = self.hint_font.render(
                f"{mark} {lv['name']}  [{lv['kind']}]  риск {int(lv['risk']*100)}%",
                True, C.WHITE if i == self.sel else C.UI_DIM)
            surface.blit(line, line.get_rect(center=(cx, y)))
            y += 26
        # мигающая подсказка
        if int(self.blink_t * 2) % 2 == 0:
            surface.blit(hint, hint.get_rect(center=(cx, y + 24)))
