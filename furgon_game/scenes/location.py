# -*- coding: utf-8 -*-
"""
location.py — ЕДИНАЯ СЦЕНА ЛОКАЦИИ В СТИЛЕ THE FINAL STATION 1-в-1.

Ключевое (см. docs/TFS_RESEARCH.md раздел 1): улица и ВСЕ интерьеры —
ОДИН непрерывный мир с ОДНОЙ системой координат. Никаких отдельных
«сцен интерьера» и телепортов: дом на улице стоит своим фасадом над
своими же комнатами, пол наземной комнаты = линия земли улицы.
Между комнатами ходят через ДВЕРИ в стенах и ЛЮКИ в полу/потолке;
закрытая дверь непроходима и не показывает содержимое (дамп 20),
открытие — E. Прежний баг «после выхода из помещения высота не меняется»
закрыт АРХИТЕКТУРНО: Y в мире один, никакого пересчёта этажных систем нет.

Data-driven: карта строится из data/room_levels.ROOM_LEVELS; новая карта =
новый словарь, этот файл править не нужно.

Механики:
 - фургон на улице — точка возврата/цели (E);
 - заправка (если есть) — нужен fuel_code, даёт +fuel_gain, одноразовая;
 - код заправки лежит в одной из комнат (code_pos);
 - лут/зомби/двери персистентны на всю вылазку (весь мир — одна сцена);
 - бой: ЛКМ трассеры (долит в этом этапе), ПКМ слабый удар за стамину;
 - ESC -> меню (сохранение уличного мира не нужно: мир не менялся).
"""

import math
import random

import pygame

import config as C
from data.room_levels import get_room_level, rooms_by_id, validate_level
from scenes.scene import Scene
from entities.zombie import BulletManager
from utils.camera import Camera
from utils.lighting import apply_darkness, draw_lamp_fixture
from utils.hud import draw_bars, draw_ammo, draw_crosshair, draw_hurt_vignette, draw_message

DOOR_W = 10                 # ширина дверного проёма (px)
HATCH_W = 12                # ширина люка (px)
Y_TOL = 26                  # допуск совпадения ног с полом целевой комнаты
GAP_SLACK = 48              # макс. ширина вертикальной щели между комнатами
CELLAR_DARK = 190           # подвал темнее usual INTERIOR_DARK


class Zombie:
    """Зомби единого мира. Привязан к комнате (пол floor_y, границы x1..x2)."""

    def __init__(self, x, floor_y, fat=False, bounds=(0, 10 ** 9)):
        self.x = float(x)
        self.y = float(floor_y)
        self.fat = fat
        self.hp = C.ZOMBIE_HP_FAT if fat else C.ZOMBIE_HP_NORMAL
        self.alive = True
        self.bounds = bounds
        self.hit_flash = 0.0
        self.jitter_t = random.uniform(0, C.ZOMBIE_JITTER_PERIOD)
        self.dx = 0
        self.speed = 15 if fat else 22
        self.attack_cd = 0.0

    @property
    def w(self):
        return 12 if self.fat else 8

    @property
    def h(self):
        return 20 if self.fat else 17

    def update(self, dt, player, noise=None):
        if not self.alive:
            return
        self.jitter_t -= dt
        if self.jitter_t <= 0:
            self.jitter_t = C.ZOMBIE_JITTER_PERIOD
            same_floor = abs(self.y - player.y) < 8
            d = player.x - self.x
            chase = same_floor and abs(d) < 140
            if noise is not None and abs(noise - self.x) < 160:
                chase = True          # шум выстрелов привлекает (TFS)
            self.dx = (1 if d > 0 else -1) if chase else random.choice((-1, 0, 1))
        nx = self.x + self.dx * self.speed * dt
        if self.bounds[0] + 6 <= nx <= self.bounds[1] - 6:
            self.x = nx
        self.attack_cd = max(0.0, self.attack_cd - dt)
        self.hit_flash = max(0.0, self.hit_flash - dt)
        if self.attack_cd == 0 and abs(self.x - player.x) < 10 and \
                abs(self.y - player.y) < 8:
            player.take_damage(C.ZOMBIE_DAMAGE)
            self.attack_cd = C.ZOMBIE_ATTACK_COOLDOWN


class Loot:
    def __init__(self, x, kind, amount, floor_y, room):
        self.x = float(x)
        self.y = float(floor_y)
        self.kind = kind
        self.amount = amount
        self.taken = False
        self.room = room


