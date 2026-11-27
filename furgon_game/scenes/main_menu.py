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

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                from scenes.exploration import StreetScene
                self.game.change_scene(StreetScene(self.game))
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
        hint = self.hint_font.render(C.HINT_MENU, True, C.UI_TEXT)
        cx = surface.get_width() // 2
        surface.blit(title, title.get_rect(center=(cx, 280)))
        surface.blit(sub, sub.get_rect(center=(cx, 330)))
        # мигающая подсказка
        if int(self.blink_t * 2) % 2 == 0:
            surface.blit(hint, hint.get_rect(center=(cx, 430)))
