# -*- coding: utf-8 -*-
"""
zombie.py — боевые сущности (ЭТАП «бой TFS», дамп раздел 7).

Стиль The Final Station 1-в-1 по механике (не ассетам):
 - пуля — летящая точка, спавн от груди игрока в сторону курсора;
 - зомби получают урон от пуль (обычные 3 hp = 2-3 выстрела, толстяки
   6 hp = 5-6 — дамп реестр 16) и от слабого ближнего удара (2 hp);
 - hit-flash: зомби на мгновение светлеет от попадания;
 - смерть: падение + лужа чёрной крови (канон «Schwarzes Gold»).

BulletManager — простой список пуль с коллизиями по AABB против
списка целей (объекты с атрибутами x, y, w, h, alive, hp, take_damage).
Зомби-классы живут внутри сцен (StreetZombie / InteriorZombie), но оба
удовлетворяют этому интерфейсу — стрельба работает одинаково везде.
"""


class Bullet:
    __slots__ = ("x", "y", "vx", "vy", "life")

    def __init__(self, x, y, vx, vy, life):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.life = float(life)


class BulletManager:
    def __init__(self):
        self.bullets = []

    def spawn(self, x, y, dirx, diry):
        """Выпустить пулю из (x,y) в направлении (dirx,diry) (нормализует)."""
        import math
        d = math.hypot(dirx, diry)
        if d < 1e-6:
            return
        import config as C
        vx = dirx / d * C.BULLET_SPEED
        vy = diry / d * C.BULLET_SPEED
        self.bullets.append(Bullet(x, y, vx, vy, C.BULLET_LIFE))

    def update(self, dt, targets):
        """Двигаем пули; попадание по первому живому target (AABB ног:
        центр mass-бокса цели = (t.x, t.y - t.h/2)). Возвращаем список
        ('hit', x, y) / ('die', zombie) для эффектов."""
        import config as C
        events = []
        keep = []
        for b in self.bullets:
            b.x += b.vx * dt
            b.y += b.vy * dt
            b.life -= dt
            dead = b.life <= 0
            if not dead:
                for t in targets:
                    if not getattr(t, "alive", True):
                        continue
                    tw = getattr(t, "w", 8)
                    th = getattr(t, "h", 17)
                    if abs(b.x - t.x) <= tw / 2 + 1 and \
                       (t.y - th) <= b.y <= t.y + 1:
                        dmg = getattr(t, "bullet_dmg", C.BULLET_DMG)
                        t.hp -= C.BULLET_DMG
                        t.hit_flash = 0.08
                        events.append(("hit", b.x, b.y))
                        if t.hp <= 0:
                            t.alive = False
                            if hasattr(t, "on_death"):
                                t.on_death()
                            events.append(("die", t))
                        dead = True
                        break
            if not dead:
                keep.append(b)
        self.bullets = keep
        return events

    def draw(self, buf, cam):
        """Пули поверх мира (до темноты — светящиеся трассеры как в TFS)."""
        import pygame
        import config as C
        for b in self.bullets:
            sx = cam.apply_x(b.x)
            pygame.draw.rect(buf, C.BULLET_COLOR if hasattr(C, "BULLET_COLOR")
                             else (220, 214, 170), (int(sx), int(b.y), 2, 1))