class Room:
    """Комната единого мира: rect, пол, связи. Персистентное состояние —
    в сцене (doors_open, loot taken), здесь только геометрия."""

    def __init__(self, spec):
        self.id = spec["id"]
        self.kind = spec.get("kind", "ground")
        self.x, self.y_top, self.w, self.h = spec["rect"]
        self.x2 = self.x + self.w
        self.floor_y = self.y_top + self.h
        self.spec = spec

    def contains_x(self, px, pad=0):
        return self.x - pad <= px <= self.x2 + pad


class LevelScene(Scene):
    def __init__(self, game, level_id="fuchsbau"):
        super().__init__(game, pixel=True)
        lvl = get_room_level(level_id)
        validate_level(lvl)
        self.level = lvl
        game.level = lvl
        self.rooms = {r["id"]: Room(r) for r in lvl["rooms"]}
        self.street_id = "street"
        self.active = self.rooms[self.street_id]   # активная «комната-камера»

        p = game.player
        p.x = float(lvl["van_x"]) + 40
        p.y = float(self.active.floor_y)
        p.vy = 0.0
        self.player = p

        self.world_w = max(r.x2 for r in self.rooms.values())
        self.world_min = min(r.x for r in self.rooms.values())
        self.camera = Camera(C.PIXEL_W, C.PIXEL_H, int(self.world_w), C.PIXEL_H)

        # ---- персистентное состояние всей карты ----
        self.doors_open = set()        # пары frozenset({a,b}) открытых дверей
        self.loot = []
        self.zombies = []
        for r in lvl["rooms"]:
            rm = self.rooms[r["id"]]
            for (x, k, a) in r.get("loot", []):
                self.loot.append(Loot(x, k, a, rm.floor_y, rm.id))
            for (x, fat) in r.get("zombies", []):
                self.zombies.append(Zombie(x, rm.floor_y, fat, (rm.x, rm.x2)))
        self.station_used = False
        self.code_taken = False
        self.bullets = BulletManager()
        self.shoot_cd = 0.0
        self.muzzle_t = 0.0
        self.noise_t = 0.0
        self.noise_x = None
        self.message = lvl.get("intro", lvl["name"])
        self.msg_t = 5.0
        self.objective_done = False
        self.mouse_px = (C.PIXEL_W // 2, C.PIXEL_H // 2)

    # ---------- двери/люки ----------
    def _door_key(self, a, b):
        return frozenset((a, b))

    def door_is_open(self, key):
        return key in self.doors_open

    def _links(self):
        """Все двери+люки активной комнаты как нормализованные записи:
        [{'kind':'door'|'hatch','to':Room,'x':проём_world_x,'open':bool,
          'dir':...,'key':...}]"""
        out = []
        for d in self.active.spec.get("doors", []):
            tgt = self.rooms[d["to"]]
            key = self._door_key(self.active.id, tgt.id)
            # мировой x проёма: ЯВНЫЙ "x" из данных (единые координаты мира),
            # иначе — у стены активной комнаты со стороны цели
            if "x" in d:
                px = float(d["x"])
            elif d["wall"] == "right":
                px = self.active.x2 - 3
            else:
                px = self.active.x + 3
            out.append({"kind": "door", "to": tgt, "x": px,
                        "wall": d["wall"],
                        "door_x": d.get("door_x"),
                        "open": key in self.doors_open,
                        "key": key, "locked": d.get("locked", False)})
        for h in self.active.spec.get("hatches", []):
            tgt = self.rooms[h["to"]]
            out.append({"kind": "hatch", "to": tgt, "x": h["x"],
                        "dir": h["dir"], "open": True, "key": None,
                        "locked": False})
        return out

    def nearest_link(self):
        """Связь активной комнаты, рядом с которой стоит игрок (для E)."""
        best, bd = None, C.INTERACT_RADIUS
        p = self.player
        for l in self._links():
            if l["kind"] == "door":
                if abs(p.x - l["x"]) < bd and abs(p.y - l["to"].floor_y) < Y_TOL:
                    best, bd = l, abs(p.x - l["x"])
            else:  # hatch: down — стой НА ПОЛУ у x; up — тоже у пола (лесенка)
                on_floor_now = abs(p.y - self.active.floor_y) < 6
                if abs(p.x - l["x"]) < bd and on_floor_now:
                    best, bd = l, abs(p.x - l["x"])
        return best

    def _room_across(self, rm, side, px):
        """Комната-сосед за краем rm (через вертикальную щель), если связь
        'door' открыта и x игрока попадает в её горизонтальные границы.
        В едином мире TFS это не телепорт: камера просто переключается,
        когда ноги переходят на пол соседней комнаты."""
        for l in self._links():
            if not l["open"]:
                continue
            tgt = l["to"]
            if side == "right" and px > rm.x2 and \
                    tgt.x - 2 <= px <= tgt.x2 + 2:
                return tgt, l
            if side == "left" and px < rm.x and \
                    tgt.x - 2 <= px <= tgt.x2 + 2:
                return tgt, l
        return None

    def _enter_room(self, room, from_link):
        """БЕЗ смены сцены: просто меняем активную комнату-камеру.
        Позиция НЕ телепортируется (единый мир TFS): игрок продолжает идти
        в тех же мировых координатах; пол целевой комнаты фиксируется,
        т.к. двери соединяют только равновеликие по высоте этажи."""
        prev = self.active
        self.active = room
        p = self.player
        if from_link["kind"] == "door":
            p.y = float(room.floor_y)    # та же высота (двери горизонтальны)
        else:
            # люк: стыкуем к мировому x проёма (лестница вертикальна)
            p.x = float(from_link["x"])
            p.y = float(room.floor_y)
        p.vy = 0.0
        tag = {"cellar": "Подвал", "attic": "Чердак", "upper": "Этаж",
               "ground": "Комната", "street": "Улица"}.get(room.kind, room.kind)
        self.set_msg(f"{tag} ({room.id}).", 2.0)

    # ---------- цели ----------
    def has_any_code(self):
        return any("code_pos" in r for r in self.level["rooms"])

    def _check_objective(self):
        if self.objective_done:
            return
        gas = self.level.get("gas_station")
        mode = self.level.get("objective", "loot_all" if not gas else "fuel_chain")
        at_van = abs(self.player.x - self.level["van_x"]) < C.INTERACT_RADIUS + 8 \
            and self.active.id == self.street_id
        if mode == "fuel_chain":
            if gas and self.station_used and at_van:
                self.objective_done = True
                self.set_msg(f"{self.level['name']}: вылазка завершена. "
                             "Фургон готов к переезду (road_map — TODO).", 6.0)
        else:
            if all(l.taken for l in self.loot) and at_van:
                self.objective_done = True
                self.set_msg(f"{self.level['name']}: обыскано. Возвращайся в путь.", 6.0)

    def set_msg(self, text, t=3.5):
        self.message = text
        self.msg_t = t

    # ---------- события ----------
    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.mouse_px = self.game.to_internal(event.pos)
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                from scenes.main_menu import MainMenuScene
                self.game.change_scene(MainMenuScene(self.game))
            elif event.key == pygame.K_e:
                self._interact()
            elif event.key == pygame.K_r:
                if self.player.start_reload(self.game.resource_manager.get("ammo")):
                    self.set_msg("Перезарядка...")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._shoot()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            self._melee()

    def _interact(self):
        rm = self.game.resource_manager
        p = self.player
        # 1) лут под ногами
        for l in self.loot:
            if not l.taken and l.room == self.active.id and \
                    abs(l.x - p.x) < C.INTERACT_RADIUS and abs(l.y - p.y) < 24:
                l.taken = True
                rm.add_loot(l.kind, l.amount)
                self.set_msg(f"Подобрано: {C.RESOURCE_LABELS.get(l.kind, l.kind)} +{l.amount}")
                return
        # 2) код в активной комнате
        if "code_pos" in self.active.spec and not self.code_taken:
            cx, cy = self.active.spec["code_pos"]
            if abs(p.x - cx) < C.INTERACT_RADIUS and abs(p.y - (cy + self.active.h)) < 26:
                self.code_taken = True
                rm.add("fuel_code", 1)
                self.set_msg("Найден код заправки! (инженер считал его с терминала)")
                return
        # 3) фургон / колонка (только на улице)
        if self.active.kind == "street":
            if abs(p.x - self.level["van_x"]) < C.INTERACT_RADIUS + 6:
                if self.objective_done:
                    self.set_msg("Выезд — будет на road_map (TODO).")
                else:
                    hint = "Заправься и возвращайся." if self.level.get("gas_station") \
                        else "Обыщи округу и возвращайся."
                    self.set_msg(f"Фургон. Цель не выполнена. {hint}")
                return
            gas = self.level.get("gas_station")
            if gas and abs(p.x - gas["pump_x"]) < C.INTERACT_RADIUS:
                if self.station_used:
                    self.set_msg("Колонка пуста.")
                elif not rm.has_fuel_code:
                    self.set_msg("Нужен код заправки. Ищи в Wohnblock.")
                else:
                    rm.consume_fuel_code()
                    added = self.game.van.add_fuel(gas["fuel_gain"])
                    self.station_used = True
                    self.set_msg(f"Заправка! Бензин +{int(added)}. Возвращайся к фургону.")
                return
        # 4) дверь/люк рядом
        link = self.nearest_link()
        if link is not None:
            if link["kind"] == "door":
                if not link["open"]:
                    if link["locked"]:
                        self.set_msg("Заперто. Нужен ключ/взлом (TODO).")
                        return
                    self.doors_open.add(link["key"])
                    self.set_msg("Дверь открыта.", 1.5)
                    return
                link["wall_side"] = "right" if link["x"] > (self.active.x + self.active.w / 2) else "left"
                self._enter_room(link["to"], link)
            else:
                self._enter_room(link["to"], link)
            return
        self.set_msg("Ничего интересного.")

    # ---------- бой (стиль The Final Station) ----------
    def _muzzle_world(self):
        p = self.player
        return (p.x + p.facing * 4, p.y - p.h + 7)

    def _aim_dir_world(self):
        mx, my = self.mouse_px
        bx, by = self._muzzle_world()
        sx = self.camera.apply_x(bx)
        return (mx - sx, my - by)

    def _shoot(self):
        if self.shoot_cd > 0 or self.player.reloading or not self.player.alive:
            return
        if self.player.mag <= 0:
            self.set_msg("Пусто! R — перезарядка.")
            return
        if self.player.shoot():
            dx, dy = self._aim_dir_world()
            bx, by = self._muzzle_world()
            self.bullets.spawn(bx, by, dx, dy)
            self.shoot_cd = C.SHOOT_COOLDOWN
            self.muzzle_t = C.MUZZLE_FLASH_T
            self.noise_t = 1.2
            self.noise_x = self.player.x      # выстрел слышно (TFS)

    def _melee(self):
        if not self.player.try_melee():
            if self.player.exhausted:
                self.set_msg("Слишком измотан для удара!")
            return
        p = self.player
        for z in self.zombies:
            if z.alive and abs(z.x - p.x) < C.MELEE_RANGE and abs(z.y - p.y) < 24:
                z.hp -= C.MELEE_DMG
                z.hit_flash = 0.15
                if z.hp <= 0:
                    z.alive = False
                    self.set_msg("Удар добивающий! Зомби валится.")
                else:
                    self.set_msg("Удар! Зомби пока держится.")
                return

    def _update_bullets(self, dt):
        # BulletManager сам двигает пули и считает попадания (AABB зомби);
        # цели — только зомби активной комнаты (стены комнат непрозрачны
        # для пуль: в TFS сквозь перекрытия не стреляют).
        rm = self.active
        targets = [z for z in self.zombies
                   if z.alive and abs(z.y - rm.floor_y) < 8
                   and rm.x - 4 <= z.x <= rm.x2 + 4]
        self.bullets.update(dt, targets)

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
        rm = self.active

        # горизонтальное движение с коллизиями стен/закрытых дверей.
        # Стык комнат — ВЕРТИКАЛЬНАЯ ЩЕЛЬ: у двери фасада мир имеет разрыв
        # [street.x2 .. m_g.x] (в TFS дом стоит НАД своими комнатами и его
        # интерьер шире проёма фасада). Пролёт щели разрешён ТОЛЬКО через
        # открытую дверь; иначе упор в границу комнаты.
        if vx != 0:
            p.facing = vx
            speed = p.speed_for(sprint)
            remaining = vx * speed * dt
            while abs(remaining) > 1e-6:
                step = max(-3.0, min(3.0, remaining))
                remaining -= step
                nx = p.x + step
                if nx < rm.x - GAP_SLACK or nx > rm.x2 + GAP_SLACK:
                    # далеко за краем (через щель без двери) — откат к краю
                    p.x = max(rm.x + 3, min(rm.x2 - 3, nx))
                    break
                if nx < rm.x or nx > rm.x2:
                    # зона щели: дальше только через ОТКРЫТУЮ дверь этой стены
                    can_pass = False
                    for l in self._links():
                        if l["kind"] != "door" or not l["open"]:
                            continue
                        at_right = l["x"] >= rm.x2 - DOOR_W // 2
                        at_left = l["x"] <= rm.x + DOOR_W // 2
                        near = abs(p.x - l["x"]) < DOOR_W + 4
                        if near and abs(p.y - l["to"].floor_y) < Y_TOL:
                            can_pass = True
                            break
                    if not can_pass:
                        p.x = max(rm.x + 3, min(rm.x2 - 3, nx))
                        break
                p.x = nx
                # пересекли край комнаты -> стыковка к соседней (без телепорта)
                across = None
                if p.x > rm.x2:
                    across = self._room_across(rm, "right", p.x)
                elif p.x < rm.x:
                    across = self._room_across(rm, "left", p.x)
                if across is not None:
                    new_room, link = across
                    self._enter_room(new_room, dict(link, wall_side=(
                        "right" if p.x > rm.x2 else "left")))
                    rm = new_room
                if rm.x + 3 <= p.x <= rm.x2 - 3:
                    break   # встали внутри новой комнаты — остаток шага не нужен

        p.update_stamina(dt, moving=vx != 0, sprinting=sprint)
        p.update_timers(dt, self.game.resource_manager)

        # гравитация не нужна: пол каждой комнаты фиксирован, переходы кнопкой
        # (люк/дверь). Но если комната-улица — земля одна.
        p.y = float(rm.floor_y) if abs(p.y - rm.floor_y) > 40 else p.y
        if abs(p.y - rm.floor_y) > 1.0 and p.y < rm.floor_y:
            p.y += C.GRAVITY * dt
            if p.y >= rm.floor_y:
                p.y = float(rm.floor_y)

        # зомби активной комнаты (+ шум выстрелов привлекает — TFS)
        noise = self.noise_x if self.noise_t > 0 else None
        self.noise_t = max(0.0, self.noise_t - dt)
        for z in self.zombies:
            if z.alive and abs(z.y - rm.floor_y) < 8 and \
                    rm.x - 4 <= z.x <= rm.x2 + 4:
                z.update(dt, p, noise)

        self.shoot_cd = max(0.0, self.shoot_cd - dt)
        self.muzzle_t = max(0.0, self.muzzle_t - dt)
        self._update_bullets(dt)

        if p.hp <= 0:
            self.set_msg("Вы погибли... (экран смерти — TODO)")
        self._check_objective()
        self.msg_t = max(0.0, self.msg_t - dt)
        self.camera.follow(p.x, C.PIXEL_H / 2)

    # ---------- отрисовка ----------
    def draw(self, surface):
        buf = self.buffer
        cam = self.camera
        rm = self.active
        links = self._links()

        if rm.kind == "street":
            self._draw_street(buf, cam, rm, links)
        else:
            self._draw_room(buf, cam, rm, links)

        # зомби (все, что в видимой области активной комнаты)
        for z in self.zombies:
            if not z.alive:
                if abs(z.y - rm.floor_y) < 8:
                    sx = cam.apply_x(z.x)
                    pygame.draw.rect(buf, C.BLOOD_RUB, (sx - 6, int(z.y) - 2, 12, 2))
                    pygame.draw.rect(buf, C.BLOOD, (sx - 3, int(z.y) - 1, 7, 1))
                continue
            if not (rm.x - 8 <= z.x <= rm.x2 + 8):
                continue
            sx = cam.apply_x(z.x)
            col = C.ZOMBIE_FAT if z.fat else C.ZOMBIE
            if z.hit_flash > 0:
                col = (120, 60, 60)
            r = pygame.Rect(sx - z.w // 2, int(z.y) - z.h, z.w, z.h)
            pygame.draw.rect(buf, col, r)
            if z.fat:
                pygame.draw.rect(buf, col, (r.x - 2, r.y + 3, z.w + 4, 8))
            pygame.draw.line(buf, col,
                             (r.x + (z.w if z.dx >= 0 else 0), r.y + 6),
                             (r.x + (z.w if z.dx >= 0 else 0) + z.dx * 5, r.y + 10), 2)

        # пули-трассеры (бой TFS) — до темноты, светящиеся
        self.bullets.draw(buf, cam)

        # игрок
        p = self.player
        psx = cam.apply_x(p.x)
        body = pygame.Rect(psx - p.w // 2, int(p.y) - p.h, p.w, p.h - 5)
        pygame.draw.rect(buf, C.PLAYER_BODY, body)
        pygame.draw.rect(buf, C.PLAYER_SHIRT, (body.x, body.y + 4, body.w, 6))
        pygame.draw.rect(buf, C.PLAYER_HEAD, (psx - 3, int(p.y) - p.h - 5, 6, 5))
        if self.muzzle_t > 0:
            mx, my = self._muzzle_world()
            pygame.draw.circle(buf, (240, 220, 140), (cam.apply_x(mx), int(my)), 2)

        # HUD
        self._draw_hud(buf, cam)

    # ----- улица -----
    def _draw_street(self, buf, cam, rm, links):
        gy = rm.floor_y
        buf.fill(C.SKY_BOT)
        pygame.draw.rect(buf, C.SKY_TOP, (0, 0, C.PIXEL_W, 90))
        pygame.draw.rect(buf, C.SKY_MID, (0, 90, C.PIXEL_W, 42))
        pygame.draw.rect(buf, C.HAZE, (0, 132, C.PIXEL_W, 26))
        off = int(cam.x * 0.4)
        for i in range(-1, 8):
            bx = i * 90 - off % 90
            pygame.draw.rect(buf, C.SILHOUETTE_FAR, (bx, 120, 60, 80))
            pygame.draw.rect(buf, C.SILHOUETTE_FAR, (bx + 40, 140, 45, 60))
        pygame.draw.rect(buf, C.GROUND, (0, gy, C.PIXEL_W, C.PIXEL_H - gy))
        for i in range(0, int(self.world_w), 24):
            sx = cam.apply_x(i)
            if -24 < sx < C.PIXEL_W:
                pygame.draw.line(buf, (18, 19, 23), (sx, gy + 6), (sx + 10, gy + 9), 1)

        # фургон
        vx = cam.apply_x(self.level["van_x"])
        if -60 < vx < C.PIXEL_W + 10:
            pygame.draw.rect(buf, C.VAN_COLOR, (vx, gy - 22, 40, 18))
            pygame.draw.rect(buf, C.VAN_SHADE, (vx, gy - 8, 40, 4))
            pygame.draw.rect(buf, C.VAN_SHADE, (vx + 26, gy - 20, 12, 10))
            pygame.draw.rect(buf, (16, 18, 22), (vx + 28, gy - 19, 8, 6))
            pygame.draw.circle(buf, (10, 10, 12), (vx + 8, gy), 4)
            pygame.draw.circle(buf, (10, 10, 12), (vx + 32, gy), 4)
            col = C.GOOD if self.objective_done else C.UI_TEXT
            hint = self.game.font_px.render("E", True, col)
            buf.blit(hint, hint.get_rect(center=(vx + 20, gy - 28)))

        # фасады зданий; дом стоит НАД своими комнатами (те же x!).
        street = self.rooms[self.street_id].spec
        for b in street.get("facade", []):
            x1, x2 = cam.apply_x(b["x1"]), cam.apply_x(b["x2"])
            if x2 < 0 or x1 > C.PIXEL_W:
                continue
            wall = pygame.Rect(x1, gy - b["h"], x2 - x1, b["h"])
            pygame.draw.rect(buf, C.WALL, wall)
            pygame.draw.rect(buf, C.WALL_TRIM, wall, 1)
            pygame.draw.rect(buf, C.MIDPLAN, (x1 - 1, gy - b["h"] - 2, x2 - x1 + 2, 3))
            for row in range(b["h"] // 18):
                for col in range(max(1, (b["x2"] - b["x1"]) // 22)):
                    wx = x1 + 6 + col * 22
                    wy = gy - b["h"] + 8 + row * 18
                    if wy < gy - 14:
                        pygame.draw.rect(buf, C.WINDOW_DARK, (wx, wy, 8, 10))
        # двери фасадов: маркер входа (закрытая = чёрный провал, дамп 20)
        for l in links:
            if l["kind"] != "door" or l["door_x"] is None:
                continue
            dx = cam.apply_x(l["door_x"])
            door = pygame.Rect(dx - DOOR_W // 2, gy - 16, DOOR_W, 16)
            pygame.draw.rect(buf, C.DOOR_OPEN if l["open"] else C.DOOR_CLOSED, door)
            if not l["open"]:
                dark = pygame.Surface(door.size, pygame.SRCALPHA)
                dark.fill((0, 0, 0, C.CLOSED_DARK))
                buf.blit(dark, door.topleft)
            hint = self.game.font_px.render("E", True, C.UI_TEXT)
            buf.blit(hint, hint.get_rect(center=(dx, gy - 22)))

        # вывески
        f = self.game.font_px
        for sx_world, text in self.level.get("signs", {}).items():
            sx = cam.apply_x(sx_world)
            if -60 < sx < C.PIXEL_W + 60:
                t = f.render(text, True, C.UI_DIM)
                r = t.get_rect(midbottom=(sx + 40, gy - 92))
                bg = pygame.Surface((r.w + 4, r.h), pygame.SRCALPHA)
                bg.fill((0, 0, 0, 140))
                buf.blit(bg, (r.x - 2, r.y))
                buf.blit(t, r)

        # заправка
        gas = self.level.get("gas_station")
        if gas:
            x1, x2 = cam.apply_x(gas["x1"]), cam.apply_x(gas["x2"])
            if not (x2 < 0 or x1 > C.PIXEL_W):
                pygame.draw.rect(buf, (46, 48, 54), (x1, gy - 60, x2 - x1, 6))
                pygame.draw.line(buf, (46, 48, 54), (x1 + 4, gy - 54), (x1 + 4, gy), 2)
                pygame.draw.line(buf, (46, 48, 54), (x2 - 4, gy - 54), (x2 - 4, gy), 2)
                px = cam.apply_x(gas["pump_x"])
                pygame.draw.rect(buf, C.PUMP_COLOR, (px - 5, gy - 24, 10, 24))
                pygame.draw.rect(buf, (60, 30, 26), (px - 5, gy - 24, 10, 5))
                state = "пусто" if self.station_used else (
                    "код?" if not self.game.resource_manager.has_fuel_code else "OK")
                label = f.render(state, True, C.CODE_COLOR)
                buf.blit(label, label.get_rect(center=(px, gy - 30)))

        # лут улицы
        self._draw_loot(buf, cam, rm)

        lamp_screen = []
        for lx in self.level.get("lamps", []):
            sx = cam.apply_x(lx)
            if -8 < sx < C.PIXEL_W + 8:
                pygame.draw.line(buf, (30, 32, 36), (sx, gy), (sx, gy - 34), 2)
                pygame.draw.rect(buf, (30, 32, 36), (sx - 3, gy - 38, 6, 4))
                lamp_screen.append((sx, gy - 36))
        apply_darkness(buf, C.OUTDOOR_DARK, lamp_screen)
        for (sx, sy) in lamp_screen:
            draw_lamp_fixture(buf, sx, sy)

    # ----- интерьер -----
    def _draw_room(self, buf, cam, rm, links):
        buf.fill((14, 15, 19))
        x0 = cam.apply_x(rm.x)
        shell = pygame.Rect(x0, rm.y_top, rm.w, rm.h)
        pygame.draw.rect(buf, C.WALL, (x0 - 4, rm.y_top - 60, rm.w + 8, rm.h + 120))
        pygame.draw.rect(buf, (20, 21, 26), shell)          # воздух комнаты
        pygame.draw.rect(buf, C.WALL_TRIM, shell, 1)
        # пол
        pygame.draw.rect(buf, (44, 46, 52), (x0, rm.floor_y, rm.w, 3))
        pygame.draw.rect(buf, (20, 21, 25), (x0, rm.floor_y + 3, rm.w, 1))
        # стены по краям с ПРОЁМАМИ открытых дверей (иначе глухие)
        for side in ("left", "right"):
            wx = x0 - 2 if side == "left" else x0 + rm.w - 2
            gap_links = [l for l in links
                         if l["kind"] == "door" and
                         ((side == "left" and l["x"] <= rm.x + 4) or
                          (side == "right" and l["x"] >= rm.x2 - 4))]
            drawn_gap = False
            for l in gap_links:
                if l["open"]:
                    dy = rm.floor_y - 16
                    pygame.draw.rect(buf, (10, 11, 14),
                                     (cam.apply_x(l["x"]) - DOOR_W // 2, dy, DOOR_W, 16))
                    drawn_gap = True
            if not drawn_gap:
                pygame.draw.rect(buf, (16, 17, 21), (wx, rm.y_top - 4, 4, rm.h + 8))
        # закрытые двери в стенах — тёмная створка (барьер виден)
        for l in links:
            if l["kind"] == "door" and not l["open"]:
                dy = rm.floor_y - 16
                dr = pygame.Rect(cam.apply_x(l["x"]) - DOOR_W // 2, dy, DOOR_W, 16)
                pygame.draw.rect(buf, C.DOOR_CLOSED, dr)
                dark = pygame.Surface(dr.size, pygame.SRCALPHA)
                dark.fill((0, 0, 0, C.CLOSED_DARK))
                buf.blit(dark, dr.topleft)
                hint = self.game.font_px.render("E", True, C.UI_TEXT)
                buf.blit(hint, hint.get_rect(center=(dr.centerx, dr.y - 5)))
        # люки: в полу (down) и лестницы вверх (up)
        for l in links:
            if l["kind"] != "hatch":
                continue
            hx = cam.apply_x(l["x"])
            if l["dir"] == "down":
                pygame.draw.rect(buf, (10, 11, 14), (hx - HATCH_W // 2, rm.floor_y - 1, HATCH_W, 3))
                pygame.draw.rect(buf, (52, 48, 42), (hx - HATCH_W // 2, rm.floor_y - 2, HATCH_W, 1))
            else:
                for yy in range(int(rm.floor_y) - 14, int(rm.floor_y), 4):
                    pygame.draw.line(buf, (70, 66, 58), (hx - 4, yy), (hx + 4, yy), 1)
                pygame.draw.line(buf, (70, 66, 58), (hx - 4, rm.floor_y - 14), (hx - 4, rm.floor_y), 1)
                pygame.draw.line(buf, (70, 66, 58), (hx + 4, rm.floor_y - 14), (hx + 4, rm.floor_y), 1)
            hint = self.game.font_px.render("E", True, C.UI_DIM)
            buf.blit(hint, hint.get_rect(center=(hx, rm.floor_y - 20)))

        # мебель
        for (fx, fy, fw, fh) in rm.spec.get("furniture", []):
            pygame.draw.rect(buf, (44, 40, 36), (cam.apply_x(fx), int(fy) - fh, fw, fh))
        # код
        if "code_pos" in rm.spec and not self.code_taken:
            cx, cy = rm.spec["code_pos"]
            sx = cam.apply_x(cx)
            term_y = rm.floor_y - 14
            pygame.draw.rect(buf, (30, 40, 48), (sx - 5, term_y, 10, 12))
            blink = (int(pygame.time.get_ticks() / 300) % 2) == 0
            if blink:
                pygame.draw.rect(buf, C.CODE_COLOR, (sx - 3, term_y + 2, 6, 4))
        # лут
        self._draw_loot(buf, cam, rm)

        # свет
        lamp_screen = []
        for (lx, ly) in rm.spec.get("lamps", []):
            lamp_screen.append((cam.apply_x(lx), ly))
        dark = CELLAR_DARK if rm.kind == "cellar" else C.INTERIOR_DARK
        apply_darkness(buf, dark, lamp_screen)
        for (sx, ly) in lamp_screen:
            draw_lamp_fixture(buf, sx, ly)

    def _draw_loot(self, buf, cam, rm):
        for l in self.loot:
            if l.taken or l.room != rm.id:
                continue
            sx = cam.apply_x(l.x)
            if -8 < sx < C.PIXEL_W + 8:
                pygame.draw.rect(buf, (90, 84, 60), (sx - 3, int(l.y) - 6, 6, 6))
                pygame.draw.rect(buf, (140, 130, 90), (sx - 3, int(l.y) - 6, 6, 2))

    # ----- HUD -----
    def _draw_hud(self, buf, cam):
        f = self.game.font_px
        p = self.player
        rm = self.game.resource_manager
        v = self.game.van
        pygame.draw.rect(buf, (10, 11, 13), (0, 0, 190, 24))
        loc = f"{self.level['name'].upper()} [{self.active.id}]"
        buf.blit(f.render(f"{loc:<18} HP:{v.hp:.0f} F:{v.fuel:.0f}", True, C.UI_TEXT), (4, 2))
        code = "КОД" if rm.has_fuel_code else "--"
        goal = "ЦЕЛЬ: ✓" if self.objective_done else (
            "код→заправка→фургон" if self.level.get("objective") == "fuel_chain"
            else "обыскать всё→фургон")
        buf.blit(f.render(f"Kod:{code}  {goal}",
                          True, C.GOOD if self.objective_done else C.CODE_COLOR), (4, 13))
        draw_bars(buf, f, p.hp, p.hp_max, p.stamina, C.STAMINA_MAX)
        draw_ammo(buf, f, p.mag, rm.get("ammo"), reloading=p.reloading)
        draw_crosshair(buf, self.mouse_px)
        hint = f.render("A/D идти · SHIFT бег · E дверь/люк/лут · R патроны · ПКМ удар · ESC меню",
                        True, C.UI_DIM)
        buf.blit(hint, (C.PIXEL_W // 2 - hint.get_width() // 2, C.PIXEL_H - 12))
        draw_message(buf, f, self.message, self.msg_t)
