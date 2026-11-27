# -*- coding: utf-8 -*-
"""
player.py — единый Player (ЭТАП 1, Вариант А: механики The Final Station).

Закрывает пробел дампа 13: ГГ теперь ОДИН объект, живёт в game.player,
HP/стамина синхронны между улицей и интерьером автоматически.

Механики в стиле TFS:
 - hp 100 + stamina 100;
 - SHIFT — бег (жрёт стамину), на низкой стамине нельзя бежать и бить;
 - при HP < SLOW_HP_FRACTION скорость падает;
 - ближний удар (ПКМ) стоит STAMINA_MELEE_COST стамины;
 - магазин пистолета MAG_SIZE, перезарядка R за RELOAD_TIME сек,
   патроны берутся из общего запаса фургона (ResourceManager).
"""

import pygame

import config as C


class Player:
    def __init__(self, x, y):
        # позиция
        self.x = float(x)
        self.y = float(y)              # ноги (в текущей системе координат сцены)
        self.w = 8
        self.h = 18
        self.facing = 1
        self.vy = 0.0                  # вертикальная скорость (интерьеры)
        # ЭТАП «TFS-стыковка»: якорь положения в уличных координатах.
        # Улица и интерьер живут в РАЗНЫХ системах координат (улица: земля
        # ground_y; интерьер: несколько этажей floors[]). Как в The Final
        # Station, при входе в здание запоминаем точку входа (world), а при
        # выходе восстанавливаем её — высота/позиция после выхода из
        # помещения больше никогда не «не меняется» и не сбрасывается.
        self.world_x = float(x)
        self.world_y = float(y)
        # витальные (общие для всех сцен!)
        self.hp = 100.0
        self.hp_max = 100.0
        self.stamina = C.STAMINA_MAX
        # оружие (задел под боевой спринт; счётчик уже в HUD)
        self.mag = C.MAG_SIZE          # патроны в магазине
        self.reload_t = 0.0            # > 0 -> идёт перезарядка
        self.melee_cd = 0.0            # кулдаун удара
        self.hurt_flash = 0.0          # таймер вспышки урона

    # ---------- базовое ----------
    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.w // 2), int(self.y - self.h),
                           self.w, self.h)

    @property
    def alive(self):
        return self.hp > 0

    @property
    def exhausted(self):
        return self.stamina <= C.STAMINA_EXHAUSTED_AT

    @property
    def reloading(self):
        return self.reload_t > 0.0

    def speed_for(self, sprint=False):
        """Текущая скорость с учётом стамины/HP (логика как в TFS)."""
        s = C.WALK_SPEED
        if sprint and not self.exhausted:
            s = C.SPRINT_SPEED
        if self.hp < self.hp_max * C.SLOW_HP_FRACTION:
            s *= 0.6
        return s

    def take_damage(self, amount):
        self.hp = max(0.0, self.hp - amount)
        self.hurt_flash = 0.25

    # ---------- стамины ----------
    def update_stamina(self, dt, moving=False, sprinting=False):
        if sprinting and moving and not self.exhausted:
            self.stamina = max(0.0, self.stamina - C.STAMINA_DRAIN_RUN * dt)
        elif moving:
            self.stamina = min(C.STAMINA_MAX, self.stamina + C.STAMINA_REGEN_WALK * dt)
        else:
            self.stamina = min(C.STAMINA_MAX, self.stamina + C.STAMINA_REGEN_IDLE * dt)

    def try_melee(self):
        """Можно ли нанести удар; списывает стамину. Возвращает True/False."""
        if self.melee_cd > 0 or self.exhausted or not self.alive:
            return False
        self.stamina = max(0.0, self.stamina - C.STAMINA_MELEE_COST)
        self.melee_cd = 0.45
        return True

    # ---------- оружие ----------
    def start_reload(self, reserve):
        """Перезарядка из общего запаса (reserve — сколько патронов на складе)."""
        if self.reloading or self.mag >= C.MAG_SIZE or reserve <= 0:
            return False
        self.reload_t = C.RELOAD_TIME
        return True

    def finish_reload(self, rm):
        need = C.MAG_SIZE - self.mag
        take = min(need, rm.get("ammo"))
        rm.add("ammo", -take)
        self.mag += take

    def shoot(self):
        """Выстрел: True если произошёл (патрон в магазине был)."""
        if self.reloading or self.mag <= 0 or not self.alive:
            return False
        self.mag -= 1
        return True

    # ---------- стыковка со сценой (механика TFS) ----------
    def set_world_anchor(self, wx, wy):
        """Запомнить позицию в уличных координатах (вызывается при входе)."""
        self.world_x = float(wx)
        self.world_y = float(wy)

    def place_in_street(self, ground_y, world_w):
        """Поставить игрока на улицу: восстановиться из якоря world_*."""
        self.x = max(4.0, min(world_w - 4.0, self.world_x))
        self.y = float(ground_y)
        self.vy = 0.0

    def sync_world_anchor(self):
        """Синхронизировать якорь с текущей позицией (вызывается при выходе
        из здания — точка выхода интерьера = место появления на улице)."""
        self.world_x = float(self.x)
        self.world_y = float(self.y)

    # ---------- шаг кадра ----------
    def update_timers(self, dt, rm):
        self.melee_cd = max(0.0, self.melee_cd - dt)
        self.hurt_flash = max(0.0, self.hurt_flash - dt)
        if self.reloading:
            self.reload_t -= dt
            if self.reload_t <= 0:
                self.reload_t = 0.0
                self.finish_reload(rm)
