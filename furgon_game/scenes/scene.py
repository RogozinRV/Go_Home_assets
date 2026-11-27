# -*- coding: utf-8 -*-
"""
scene.py — базовый класс Scene (паттерн State Machine).

Сцены рисуют в self.buffer (Surface PIXEL_W x PIXEL_H), если pixel=True.
main.py сам делает апскейл буфера в окно. Если pixel=False — сцена
рендерит напрямую в экран (меню/дорога, до рестайла).
"""


class Scene:
    def __init__(self, game, pixel=True):
        self.game = game
        self.pixel = pixel
        self.buffer = None  # main.py назначит общий офскрин-буфер

    # -------- жизненный цикл --------
    def enter(self):
        """Вызывается при входе в сцену."""
        pass

    def exit(self):
        """Вызывается при выходе из сцены."""
        pass

    # -------- события --------
    def handle_event(self, event):
        pass

    # -------- обновление --------
    def update(self, dt):
        pass

    # -------- отрисовка --------
    def draw(self, surface):
        """Если pixel=True — рисовать в self.buffer; иначе — в surface (экран)."""
        raise NotImplementedError

    # -------- вспомогательное --------
    def to_internal(self, mouse_pos):
        """Экранные координаты мыши -> координаты пиксель-буфера."""
        return self.game.to_internal(mouse_pos)
