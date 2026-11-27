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
        # ЭТАП 1 (стиль The Final Station): предрасчитанные оверлеи —
        # холодный color-grading + виньетка по углам. Накладываются на
        # каждую пиксель-сцену перед апскейлом.
        self.grade = pygame.Surface((C.PIXEL_W, C.PIXEL_H), pygame.SRCALPHA)
        self.grade.fill((24, 30, 46, 22))                 # синеватый grading
        self.vignette = pygame.Surface((C.PIXEL_W, C.PIXEL_H), pygame.SRCALPHA)
        for i in range(28):                               # мягкие тёмные края
            a = int(7 * (1 - i / 28.0) ** 2)
            r = pygame.Rect(i // 2, i // 2, C.PIXEL_W - i, C.PIXEL_H - i)
            pygame.draw.rect(self.vignette, (0, 0, 0, a), r, 1)

        # Глобальное состояние
        from systems.resource_manager import ResourceManager
        from entities.van import Van
        from entities.player import Player
        self.resource_manager = ResourceManager()
        self.van = Van()
        # ЭТАП 1: единый Player — HP/стамина синхронны между сценами
        # (закрыт пробел дампа 13 про рассинхрон HP).
        self.player = Player(x=C.VAN_X + 40, y=C.STREET_GROUND_Y)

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
        """Вернуться к сохранённой уличной сцене (лут/зомби персистентны).

        ЭТАП «TFS-стыковка» 1-в-1 как в The Final Station: переход между
        картой улицы и интерьером — это смена камеры в ОДНОМ мире. Игрок
        входит в дверь на улице, а при выходе из помещения появляется ровно
        у той же двери на той же высоте земли — позиция никогда не
        «застревает» на этажной системе координат интерьера. Якорь world_*
        пишется при входе, читается здесь; если интерьер вышел через другой
        выход — якорь обновляется на дверь здания (см. _leave_building()).
        """
        if self.street_scene is not None:
            sc = self.street_scene
            # восстановить позицию из якоря ДО смены сцены, чтобы enter()/
            # первый кадр отрисовали игрока уже в правильной точке
            self.player.place_in_street(sc.ground_y, sc.world_w)
            self.change_scene(sc)

    # ---------- пиксель-пайплайн ----------
    def to_internal(self, mouse_pos):
        """Экранные координаты мыши -> координаты пиксель-буфера."""
        mx, my = mouse_pos
        ix = (mx - C.OFFSET_X) // C.SCALE
        iy = (my - C.OFFSET_Y) // C.SCALE
        return (max(0, min(C.PIXEL_W - 1, ix)), max(0, min(C.PIXEL_H - 1, iy)))

    def post_fx(self):
        """Пост-обработка пиксель-буфера: grading + виньетка (стиль TFS)."""
        self.buffer.blit(self.grade, (0, 0))
        self.buffer.blit(self.vignette, (0, 0))

    def flip(self):
        """Апскейл буфера в окно (для pixel-сцен) либо ничего (прямой рендер)."""
        if self.scene is not None and self.scene.pixel:
            self.post_fx()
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
