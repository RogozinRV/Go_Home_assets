# -*- coding: utf-8 -*-
"""
interior.py — интерьеры зданий (пиксель-сцена, вертикальный платформер).

Data-driven: layout берётся из data/levels.resolve_layout() — либо из
config.INTERIOR_LAYOUTS, либо прямо из словаря уровня level["interiors"].
Новая карта добавляется данными, без правок этого файла.

 - гравитация GRAVITY=320, подъём CLIMB_SPEED=60, ход WALK_SPEED=80;
 - этажи-платформы с проёмами под лестницы, стены по краям;
 - выход (E у exit_x) возвращает сохранённую улицу game.return_to_street();
 - лут/зомби интерьера живут в этой сцене; при повторном входе здание
   пересоздаётся (персистентность улицы — приоритет, интерьер — нет).

ИСПРАВЛЕНИЕ БАГА СТЫКОВКИ ЛЕСТНИЦ (этап «прототип»):
  раньше захват лестницы требовал |y - sy2| < 2.5, но игрок стоял на
  платформе fy ровно (p.y = support), а стыковка наверху давала y=sy1±0.4
  вместо точного sy1 — попадание на верхний этаж было нестабильно.
  Теперь:
   1) привязка p.y к платформе допускает коридор ±1.0 px (плавающий шаг);
   2) захват лестницы проверяется ПО ОБЕМ КОНЦАМ пролёта против списка
      всех этажей: если любой конец лестницы совпадает с текущей
      платформой (<=1.5px) — лестница хватает;
   3) при достижении верха пролёта ноги ставятся точно на y=sy1.

Бой — заглушка: ПКМ ваншот (см. пробелы дампа 13).
"""

import random

import pygame

import config as C
from data.levels import resolve_layout
from scenes.scene import Scene
from utils.camera import Camera
from utils.lighting import apply_darkness, draw_lamp_fixture
from utils.hud import draw_bars, draw_ammo, draw_crosshair, draw_hurt_vignette, draw_message


class InteriorZombie:
    def __init__(self, x, floor_y):
        self.x = float(x)
        self.y = float(floor_y)
        self.w, self.h = 8, 17
        self.alive = True
        self.jitter_t = random.uniform(0, C.ZOMBIE_JITTER_PERIOD)
        self.dx = 0
        self.speed = 20
        self.attack_cd = 0.0

    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.w // 2), int(self.y - self.h), self.w, self.h)

    def update(self, dt, player, scene):
        if not self.alive:
            return
        self.jitter_t -= dt
        if self.jitter_t <= 0:
            self.jitter_t = C.ZOMBIE_JITTER_PERIOD
            same_floor = abs(self.y - player.y) < 6
            d = player.x - self.x
            self.dx = ((1 if d > 0 else -1) if same_floor and abs(d) < 140
                       else random.choice((-1, 0, 1)))
        self.x += self.dx * self.speed * dt
        self.x = max(6, min(scene.world_w - 6, self.x))
        self.attack_cd = max(0.0, self.attack_cd - dt)
        if self.attack_cd == 0 and abs(self.x - player.x) < 9 and abs(self.y - player.y) < 6:
            player.take_damage(C.ZOMBIE_DAMAGE)
            self.attack_cd = C.ZOMBIE_ATTACK_COOLDOWN


