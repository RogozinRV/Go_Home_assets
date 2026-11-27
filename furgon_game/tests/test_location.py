# -*- coding: utf-8 -*-
"""
tests/test_location.py — ТЕСТЫ МЕХАНИКИ ИНТЕРЬЕРОВ 1-в-1 (The Final Station).

Эталон (docs/TFS_RESEARCH.md раздел 1): улица и интерьеры — ОДИН мир,
один набор координат; перемещение между комнатами ТОЛЬКО через двери
(E открыть → пройти) и люки (E). Никаких сцен-телепортов.

Проверяется:
 1) целостность карт данными (validate_level: двусторонние связи);
 2) закрытая дверь непроходима (упёрся в стену), открывается E;
 3) сквозной путь Fuchsbau БЕЗ смены сцены:
    улица -> m_g (дверь) -> люк вверх m_u1 -> люк вверх m_u2 -> КОД ->
    спуск -> люк вниз m_c (подвал) -> лут -> выход на ту же улицу;
 4) высота ног после выхода = земля улицы (тот же мировой Y) — прежний баг
    «высота не меняется» закрыт архитектурно;
 5) dornfeld: чердак через лестницу-люк, крипта через люк вниз;
 6) заправка/цель fuel_chain работает в новой сцене.

Запуск: python tests/test_location.py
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
from data.room_levels import ROOM_LEVELS, validate_level  # noqa: E402
from scenes.location import LevelScene  # noqa: E402
from systems.resource_manager import ResourceManager  # noqa: E402
from entities.van import Van  # noqa: E402
from entities.player import Player  # noqa: E402


class FakeGame:
    def __init__(self):
        self.buffer = pygame.Surface((C.PIXEL_W, C.PIXEL_H))
        self.resource_manager = ResourceManager()
        self.van = Van()
        self.player = Player(x=60, y=C.STREET_GROUND_Y)
        self.level = None
        self.scene = None
        self.font_px = pygame.font.SysFont("consolas,monospace", 9)

    def change_scene(self, scene):
        scene.buffer = self.buffer
        self.scene = scene
        scene.enter()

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


def keyset(right=False, left=False):
    return {
        pygame.K_d: right, pygame.K_RIGHT: right,
        pygame.K_a: left, pygame.K_LEFT: left,
    }


def press_e(scene):
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))


def walk_to(scene, target_x, max_seconds=10):
    """Идём к мировой x в активной комнате; True если дошли."""
    p = scene.player
    for _ in range(int(max_seconds * 4)):
        if abs(p.x - target_x) < 6:
            return True
        d = target_x > p.x
        run(scene, 0.25, keyset(right=d, left=not d))
    return abs(p.x - target_x) < 8


def use_link_at(scene, x):
    """Встать у проёма x и нажать E (дверь открыть/пройти, люк)."""
    assert walk_to(scene, x), f"не дошёл до проёма x={x} (room={scene.active.id})"
    press_e(scene)


def test_maps_valid():
    for lid, lvl in ROOM_LEVELS.items():
        validate_level(lvl)
    print("OK: все карты валидны (двери/люки двусторонние, полы стыкуются)")


def test_fuchsbau_full_run():
    g = FakeGame()
    sc = LevelScene(g, "fuchsbau")
    g.change_scene(sc)
    p = g.player
    assert sc.active.id == "street"
    gy = sc.rooms["street"].floor_y

    # --- закрытая дверь НЕПРОХОДИМА: упёрся в правую стену улицы у m_g ---
    walk_to(sc, 430)
    run(sc, 1.0, keyset(right=True))
    assert sc.active.id == "street", "прошёл сквозь закрытую дверь!"
    assert p.x <= sc.rooms["street"].x2 - 2, "вышел за границу мира сквозь стену"

    # --- открываем дверь Wohnblock (мировой x проёма в стене улицы = 437) ---
    assert walk_to(sc, 434), "не дошёл до стены с дверью"
    press_e(sc)
    assert frozenset(("street", "m_g")) in sc.doors_open, "дверь не открылась"
    # --- проходим ВНУТРЬ без смены сцены ---
    run(sc, 1.0, keyset(right=True))
    assert sc.active.id == "m_g", "не вошли в комнату m_g"
    assert g.scene is sc, "СМЕНИЛАСЬ СЦЕНА — а должно быть одно пространство!"
    assert abs(p.y - gy) < 1.0, f"пол комнаты != земля улицы: y={p.y}, gy={gy}"

    # --- люк ВВЕРХ (лестница) у x=415 -> m_u1 ---
    use_link_at(sc, 415)
    assert sc.active.id == "m_u1", f"люк вверх не сработал: {sc.active.id}"
    assert abs(p.y - sc.rooms["m_u1"].floor_y) < 1.0

    # --- ещё выше у x=340 -> m_u2, там КОД ---
    use_link_at(sc, 340)
    assert sc.active.id == "m_u2", f"второй люк не сработал: {sc.active.id}"
    assert walk_to(sc, 420), "не дошёл до терминала кода"
    press_e(sc)
    assert g.resource_manager.has_fuel_code, "код не подобран"

    # --- спуск вниз: люк x=340 (down) -> m_u1 ---
    use_link_at(sc, 340)
    assert sc.active.id == "m_u1"
    # --- люк x=415 down -> m_g ---
    use_link_at(sc, 415)
    assert sc.active.id == "m_g"
    # --- ЛЮК В ПОЛУ x=345 -> подвал m_c (ниже земли улицы!) ---
    use_link_at(sc, 345)
    assert sc.active.id == "m_c", f"люк-в-пол не сработал: {sc.active.id}"
    assert p.y > gy, "в подвале должны быть НИЖЕ земли улицы"
    assert walk_to(sc, 400)
    press_e(sc)   # аптечка из подвала
    # --- обратно наверх и НА УЛИЦУ той же дверью ---
    use_link_at(sc, 345)
    assert sc.active.id == "m_g"
    use_link_at(sc, 323)          # дверь наружу (левая стена m_g)
    assert sc.active.id == "street", "не вышел на улицу через дверь"
    assert abs(p.y - gy) < 1.0, \
        f"БАГ ВОЗВРАТА ВЫСОТЫ: y={p.y} вместо земли {gy}"

    # --- заправка и цель ---
    fuel_before = g.van.fuel
    assert walk_to(sc, 700)
    press_e(sc)
    assert sc.station_used and g.van.fuel > fuel_before, "заправка не сработала"
    assert walk_to(sc, 26) or walk_to(sc, 20)
    press_e(sc)
    assert sc.objective_done, "цепочка fuel_chain не замкнулась"
    print("OK: Fuchsbau — сквозной walkthrough улица→этажи→подвал→улица без телепортов")


def test_dornfeld_attic_cellar():
    g = FakeGame()
    sc = LevelScene(g, "dornfeld")
    g.change_scene(sc)
    p = g.player
    # вход в Kapelle (правая стена улицы у x=417, door_x=360)
    assert walk_to(sc, 410)
    press_e(sc)                      # открыть
    run(sc, 1.0, keyset(right=True)) # пройти
    assert sc.active.id == "k_h", f"не вошли в Kapelle: {sc.active.id}"
    # чердак: лестница up у x=405
    use_link_at(sc, 405)
    assert sc.active.id == "k_loft", "чердак недоступен"
    # обратно вниз и в крипту (люк x=330 down)
    use_link_at(sc, 405)
    assert sc.active.id == "k_h"
    use_link_at(sc, 330)
    assert sc.active.id == "k_c", "крипта недоступна"
    # выход на улицу: вверх + дверь
    use_link_at(sc, 330)
    use_link_at(sc, 303)
    assert sc.active.id == "street"
    print("OK: Dornfeld — чердак и крипта через люки единого мира")


if __name__ == "__main__":
    test_maps_valid()
    test_fuchsbau_full_run()
    test_dornfeld_attic_cellar()
    print("ИНТЕРЬЕРЫ TFS-1-в-1: ВСЕ ТЕСТЫ ПРОЙДЕНЫ")
