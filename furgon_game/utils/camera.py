# -*- coding: utf-8 -*-
"""
camera.py — простая 2D-камера (x+y) для скролла миров сцен.
"""


class Camera:
    def __init__(self, view_w, view_h, world_w, world_h):
        self.view_w = view_w
        self.view_h = view_h
        self.world_w = world_w
        self.world_h = world_h
        self.x = 0.0
        self.y = 0.0

    def follow(self, target_x, target_y):
        """Центрировать камеру на цели, сжимая по границам мира."""
        self.x = target_x - self.view_w / 2.0
        self.y = target_y - self.view_h / 2.0
        self.clamp()

    def clamp(self):
        self.x = max(0.0, min(self.x, self.world_w - self.view_w))
        self.y = max(0.0, min(self.y, self.world_h - self.view_h))

    def apply_x(self, wx):
        return int(round(wx - self.x))

    def apply(self, rect):
        """Мировой pygame.Rect -> экранный (в координатах буфера)."""
        return (rect.x - int(round(self.x)), rect.y - int(round(self.y)))
