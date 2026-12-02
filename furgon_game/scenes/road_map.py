# -*- coding: utf-8 -*-
"""road_map.py — ЗАГЛУШКА. Дорога (глобальная карта) — НЕ пиксель, рестайл позже.
По дампу: SPACE -> вылазка; статус фургона + ресурсы. Реализация в следующем спринте."""

import pygame

import config as C
from scenes.scene import Scene


class RoadMapScene(Scene):
    def __init__(self, game):
        super().__init__(game, pixel=False)

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_ESCAPE):
            from scenes.main_menu import MainMenuScene
            self.game.change_scene(MainMenuScene(self.game))

    def update(self, dt):
        pass

    def draw(self, surface):
        surface.fill(C.BLACK)
        f = self.game.font_ui
        surface.blit(f.render("ROAD MAP — TODO (заглушка)", True, C.UI_TEXT), (60, 60))
