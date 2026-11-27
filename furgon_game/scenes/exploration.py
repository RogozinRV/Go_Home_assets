# -*- coding: utf-8 -*-
"""
exploration.py — улица первой локации «Деревня Fuchsbau» (пиксель-сцена).

Компоновка по дампу (раздел 10):
 - мир ширина STREET_WORLD_W=820, земля y=STREET_GROUND_Y=200;
 - фургон слева x~20 — точка возврата в фургон (E);
 - здания: малый дом x170-250 (дверь 205, layout small), многоэтажка
   x320-440 (дверь 375, layout multi), малый дом2 x500-580 (дверь 535,
   layout small2);
 - фонари x=120, 470, 610;
 - заправка x640-780, колонка x=700: нужен код, даёт +40 бензина,
   одноразовая;
 - цепочка целей: код из многоэтажки -> заправка -> возврат к фургону.

Вход в здание (E у двери) кэширует улицу (game.street_scene) и открывает
InteriorScene. Лут/зомби/двери/заправка персистентны (живут здесь).

Бой — заглушка по дампам (раздел 13): ПКМ убивает зомби с одного удара
в радиусе; пуль/прицела/перезарядки пока нет.
"""

import random

import pygame

import config as C
from scenes.scene import Scene
from utils.camera import Camera
from utils.lighting import apply_darkness, draw_lamp_fixture
from utils.hud import draw_bars, draw_ammo, draw_crosshair, draw_hurt_vignette, draw_message


class StreetZombie:
    def __init__(self, x, fat=False):
        self.x = float(x)
        self.y = float(C.STREET_GROUND_Y)
        self.fat = fat
        self.hp = C.ZOMBIE_HP_FAT if fat else C.ZOMBIE_HP_NORMAL
        self.alive = True
        self.jitter_t = random.uniform(0, C.ZOMBIE_JITTER_PERIOD)
        self.dx = 0
        self.speed = 22 if not fat else 15
        self.attack_cd = 0.0

    @property
    def w(self):
        return 12 if self.fat else 8

    @property
    def h(self):
        return 20 if self.fat else 17

    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.w // 2), int(self.y - self.h), self.w, self.h)

    def update(self, dt, player):
        if not self.alive:
            return
        # тяжёлое рваное движение: джиттер раз в ~0.15 c
        self.jitter_t -= dt
        if self.jitter_t <= 0:
            self.jitter_t = C.ZOMBIE_JITTER_PERIOD
            d = player.x - self.x
            self.dx = (1 if d > 0 else -1) if abs(d) < 200 else random.choice((-1, 0, 1))
        self.x += self.dx * self.speed * dt
        self.x = max(4, min(C.STREET_WORLD_W - 4, self.x))
        self.attack_cd = max(0.0, self.attack_cd - dt)
        if self.attack_cd == 0 and abs(self.x - player.x) < 10:
            player.take_damage(C.ZOMBIE_DAMAGE)
            self.attack_cd = C.ZOMBIE_ATTACK_COOLDOWN


class Loot:
    def __init__(self, x, kind, amount):
        self.x = float(x)
        self.y = float(C.STREET_GROUND_Y)
        self.kind = kind
        self.amount = amount
        self.taken = False


