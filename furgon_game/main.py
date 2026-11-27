# -*- coding: utf-8 -*-
"""
main.py — точка входа FURGON: SCHWARZES GOLD.

Пиксель-пайплайн: все pixel-сцены рисуют в офскрин 426x240, он
апскейлится целочисленно x3 (NEAREST) в окно 1280x720 с полями 1px
по бокам (OFFSET_X). Непиксельные сцены (меню/дорога до рестайла)
рендерят напрямую в экран.

Глобальное состояние Game: resource_manager, van, кэш street_scene +
return_to_street().
"""

import sys

import pygame

import config as C


class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(C.CAPTION)
        self.screen = pygame.display.set_mode((C.WINDOW_W, C.WINDOW_H))
        self.clock = pygame.time.Clock()

        # Офскрин для пиксель-сцен
        self.buffer = pygame.Surface((C.PIXEL_W, C.PIXEL_H))

        # Глобальное состояние
        from systems.resource_manager import ResourceManager
        from entities.van import Van
        self.resource_manager = ResourceManager()
        self.van = Van()

        # Кэш уличной сцены (персистентность лута/зомби улицы)
        self.street_scene = None

        # State machine
        self.scene = None

        # Шрифты: пиксельный шрифт pygame (без внешних ассетов)
        self.font_px = pygame.font.SysFont("consolas,monospace", 9)
        self.font_ui = pygame.font.SysFont("arial", 20)

    # ---------- сцены ----------
    def change_scene(self, scene):
        if self.scene is not None:
            self.scene.exit()
        scene.buffer = self.buffer
        self.scene = scene
        scene.enter()

    def return_to_street(self):
        """Вернуться к сохранённой уличной сцене (лут/зомби персистентны)."""
        if self.street_scene is not None:
            self.change_scene(self.street_scene)

    # ---------- пиксель-пайплайн ----------
    def to_internal(self, mouse_pos):
        """Экранные координаты мыши -> координаты пиксель-буфера."""
        mx, my = mouse_pos
        ix = (mx - C.OFFSET_X) // C.SCALE
        iy = (my - C.OFFSET_Y) // C.SCALE
        return (max(0, min(C.PIXEL_W - 1, ix)), max(0, min(C.PIXEL_H - 1, iy)))

    def flip(self):
        """Апскейл буфера в окно (для pixel-сцен) либо ничего (прямой рендер)."""
        if self.scene is not None and self.scene.pixel:
            scaled = pygame.transform.scale_by(self.buffer, C.SCALE)
            self.screen.fill(C.BLACK)
            self.screen.blit(scaled, (C.OFFSET_X, C.OFFSET_Y))
        pygame.display.flip()

    # ---------- главный цикл ----------
    def run(self):
        from scenes.main_menu import MainMenuScene
        self.change_scene(MainMenuScene(self))

        while True:
            dt = self.clock.tick(C.FPS) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if self.scene is not None:
                    self.scene.handle_event(event)
            if self.scene is not None:
                self.scene.update(dt)
                self.scene.draw(self.screen)
            self.flip()


if __name__ == "__main__":
    Game().run()