class InteriorScene(Scene):
    def __init__(self, game, layout_name, level=None, door_world_x=None):
        super().__init__(game, pixel=True)
        self.layout_name = layout_name
        # TFS-стыковка: уличная x-координата двери здания (для возврата).
        self.door_world_x = door_world_x
        # data-driven: сначала ищем layout в текущем уровне, потом в config
        lvl = level if level is not None else getattr(game, "level", None)
        L = resolve_layout(layout_name, lvl)
        self.L = L

        # страховка от кривых данных: лестницы должны стыковаться с этажами
        for (sx, sy1, sy2) in L["stairs"]:
            assert sy1 in L["floors"] and sy2 in L["floors"], \
                f"layout '{layout_name}': stair ({sx},{sy1},{sy2}) не стыкуется с floors {L['floors']}"

        self.world_w = L["width"]
        self.world_h = C.PIXEL_H
        self.floors = list(L["floors"])          # y платформ сверху вниз
        self.stairs = list(L["stairs"])          # (x, y_top, y_bottom)
        self.exit_x = L["exit_x"]

        bottom_y = self.floors[-1]
        # ЭТАП 1: единый Player из game — HP/стамина переносятся на улицу
        p = self.game.player
        p.x = float(self.exit_x + 14)
        p.y = float(bottom_y)
        p.vy = 0.0
        self.player = p
        self.camera = Camera(C.PIXEL_W, C.PIXEL_H, max(self.world_w, C.PIXEL_W), C.PIXEL_H)

        # содержимое
        self.loot = [dict(x=x, y=y, kind=k, amount=a, taken=False) for (x, y, k, a) in L["loot"]]
        self.zombies = [InteriorZombie(x, y) for (x, y) in L["zombies"]]
        self.lamps = list(L["lamps"])
        self.furniture = list(L["furniture"])

        # код заправки (только multi)
        self.code_pos = L["code_pos"]
        self.code_taken = False

        self.message = ""
        self.msg_t = 0.0
        self.mouse_px = (C.PIXEL_W // 2, C.PIXEL_H // 2)

    # ---------- помощники ----------
    def set_msg(self, text, t=3.5):
        self.message = text
        self.msg_t = t

    def floor_at(self, x, y):
        """На какой платформе стоит точка (x,y ноги): коридор ±1.5 px."""
        for fy in sorted(self.floors):
            if abs(y - fy) < 1.5:
                return fy
        return None

    def on_stair(self):
        px, py = self.player.x, self.player.y
        for (sx, sy1, sy2) in self.stairs:
            if abs(px - sx) < 7 and sy1 - 2 <= py <= sy2 + 2:
                return (sx, sy1, sy2)
        return None

    def grab_stair(self, want_up, want_down):
        """
        ЗАХВАТ ЛЕСТНИЦЫ С ПЛАТФОРМЫ (исправление бага стыковки).
        Ищем пролёт, чей верхний (sy1) или нижний (sy2) конец совпадает с
        текущей высотой ног (<=1.5px) — т.е. лежит на одной из платформ.
        want_up -> нужен пролёт, ведущий ВВЕРХ (стоять на его нижнем конце);
        want_down -> пролёт, ведущий ВНИЗ (стоять на его верхнем конце).
        Дополнительно: если игрок стоит прямо на линии пролёта и это
        единственная лестница рядом — разрешаем вход с любой точки
        пролёта между этажами (страховка от дробовых значений y).
        """
        for (sx, sy1, sy2) in self.stairs:
            if abs(self.player.x - sx) > 8:
                continue
            if want_up and abs(self.player.y - sy2) <= 1.5 and sy1 in self.floors:
                return (sx, sy1, sy2)
            if want_down and abs(self.player.y - sy1) <= 1.5 and sy2 in self.floors:
                return (sx, sy1, sy2)
            # страховка: находимся внутри пролёта (между концами) — цепляйся
            if sy1 < self.player.y < sy2:
                if want_up or want_down:
                    return (sx, sy1, sy2)
        return None

    def near_exit(self):
        return abs(self.player.x - self.exit_x) < C.INTERACT_RADIUS and \
            abs(self.player.y - max(self.floors)) < 3

    def near_interactable(self):
        """Что можно взять/подобрать рядом: ('code'|'loot', obj)."""
        p = self.player
        if self.code_pos and not self.code_taken:
            cx, cy = self.code_pos
            if abs(p.x - cx) < C.INTERACT_RADIUS and abs(p.y - (cy + 20)) < 24:
                return ("code", None)
        for l in self.loot:
            if not l["taken"] and abs(p.x - l["x"]) < C.INTERACT_RADIUS and abs(p.y - l["y"]) < 24:
                return ("loot", l)
        return (None, None)

    # ---------- события ----------
    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.mouse_px = self.game.to_internal(event.pos)
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                # выход через меню паузы = выход из здания (TFS-стыковка)
                self._leave_building()
            elif event.key == pygame.K_e:
                self._interact()
            elif event.key == pygame.K_r:
                if self.player.start_reload(self.game.resource_manager.get("ammo")):
                    self.set_msg("Перезарядка...")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            self._melee_stub()

    def _leave_building(self):
        """TFS-стыковка при выходе: якорь в уличных координатах ставится
        на дверь здания, к которой игрок вошёл. Улица восстановит позицию
        и высоту из якоря — баг «высота не меняется после выхода» закрыт."""
        anchor_x = self.door_world_x if self.door_world_x is not None \
            else self.player.world_x
        self.player.set_world_anchor(anchor_x, self.player.world_y)
        self.game.return_to_street()

    def _interact(self):
        # выход из здания
        if self.near_exit():
            self._leave_building()
            return
        kind, obj = self.near_interactable()
        rm = self.game.resource_manager
        if kind == "code":
            self.code_taken = True
            rm.add("fuel_code", 1)
            self.set_msg("Найден код заправки! (инженер-технолог считал его с терминала)")
        elif kind == "loot":
            obj["taken"] = True
            rm.add_loot(obj["kind"], obj["amount"])
            self.set_msg(f"Подобрано: {C.RESOURCE_LABELS.get(obj['kind'], obj['kind'])} +{obj['amount']}")
        else:
            self.set_msg("Ничего интересного.")

    def _melee_stub(self):
        """Удар стоит стамины (механика TFS); урон пока ваншот (бой — след. этап)."""
        if not self.player.try_melee():
            if self.player.exhausted:
                self.set_msg("Слишком измотан для удара!")
            return
        for z in self.zombies:
            if z.alive and abs(z.x - self.player.x) < 26 and abs(z.y - self.player.y) < 24:
                z.alive = False
                self.set_msg("Удар! Зомби валится.")
                return

    # ---------- физика / обновление ----------
    def update(self, dt):
        p = self.player
        keys = pygame.key.get_pressed()
        vx = 0
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            vx -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            vx += 1
        up = keys[pygame.K_w] or keys[pygame.K_UP]
        down = keys[pygame.K_s] or keys[pygame.K_DOWN]

        stair = self.on_stair()
        if stair is None:
            # «захват» лестницы (ИСПРАВЛЕНО): ищем пролёт, конец которого
            # лежит на текущей платформе — см. grab_stair(). Раньше условие
            # |y - sy2| < 2.5 не срабатывало после точной стыковки y=sy1±0.4
            # на промежуточных этажах, и вверх по multi-лестницам попасть
            # было нельзя.
            stair = self.grab_stair(want_up=up, want_down=down)

        sprint = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]) and not stair
        spd = p.speed_for(sprint)
        p.update_stamina(dt, moving=(vx != 0) or (stair and (up or down)), sprinting=sprint)
        p.update_timers(dt, self.game.resource_manager)

        if stair and (up or down):
            # режим лестницы: отключаем гравитацию
            dy = -C.CLIMB_SPEED * dt if up else C.CLIMB_SPEED * dt
            ny = p.y + dy
            _, sy1, sy2 = stair
            if sy1 - 1 <= ny <= sy2 + 1:
                p.y = ny
                p.vy = 0.0
                if up and p.y < sy1 + 0.75:
                    p.y = float(sy1)   # ТОЧНАЯ стыковка с верхней платформой
                elif down and p.y > sy2 - 0.75:
                    p.y = float(sy2)   # ТОЧНАЯ стыковка с нижней платформой
            elif ny < sy1:
                p.y = float(sy1)       # вышли за верх — встали на этаж
                p.vy = 0.0
            elif ny > sy2:
                p.y = float(sy2)       # вышли за низ — встали на этаж ниже
                p.vy = 0.0
            p.x = float(stair[0])
        else:
            was_y = p.y
            p.x += vx * spd * dt
            p.x = max(5, min(self.world_w - 5, p.x))
            # спрыг с платформы вниз (проём есть только на лестницах — без прыжков)
            support = self.floor_at(p.x, p.y)
            if support is None:
                p.vy += C.GRAVITY * dt
                p.y += p.vy * dt
                # падаем до ближайшей платформы ниже
                landed = None
                for fy in sorted(self.floors):
                    if fy >= p.y - 0.5:
                        landed = fy
                        break
                if landed is not None and p.y >= landed:
                    p.y = float(landed)
                    p.vy = 0.0
            else:
                if abs(was_y - support) <= 1.5:
                    # шли по платформе — плавная привязка (коридор ±1.5px)
                    p.y += (support - p.y) * min(1.0, 12.0 * dt)
                    if abs(p.y - support) < 0.3:
                        p.y = float(support)
                else:
                    # сошли с края платформы (или встали с лестницы вниз) — падаем
                    p.vy = max(p.vy, 0.0)
                    p.vy += C.GRAVITY * dt
                    p.y += p.vy * dt
                    if p.y >= support:
                        p.y = float(support)
                        p.vy = 0.0

        for z in self.zombies:
            z.update(dt, p, self)

        self.msg_t = max(0.0, self.msg_t - dt)
        self.camera.follow(p.x, C.PIXEL_H / 2)

    # ---------- отрисовка ----------
    def draw(self, surface):
        buf = self.buffer
        cam = self.camera
        L = self.L

        # фон помещения (палитра TFS: глухие тёмные стены)
        buf.fill((14, 15, 19))
        pygame.draw.rect(buf, C.WALL, (cam.apply_x(0), 0, self.world_w, C.PIXEL_H))
        pygame.draw.rect(buf, C.WALL_TRIM, (cam.apply_x(0) + 2, 2, self.world_w - 4, C.PIXEL_H - 4))

        # этажи-платформы
        fx0 = cam.apply_x(0)
        for fy in self.floors:
            pygame.draw.rect(buf, (44, 46, 52), (fx0, fy, self.world_w, 3))
            pygame.draw.rect(buf, (20, 21, 25), (fx0, fy + 3, self.world_w, 1))
        # стены по краям
        pygame.draw.rect(buf, (16, 17, 21), (fx0 - 2, 0, 4, C.PIXEL_H))
        pygame.draw.rect(buf, (16, 17, 21), (fx0 + self.world_w - 2, 0, 4, C.PIXEL_H))

        # лестницы
        for (sx, sy1, sy2) in self.stairs:
            lx = cam.apply_x(sx)
            for yy in range(int(sy1), int(sy2), 5):
                pygame.draw.line(buf, (70, 66, 58), (lx - 4, yy), (lx + 4, yy), 1)
            pygame.draw.line(buf, (70, 66, 58), (lx - 4, sy1), (lx - 4, sy2), 1)
            pygame.draw.line(buf, (70, 66, 58), (lx + 4, sy1), (lx + 4, sy2), 1)

        # мебель
        for (fx, fy, fw, fh) in self.furniture:
            pygame.draw.rect(buf, (44, 40, 36), (cam.apply_x(fx), int(fy) - fh, fw, fh))

        # код
        if self.code_pos and not self.code_taken:
            cx, cy = self.code_pos
            sx = cam.apply_x(cx)
            pygame.draw.rect(buf, (30, 40, 48), (sx - 5, cy + 8, 10, 12))     # терминал
            blink = (int(pygame.time.get_ticks() / 300) % 2) == 0
            if blink:
                pygame.draw.rect(buf, C.CODE_COLOR, (sx - 3, cy + 10, 6, 4))  # блик кода

        # лут
        for l in self.loot:
            if not l["taken"]:
                sx = cam.apply_x(l["x"])
                pygame.draw.rect(buf, (90, 84, 60), (sx - 3, int(l["y"]) - 6, 6, 6))
                pygame.draw.rect(buf, (140, 130, 90), (sx - 3, int(l["y"]) - 6, 6, 2))

        # следы чёрной крови убитых (канон лора)
        for z in self.zombies:
            if not z.alive:
                sx = cam.apply_x(z.x)
                pygame.draw.rect(buf, C.BLOOD_RUB, (sx - 5, int(z.y) - 2, 10, 2))
                pygame.draw.rect(buf, C.BLOOD, (sx - 3, int(z.y) - 1, 6, 1))

        # зомби
        for z in self.zombies:
            if z.alive:
                r = pygame.Rect(cam.apply_x(z.x) - z.w // 2, int(z.y) - z.h, z.w, z.h)
                pygame.draw.rect(buf, C.ZOMBIE, r)
                pygame.draw.line(buf, C.ZOMBIE, (r.right if z.dx >= 0 else r.left, r.y + 5),
                                 (r.right + z.dx * 5 if z.dx >= 0 else r.left + z.dx * 5, r.y + 9), 2)

        # игрок
        p = self.player
        psx = cam.apply_x(p.x)
        body = pygame.Rect(psx - p.w // 2, int(p.y) - p.h, p.w, p.h - 5)
        pygame.draw.rect(buf, C.PLAYER_BODY, body)
        pygame.draw.rect(buf, C.PLAYER_SHIRT, (body.x, body.y + 4, body.w, 6))
        pygame.draw.rect(buf, C.PLAYER_HEAD, (psx - 3, int(p.y) - p.h - 5, 6, 5))

        # выход
        ex = cam.apply_x(self.exit_x)
        pygame.draw.rect(buf, C.DOOR_OPEN, (ex - 5, max(self.floors) - 16, 10, 16))
        ehint = self.game.font_px.render("E", True, C.UI_TEXT)
        buf.blit(ehint, ehint.get_rect(center=(ex, max(self.floors) - 22)))

        # лампы
        lamp_screen = []
        for (lx, ly) in self.lamps:
            sx = cam.apply_x(lx)
            lamp_screen.append((sx, ly))
        apply_darkness(buf, C.INTERIOR_DARK, lamp_screen)
        for (sx, ly) in lamp_screen:
            draw_lamp_fixture(buf, sx, ly)

        # виньетка урона + HUD в стиле TFS
        draw_hurt_vignette(buf, p.hurt_flash)
        f = self.game.font_px
        pygame.draw.rect(buf, (10, 11, 13), (0, 0, 130, 14))
        code = "КОД" if self.game.resource_manager.has_fuel_code else ("нет" if self.code_pos else "-")
        buf.blit(f.render(f"{self.layout_name}  Kod:{code}", True, C.CODE_COLOR), (4, 2))
        draw_bars(buf, f, p.hp, p.hp_max, p.stamina, C.STAMINA_MAX)
        draw_ammo(buf, f, p.mag, self.game.resource_manager.get("ammo"), reloading=p.reloading)
        draw_crosshair(buf, self.mouse_px)
        buf.blit(f.render(C.HINT_INTERIOR, True, C.UI_DIM),
                 (C.PIXEL_W // 2 - 120, C.PIXEL_H - 12))
        draw_message(buf, f, self.message, self.msg_t)