class StreetScene(Scene):
    def __init__(self, game):
        super().__init__(game, pixel=True)
        # ЭТАП 1: единый Player из game (синхронный HP/стамина между сценами)
        p = self.game.player
        p.y = float(C.STREET_GROUND_Y)
        self.player = p
        self.camera = Camera(C.PIXEL_W, C.PIXEL_H, C.STREET_WORLD_W, C.PIXEL_H)

        # --- персистентное состояние улицы ---
        self.doors_open = {i: False for i in range(len(C.BUILDINGS))}
        self.loot = [Loot(300, "ammo", 4), Loot(470, "food", 2), Loot(620, "scrap", 2)]
        self.zombies = [StreetZombie(360), StreetZombie(560, fat=True)]
        self.station_used = False          # заправка одноразовая
        self.message = "Fuchsbau. Найди код в Wohnblock, заправься, вернись к фургону."
        self.msg_t = 5.0
        self.van_left = False              # цель: вернуться к фургону после заправки
        self.mouse_px = (C.PIXEL_W // 2, C.PIXEL_H // 2)

    # ---------- вспомогательное ----------
    def set_msg(self, text, t=3.5):
        self.message = text
        self.msg_t = t

    def nearest_building_door(self):
        px = self.player.x
        best, best_d = None, C.INTERACT_RADIUS
        for i, b in enumerate(C.BUILDINGS):
            d = abs(px - b["door"])
            if d < best_d:
                best, best_d = i, d
        return best

    def near_pump(self):
        return abs(self.player.x - C.GAS_STATION["pump_x"]) < C.INTERACT_RADIUS

    def near_van(self):
        return abs(self.player.x - C.VAN_X) < C.INTERACT_RADIUS + 6

    def near_loot(self):
        for l in self.loot:
            if not l.taken and abs(l.x - self.player.x) < C.INTERACT_RADIUS:
                return l
        return None

    # ---------- события ----------
    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.mouse_px = self.game.to_internal(event.pos)
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.game.change_scene(self._make_menu())
            elif event.key == pygame.K_e:
                self._interact()
            elif event.key == pygame.K_r:
                if self.player.start_reload(self.game.resource_manager.get("ammo")):
                    self.set_msg("Перезарядка...")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            self._melee_stub()

    def _make_menu(self):
        from scenes.main_menu import MainMenuScene
        return MainMenuScene(self.game)

    def _interact(self):
        rm = self.game.resource_manager
        # 1) лут под ногами — приоритет
        l = self.near_loot()
        if l is not None:
            l.taken = True
            rm.add_loot(l.kind, l.amount)
            self.set_msg(f"Подобрано: {C.RESOURCE_LABELS.get(l.kind, l.kind)} +{l.amount}")
            return
        # 2) фургон
        if self.near_van():
            if self.station_used or not self.van_left:
                pass
            self.set_msg("Фургон. Возврат в фургон — будет в сцене van_interior (TODO).")
            return
        # 3) дверь здания
        bi = self.nearest_building_door()
        if bi is not None:
            b = C.BUILDINGS[bi]
            self.doors_open[bi] = True     # открытие двери (E) проявляет зону
            self.game.street_scene = self  # кэш улицы для возврата из интерьера
            from scenes.interior import InteriorScene
            self.game.change_scene(InteriorScene(self.game, b["layout"]))
            return
        # 4) колонка заправки
        if self.near_pump():
            if self.station_used:
                self.set_msg("Колонка пуста.")
            elif not rm.has_fuel_code:
                self.set_msg("Нужен код заправки. Ищи в Wohnblock (многоэтажка).")
            else:
                rm.consume_fuel_code()
                added = self.game.van.add_fuel(C.GAS_STATION["fuel_gain"])
                self.station_used = True
                self.van_left = True
                self.set_msg(f"Заправка! Бензин +{int(added)}. Возвращайся к фургону.")
            return

    def _melee_stub(self):
        """ЗАГЛУШКА боя: удар теперь стоит стамины (механика TFS),
        но урон всё ещё ваншот (полный бой — следующий этап)."""
        if not self.player.try_melee():
            if self.player.exhausted:
                self.set_msg("Слишком измотан для удара!")
            return
        for z in self.zombies:
            if z.alive and abs(z.x - self.player.x) < 26:
                z.alive = False
                self.set_msg("Удар! Зомби валится.")
                return

    # ---------- обновление ----------
    def update(self, dt):
        keys = pygame.key.get_pressed()
        vx = 0
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            vx -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            vx += 1
        sprint = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
        p = self.player
        if vx != 0:
            p.facing = vx
            p.x += vx * p.speed_for(sprint) * dt
            p.x = max(4, min(C.STREET_WORLD_W - 4, p.x))
        p.update_stamina(dt, moving=vx != 0, sprinting=sprint)
        p.update_timers(dt, self.game.resource_manager)

        for z in self.zombies:
            z.update(dt, p)
        if p.hp <= 0:
            self.set_msg("Вы погибли... (экран смерти — TODO)")

        self.msg_t = max(0.0, self.msg_t - dt)
        self.camera.follow(self.player.x, C.PIXEL_H / 2)

    # ---------- отрисовка ----------
    def draw(self, surface):
        buf = self.buffer
        cam = self.camera
        gx = C.STREET_GROUND_Y

        # небо — три полосы + дымка горизонта (приём TFS)
        buf.fill(C.SKY_BOT)
        pygame.draw.rect(buf, C.SKY_TOP, (0, 0, C.PIXEL_W, 90))
        pygame.draw.rect(buf, C.SKY_MID, (0, 90, C.PIXEL_W, 42))
        pygame.draw.rect(buf, C.HAZE, (0, 132, C.PIXEL_W, 26))

        # дальние силуэты крыш (параллакс 0.4)
        off = int(cam.x * 0.4)
        for i in range(-1, 8):
            bx = i * 90 - off % 90
            pygame.draw.rect(buf, C.SILHOUETTE_FAR, (bx, 120, 60, 80))
            pygame.draw.rect(buf, C.SILHOUETTE_FAR, (bx + 40, 140, 45, 60))

        # земля
        pygame.draw.rect(buf, C.GROUND, (0, gx, C.PIXEL_W, C.PIXEL_H - gx))
        for i in range(0, C.STREET_WORLD_W, 24):  # трещины асфальта
            sx = cam.apply_x(i)
            if -24 < sx < C.PIXEL_W:
                pygame.draw.line(buf, (18, 19, 23), (sx, gx + 6), (sx + 10, gx + 9), 1)

        # фургон слева
        vx = cam.apply_x(C.VAN_X)
        self._draw_van(buf, vx, gx)

        # здания
        for i, b in enumerate(C.BUILDINGS):
            self._draw_building(buf, b, i, gx, cam)

        # заправка
        self._draw_gas_station(buf, gx, cam)

        # лут
        for l in self.loot:
            if not l.taken:
                sx = cam.apply_x(l.x)
                if -8 < sx < C.PIXEL_W + 8:
                    pygame.draw.rect(buf, (90, 84, 60), (sx - 3, gx - 6, 6, 6))
                    pygame.draw.rect(buf, (140, 130, 90), (sx - 3, gx - 6, 6, 2))

        # зомби (+ лужи чёрной крови у мёртвых — канон «Schwarzes Gold»)
        for z in self.zombies:
            if z.alive:
                self._draw_zombie(buf, z, cam)
            else:
                sx = cam.apply_x(z.x)
                pygame.draw.rect(buf, C.BLOOD_RUB, (sx - 6, gy - 2, 12, 2))
                pygame.draw.rect(buf, C.BLOOD, (sx - 3, gy - 1, 7, 1))

        # ГГ
        self._draw_player(buf, cam)

        # фонари: столбы + glow поверх тьмы
        lamp_screen = []
        for lx in C.STREET_LAMPS:
            sx = cam.apply_x(lx)
            if -8 < sx < C.PIXEL_W + 8:
                pygame.draw.line(buf, (30, 32, 36), (sx, gx), (sx, gx - 34), 2)
                pygame.draw.rect(buf, (30, 32, 36), (sx - 3, gx - 38, 6, 4))
                lamp_screen.append((sx, gx - 36))

        # зонная яркость улицы
        apply_darkness(buf, C.OUTDOOR_DARK, lamp_screen)
        for (sx, sy) in lamp_screen:
            draw_lamp_fixture(buf, sx, sy)

        # виньетка урона (TFS-подобная реакция на урон)
        draw_hurt_vignette(buf, self.player.hurt_flash)

        # HUD поверх (не затемняется)
        self._draw_hud(buf)

    # -----_piece-рендер_-----
    def _draw_van(self, buf, vx, gy):
        if vx < -60 or vx > C.PIXEL_W + 10:
            return
        body = pygame.Rect(vx, gy - 22, 40, 18)
        pygame.draw.rect(buf, C.VAN_COLOR, body)
        pygame.draw.rect(buf, C.VAN_SHADE, (vx, gy - 8, 40, 4))           # тень корпуса
        pygame.draw.rect(buf, C.VAN_SHADE, (vx + 26, gy - 20, 12, 10))    # кабина
        pygame.draw.rect(buf, (16, 18, 22), (vx + 28, gy - 19, 8, 6))     # стекло
        pygame.draw.circle(buf, (10, 10, 12), (vx + 8, gy), 4)
        pygame.draw.circle(buf, (10, 10, 12), (vx + 32, gy), 4)
        if self.van_left and not self.station_used:
            pass
        hint = self.game.font_px.render("E", True, C.UI_TEXT)
        buf.blit(hint, hint.get_rect(center=(vx + 20, gy - 28)))

    def _draw_building(self, buf, b, idx, gy, cam):
        x1 = cam.apply_x(b["x1"])
        x2 = cam.apply_x(b["x2"])
        if x2 < 0 or x1 > C.PIXEL_W:
            return
        height = 90 if b["layout"] == "multi" else 55
        wall = pygame.Rect(x1, gy - height, x2 - x1, height)
        pygame.draw.rect(buf, C.WALL, wall)
        pygame.draw.rect(buf, C.WALL_TRIM, wall, 1)
        # крыша-карниз силуэтом темнее (силуэт как в TFS)
        pygame.draw.rect(buf, C.MIDPLAN, (x1 - 1, gy - height - 2, x2 - x1 + 2, 3))
        # окна
        for row in range(height // 18):
            for col in range(max(1, (x2 - x1) // 22)):
                wx = x1 + 6 + col * 22
                wy = gy - height + 8 + row * 18
                if wy < gy - 14:
                    pygame.draw.rect(buf, C.WINDOW_DARK, (wx, wy, 8, 10))
        # дверь
        dx = cam.apply_x(b["door"])
        door = pygame.Rect(dx - 5, gy - 16, 10, 16)
        open_ = self.doors_open[idx]
        pygame.draw.rect(buf, door_color(open_), door)
        if not open_:
            # закрытая дверь = почти чёрный провал + барьер
            dark = pygame.Surface(door.size, pygame.SRCALPHA)
            dark.fill((0, 0, 0, C.CLOSED_DARK))
            buf.blit(dark, door.topleft)
        hint = self.game.font_px.render("E", True, C.UI_TEXT)
        buf.blit(hint, hint.get_rect(center=(dx, gy - 22)))

    def _draw_gas_station(self, buf, gy, cam):
        gs = C.GAS_STATION
        x1 = cam.apply_x(gs["x1"])
        x2 = cam.apply_x(gs["x2"])
        if x2 < 0 or x1 > C.PIXEL_W:
            return
        # навес
        pygame.draw.rect(buf, (46, 48, 54), (x1, gy - 60, x2 - x1, 6))
        pygame.draw.line(buf, (46, 48, 54), (x1 + 4, gy - 54), (x1 + 4, gy), 2)
        pygame.draw.line(buf, (46, 48, 54), (x2 - 4, gy - 54), (x2 - 4, gy), 2)
        # колонка
        px = cam.apply_x(gs["pump_x"])
        pygame.draw.rect(buf, C.PUMP_COLOR, (px - 5, gy - 24, 10, 24))
        pygame.draw.rect(buf, (60, 30, 26), (px - 5, gy - 24, 10, 5))
        state = "пусто" if self.station_used else ("код?" if not self.game.resource_manager.has_fuel_code else "OK")
        label = self.game.font_px.render(state, True, C.CODE_COLOR)
        buf.blit(label, label.get_rect(center=(px, gy - 30)))

    def _draw_player(self, buf, cam):
        p = self.player
        sx = cam.apply_x(p.x)
        r = pygame.Rect(sx - p.w // 2, int(p.y) - p.h, p.w, p.h)
        pygame.draw.rect(buf, C.PLAYER_BODY, r.inflate(0, -6))          # тело
        pygame.draw.rect(buf, C.PLAYER_SHIRT, (r.x, r.y + 4, r.w, 6))   # рубашка-акцент
        pygame.draw.rect(buf, C.PLAYER_HEAD, (sx - 3, r.y - 5, 6, 5))   # голова

    def _draw_zombie(self, buf, z, cam):
        sx = cam.apply_x(z.x)
        r = pygame.Rect(sx - z.w // 2, int(z.y) - z.h, z.w, z.h)
        pygame.draw.rect(buf, C.ZOMBIE_FAT if z.fat else C.ZOMBIE, r)
        if z.fat:  # горб толстяка — читаемый силуэт
            pygame.draw.rect(buf, C.ZOMBIE_FAT, (r.x - 2, r.y + 3, z.w + 4, 8))
        # горб/руки — угроза через угловатость
        pygame.draw.line(buf, C.ZOMBIE, (r.x + (z.w if z.dx >= 0 else 0), r.y + 6),
                         (r.x + (z.w if z.dx >= 0 else 0) + z.dx * 5, r.y + 10), 2)

    def _draw_hud(self, buf):
        f = self.game.font_px
        p = self.player
        rm = self.game.resource_manager
        v = self.game.van

        # верхняя слева: мини-статус фургона (в духе TFS — компактно, без рамок)
        pygame.draw.rect(buf, (10, 11, 13), (0, 0, 118, 24))
        buf.blit(f.render(f"FURGON HP {v.hp:.0f}  FUEL {v.fuel:.0f}", True, C.UI_TEXT), (4, 2))
        code = "КОД" if rm.has_fuel_code else "--"
        buf.blit(f.render(f"Kod:{code}", True, C.CODE_COLOR), (4, 13))

        # нижние полоски HP/stamina (как в The Final Station)
        draw_bars(buf, f, p.hp, p.hp_max, p.stamina, C.STAMINA_MAX)
        # счётчик патронов «маг / склад»
        draw_ammo(buf, f, p.mag, rm.get("ammo"), reloading=p.reloading)
        # перекрестие за мышью
        draw_crosshair(buf, self.mouse_px)
        # подсказка управления
        hint = f.render(C.HINT_STREET, True, C.UI_DIM)
        buf.blit(hint, (C.PIXEL_W // 2 - hint.get_width() // 2, C.PIXEL_H - 12))
        # центральное сообщение
        draw_message(buf, f, self.message, self.msg_t)


def door_color(open_):
    return C.DOOR_OPEN if open_ else C.DOOR_CLOSED
