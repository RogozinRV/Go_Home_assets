# -*- coding: utf-8 -*-
"""
tests/test_prototype.py — headless-прогон первого рабочего прототипа.

Проверяет:
 1) уличная сцена строится из данных уровня (fuchsbau и dornfeld);
 2) БАГ СО СТЫКОВКОЙ ЛЕСТНИЦ: из интерьера multi можно подняться W-вверх
    по всем пролётам до кода на верхнем этаже (сквозной путь: улица ->
    Wohnblock -> вверх x3 -> подобрать код -> заправка -> фургон = цель);
 3) новая карта добавляется только данными (dornfeld играбельна).

Запуск: python tests/test_prototype.py  (SDL сам ставит dummy-драйвер)
"""

import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402
pygame.init()
pygame.display.set_mode((64, 64))

import config as C  # noqa: E402
from scenes.exploration import StreetScene  # noqa: E402
from scenes.interior import InteriorScene  # noqa: E402
from systems.resource_manager import ResourceManager  # noqa: E402
from entities.van import Van  # noqa: E402
from entities.player import Player  # noqa: E402


class FakeGame:
    """Минимальная замена Game для headless-теста."""
    def __init__(self):
        self.buffer = pygame.Surface((C.PIXEL_W, C.PIXEL_H))
        self.resource_manager = ResourceManager()
        self.van = Van()
        self.player = Player(x=60, y=C.STREET_GROUND_Y)
        self.street_scene = None
        self.level = None
        self.scene = None
        self.font_px = pygame.font.SysFont("consolas,monospace", 9)

    def change_scene(self, scene):
        scene.buffer = self.buffer
        self.scene = scene
        scene.enter()

    def return_to_street(self):
        if self.street_scene is not None:
            self.change_scene(self.street_scene)

    def to_internal(self, pos):
        return (C.PIXEL_W // 2, C.PIXEL_H // 2)


class FakeKeys(dict):
    def __missing__(self, k):
        return False


def run(scene, seconds, keys=None):
    fake = FakeKeys(keys or {})
    orig = pygame.key.get_pressed
    pygame.key.get_pressed = lambda: fake
    try:
        for _ in range(int(seconds * 60)):
            scene.update(1.0 / 60)
    finally:
        pygame.key.get_pressed = orig


def keyset(right=False, left=False, up=False, down=False):
    return {
        pygame.K_d: right, pygame.K_RIGHT: right,
        pygame.K_a: left, pygame.K_LEFT: left,
        pygame.K_w: up, pygame.K_UP: up,
        pygame.K_s: down, pygame.K_DOWN: down,
    }


def press_e(scene):
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))


def test_full_fuchsbau_chain():
    g = FakeGame()
    street = StreetScene(g, "fuchsbau")
    g.change_scene(street)
    assert g.level["id"] == "fuchsbau"
    p = g.player

    # --- идём к двери Wohnblock (door=375) и входим ---
    p.x = 375.0
    run(street, 0.1)
    press_e(street)
    interior = g.scene
    assert isinstance(interior, InteriorScene), "не открылся интерьер"

    # --- БАГ-ТЕСТ: подъём W-вверх по всем трём пролётам multi ---
    def go_and_climb(target_x, climb_seconds):
        for _ in range(300):
            if abs(p.x - target_x) < 6:
                break
            run(interior, 0.25, keyset(right=p.x < target_x, left=p.x > target_x))
        run(interior, climb_seconds, keyset(up=True))

    go_and_climb(210, 0.8)                 # 180 -> 140
    assert p.y <= 141.0, f"лестница 1 не взята: y={p.y}"
    go_and_climb(50, 0.8)                  # 140 -> 100 (здесь и был баг)
    assert p.y <= 101.0, f"лестница 2 не взята: y={p.y}"
    go_and_climb(210, 0.8)                 # 100 -> 60
    assert p.y <= 61.0, f"лестница 3 не взята: y={p.y}"

    # --- подбираем код на верхнем этаже (30, 60) ---
    for _ in range(300):
        if p.x < 36:
            break
        run(interior, 0.25, keyset(left=True))
    assert abs(p.y - 60) < 2.0, f"свалился с верхнего этажа: y={p.y}"
    press_e(interior)
    assert g.resource_manager.has_fuel_code, "код не подобран"

    # --- выходим на улицу: спуск по лестницам multi (zigzag) ---
    # пролёты multi снизу вверх: 210(180-140), 50(140-100), 210(100-60).
    # Спуск = встать на ВЕРХНИЙ конец нужного пролёта (он на текущем этаже)
    # и держать S. Поэтому сначала идём к sx текущего этажа, потом жмём S.
    def descend_to(sx_on_current_floor, target_floor_y):
        for _ in range(300):                                  # шаг к лестнице
            if abs(p.x - sx_on_current_floor) < 5:
                break
            run(interior, 0.25, keyset(right=p.x < sx_on_current_floor,
                                       left=p.x > sx_on_current_floor))
        for _ in range(300):                                  # спуск
            if abs(p.y - target_floor_y) < 2:
                break
            run(interior, 0.25, keyset(down=True))
        return abs(p.y - target_floor_y) < 2

    assert descend_to(210, 100), f"спуск 60->100 не вышел: y={p.y}"
    assert descend_to(50, 140), f"спуск 100->140 не вышел: y={p.y}"
    assert descend_to(210, 180), f"спуск 140->180 не вышел: y={p.y}"
    # идём к двери выхода (exit_x=12) по нижнему этажу
    for _ in range(300):
        if abs(p.x - interior.exit_x) < 12:
            break
        run(interior, 0.25, keyset(left=True))
    press_e(interior)
    assert g.scene is street, "не вернулся на улицу"

    # --- заправка (нужен код) ---
    street.player.x = float(C.GAS_STATION["pump_x"])
    fuel_before = g.van.fuel
    press_e(street)
    assert street.station_used and g.van.fuel > fuel_before, "заправка не сработала"

    # --- возврат к фургону = цель выполнена ---
    street.player.x = float(C.VAN_X)
    run(street, 0.1)
    assert street.objective_done, "цепочка целей не замкнулась"
    print("OK: сквозная цепочка Fuchsbau + все лестницы multi работают")


def test_new_map_data_only():
    """Вторая карта появляется одними данными, без правок сцен."""
    g = FakeGame()
    street = StreetScene(g, "dornfeld")
    g.change_scene(street)
    assert street.world_w == 700 and street.gas is None
    # войдём в Kapelle (интерьер объявлен прямо в level["interiors"])
    g.player.x = 360
    run(street, 0.1)
    press_e(street)
    interior = g.scene
    assert isinstance(interior, InteriorScene) and interior.layout_name == "df_church"
    # подъём по единственной лестнице 190->120
    g.player.x = 200
    run(interior, 1.4, keyset(up=True))
    assert abs(g.player.y - 120) < 2.0, f"лестница df_church не взята: y={g.player.y}"
    print("OK: Dornfeld (вторая карта) собирается только из данных")


if __name__ == "__main__":
    test_full_fuchsbau_chain()
    test_new_map_data_only()
    print("ПРОТОТИП: ВСЕ ТЕСТЫ ПРОЙДЕНЫ")
