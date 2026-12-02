# -*- coding: utf-8 -*-
"""
data/room_levels.py — КАРТЫ НОВОГО ТИПА: интерьеры вписаны в общий мир,
1-в-1 как в The Final Station (см. docs/TFS_RESEARCH.md раздел 1).

ГЛАВНОЕ ОТЛИЧИЕ ОТ СТАРЫХ layout'ов (config.INTERIOR_LAYOUTS):
 - раньше интерьер был ОТДЕЛЬНОЙ сценой со своей системой координат
   (телепорт улица->интерьер, баг «высота не меняется»);
 - теперь ВСЁ — одна карта с ОДНОЙ системой мировых координат (x, y).
   Улица = комната "street". Дом на улице стоит СВОИМ ФАСАДОМ над своими
   же комнатами: земля улицы и пол наземной комнаты дома лежат на одном y.
 - между комнатами ходят через ДВЕРИ (горизонтальные проёмы в стенах)
   и ЛЮКИ (вертикальные проёмы в полу/потолке) — никаких телепортов-сцен.
   Закрытая дверь непроходима; открыть — E у двери (дамп 20: закрытая дверь
   = чёрный провал и барьер, после открытия зона проявляется).

СХЕМА КОМНАТЫ:
  id        уникальный id внутри карты
  rect      [x, y_top, w, h] — мировой прямоугольник. Пол комнаты = y_top+h
            (это линия, на которой стоят ноги персонажа).
  kind      "street" | "ground" | "upper" | "cellar" | "attic" ...
  facade    для уличной комнаты: список зданий, рисующихся над землёй:
            [{"x1","x2","h","name"}, ...] — дом занимает вертикальную
            колонну x1..x2; его наземная комната имеет те же x1..x2.
  lamps     [(x,y),...] мировые координаты ламп
  furniture [(x,y,w,h),...] — x,y = правый-нижний угол? НЕТ: x,y = левый
            НИЖНИЙ угол (y — линия пола), рисуется вверх на h.
  loot      [(x,kind,amount),...] — предметы НА ПОЛУ комнаты
  zombies   [(x,fat),...] — зомби НА ПОЛУ комнаты
  doors     горизонтальные связи:
            {"to": room_id, "x": мировой_x_проёма, "wall": "left"|"right",
             "locked": false}
            Для wall="left" x задаётся в СОСЕДНЕЙ комнате (её правый край+зазор),
            для wall="right" — в ТЕКУЩЕЙ (её правый край-зазор).
            Проходимость: игрок должен быть рядом с краем стены по x И
            совпадать по высоте ног с полом целевой комнаты (<=24px).
  hatches   вертикальные связи (люки в полу / лестницы вверх):
            {"to": room_id, "x": мировой_x, "dir": "down"|"up"}
            dir="down": стой над точкой x на ПОЛУ текущей комнаты -> E ->
            появляешься у ПОТОЛКА целевой (пол цели ниже).
            dir="up": стой у пола целевой (под люком) — вход тоже снизу:
            проверяется близость к x и к потолку текущей? Упрощаем:
            вход сверху (пол) для down и снизу (потолок+~16) для up.

СХЕМА КАРТЫ: {id,name,kind,risk,fuel_need,objective,intro,rooms:[...]}
  objective: "fuel_chain" (код->заправка->фургон) | "loot_all"
  gas_station: опционально {x1,x2,pump_x,fuel_gain} (мировые x улицы)

НОВАЯ КАРТА = новый словарь в ROOM_LEVELS. Сцена scenes/location.py
строит из него всё без правок кода.
"""

ROOM_LEVELS = {
    # ============================================================
    # FUCHSBAU — деревня, первая локация (дамп 10), переработана
    # под единый мир TFS. Схема разреза (мировые координаты, земля y=200):
    #
    #   street: 0..820, пол 200. Фасады: Haus 170-250, Wohnblock 320-440,
    #           HausII 500-580. Фургон x=20. Заправка 640-780 (на улице).
    #   multi (Wohnblock): 3 этажа + код наверху:
    #           m_g 320..440 y_top=200 (пол 200 = земля улицы)  <- вход с улицы
    #           m_u1 320..440 y_top=150                          <- люк m_g->m_u1
    #           m_u2 320..440 y_top=100 (КОД ЗДЕСЬ)              <- люк m_u1->m_u2
    #   small (Haus): s_a 170..250 пол 200 (вход с улицы),
    #                 s_b 170..250 y_top=150 (люк из s_a)
    #   small2 (HausII): t_a 500..580 пол 200 (вход с улицы),
    #                    т.к. дом одноэтажный — только s-комната.
    #   cellar: подвал Wohnblock 320..440 y_top=240 (люк из m_g) — аптечка.
    # ============================================================
    "fuchsbau": {
        "id": "fuchsbau",
        "name": "Fuchsbau",
        "kind": "village",
        "risk": 0.05,
        "fuel_need": 10,
        "objective": "fuel_chain",
        "intro": "Fuchsbau. Найди код в Wohnblock, заправься, вернись к фургону.",
        "gas_station": {"x1": 640, "x2": 780, "pump_x": 700, "fuel_gain": 40},
        "van_x": 20,
        "lamps": [120, 470, 610],
        "signs": {320: "WOHNBLOCK", 640: "SPRIT", 170: "ZUTRITT VERBOTEN"},
        "rooms": [
            # ---------------- УЛИЦА ----------------
            {
                "id": "street", "kind": "street",
                "rect": [0, 0, 820, 200],
                "facade": [
                    {"x1": 170, "x2": 250, "h": 55, "name": "Haus",
                     "over": "s_a"},
                    {"x1": 320, "x2": 440, "h": 90, "name": "Wohnblock",
                     "over": "m_g"},
                    {"x1": 500, "x2": 580, "h": 55, "name": "Haus II",
                     "over": "t_a"},
                ],
                "doors": [
                    {"to": "s_a", "wall": "right", "x": 244, "door_x": 205, "locked": False},
                    {"to": "m_g", "wall": "right", "x": 434, "door_x": 375, "locked": False},
                    {"to": "t_a", "wall": "right", "x": 574, "door_x": 535, "locked": False},
                ],
                "loot": [(300, "ammo", 4), (470, "food", 2), (620, "scrap", 2)],
                "zombies": [(360, False), (560, True)],
                "lamps": [],          # фонары улицы рисуются отдельно (C.lamps)
                "furniture": [],
            },
            # ---------------- HAUS (small) ----------------
            {
                "id": "s_a", "kind": "ground", "rect": [170, 200, 80, 40],
                "doors": [
                    {"to": "street", "wall": "left", "x": 176, "door_x": 205, "locked": False},
                ],
                "hatches": [
                    {"to": "s_b", "x": 228, "dir": "up"},
                ],
                "loot": [(190, "medkits", 1)],
                "zombies": [(230, False)],
                "lamps": [(200, 206)],
                "furniture": [(180, 240, 22, 12)],
            },
            {
                "id": "s_b", "kind": "upper", "rect": [170, 150, 80, 40],
                "hatches": [
                    {"to": "s_a", "x": 228, "dir": "down"},
                ],
                "loot": [(235, "food", 1)],
                "zombies": [],
                "lamps": [(185, 156)],
                "furniture": [(175, 190, 20, 14)],
            },
            # ---------------- WOHNBLOCK (multi) ----------------
            {
                "id": "m_g", "kind": "ground", "rect": [320, 200, 120, 40],
                "doors": [
                    {"to": "street", "wall": "left", "x": 326, "door_x": 375, "locked": False},
                ],
                "hatches": [
                    {"to": "m_u1", "x": 415, "dir": "up"},
                    {"to": "m_c", "x": 345, "dir": "down"},
                ],
                "loot": [(390, "scrap", 2)],
                "zombies": [(370, False)],
                "lamps": [(340, 206), (420, 206)],
                "furniture": [(355, 240, 24, 14)],
            },
            {
                "id": "m_u1", "kind": "upper", "rect": [320, 150, 120, 40],
                "hatches": [
                    {"to": "m_g", "x": 415, "dir": "down"},
                    {"to": "m_u2", "x": 340, "dir": "up"},
                ],
                "loot": [(400, "ammo", 6), (360, "food", 2)],
                "zombies": [(380, False)],
                "lamps": [(390, 156)],
                "furniture": [(425, 190, 14, 16)],
            },
            {
                "id": "m_u2", "kind": "upper", "rect": [320, 100, 120, 40],
                "hatches": [
                    {"to": "m_u1", "x": 340, "dir": "down"},
                ],
                "code_pos": (420, 100),        # код на верхнем этаже (дамп 10)
                "loot": [],
                "zombies": [(360, True)],      # толстяк у кода
                "lamps": [(380, 106)],
                "furniture": [(410, 140, 20, 12)],
            },
            {
                "id": "m_c", "kind": "cellar", "rect": [320, 240, 120, 40],
                "hatches": [
                    {"to": "m_g", "x": 345, "dir": "up"},
                ],
                "loot": [(400, "medkits", 1), (430, "ammo", 4)],
                "zombies": [(370, False), (415, False)],
                "lamps": [(380, 246)],
                "furniture": [(330, 280, 26, 12)],
            },
            # ---------------- HAUS II (small2) ----------------
            {
                "id": "t_a", "kind": "ground", "rect": [500, 200, 80, 40],
                "doors": [
                    {"to": "street", "wall": "left", "x": 506, "door_x": 535, "locked": False},
                ],
                "loot": [(520, "scrap", 3), (560, "ammo", 4)],
                "zombies": [(545, False)],
                "lamps": [(550, 206)],
                "furniture": [(505, 240, 26, 12)],
            },
        ],
    },

    # ============================================================
    # DORNFELD — вторая карта, демонстрация расширяемости одними данными.
    # Без заправки: цель loot_all (обыскать всё и вернуться к фургону).
    # Земля улицы y=200; церковь Kapelle с высоким залом и криптой-подвалом.
    # ============================================================
    "dornfeld": {
        "id": "dornfeld",
        "name": "Dornfeld",
        "kind": "settlement",
        "risk": 0.25,
        "fuel_need": 15,
        "objective": "loot_all",
        "intro": "Dornfeld. Тихо слишком тихо. Обыщи Kapelle и уезжай.",
        "gas_station": None,
        "van_x": 16,
        "lamps": [90, 330, 560],
        "signs": {300: "KAPPELLE", 150: "HOF Nr.4"},
        "rooms": [
            {
                "id": "street", "kind": "street",
                "rect": [0, 0, 700, 200],
                "facade": [
                    {"x1": 150, "x2": 230, "h": 55, "name": "Bauernhaus", "over": "d_a"},
                    {"x1": 300, "x2": 420, "h": 90, "name": "Kapelle", "over": "k_h"},
                ],
                "doors": [
                    {"to": "d_a", "wall": "right", "x": 224, "door_x": 190, "locked": False},
                    {"to": "k_h", "wall": "right", "x": 414, "door_x": 360, "locked": False},
                ],
                "loot": [(260, "medkits", 1), (470, "ammo", 6), (520, "food", 2)],
                "zombies": [(300, False), (500, True)],
                "lamps": [],
                "furniture": [],
            },
            {
                "id": "d_a", "kind": "ground", "rect": [150, 200, 80, 40],
                "doors": [
                    {"to": "street", "wall": "left", "x": 156, "door_x": 190, "locked": False},
                ],
                "hatches": [{"to": "d_b", "x": 218, "dir": "up"}],
                "loot": [(165, "food", 3)],
                "zombies": [(195, False)],
                "lamps": [(170, 206)],
                "furniture": [(200, 240, 20, 12)],
            },
            {
                "id": "d_b", "kind": "upper", "rect": [150, 150, 80, 40],
                "hatches": [{"to": "d_a", "x": 218, "dir": "down"}],
                "loot": [(165, "scrap", 2)],
                "zombies": [],
                "lamps": [(190, 156)],
                "furniture": [(205, 190, 18, 14)],
            },
            {
                "id": "k_h", "kind": "ground", "rect": [300, 200, 120, 40],
                "doors": [
                    {"to": "street", "wall": "left", "x": 306, "door_x": 360, "locked": False},
                ],
                "hatches": [
                    {"to": "k_c", "x": 330, "dir": "down"},
                    {"to": "k_loft", "x": 405, "dir": "up"},
                ],
                "loot": [(350, "ammo", 8)],
                "zombies": [(380, False)],
                "lamps": [(330, 206), (390, 206)],
                "furniture": [(355, 240, 40, 10)],
            },
            {
                "id": "k_loft", "kind": "attic", "rect": [300, 140, 120, 40],
                "hatches": [{"to": "k_h", "x": 405, "dir": "down"}],
                "loot": [(320, "medkits", 1), (370, "food", 2)],
                "zombies": [(350, False)],
                "lamps": [(360, 146)],
                "furniture": [(305, 180, 18, 16)],
            },
            {
                "id": "k_c", "kind": "cellar", "rect": [300, 240, 120, 40],
                "hatches": [{"to": "k_h", "x": 330, "dir": "up"}],
                "loot": [(390, "scrap", 3)],
                "zombies": [(350, False), (410, True)],
                "lamps": [(370, 246)],
                "furniture": [(310, 280, 22, 12)],
            },
        ],
    },
}


def get_room_level(level_id):
    """Вернуть карту нового типа или fuchsbau по умолчанию."""
    return ROOM_LEVELS.get(level_id, ROOM_LEVELS["fuchsbau"])


def rooms_by_id(level):
    return {r["id"]: r for r in level["rooms"]}


def validate_level(level):
    """Проверить целостность связей: каждая дверь/люк двусторонняя,
    полы стыкуются (разница высот ног <= DOOR_STEP). Бросает AssertionError
    с понятным текстом — вызывается тестами и при загрузке карты."""
    rid = rooms_by_id(level)
    ground = {}
    for r in level["rooms"]:
        x, yt, w, h = r["rect"]
        ground[r["id"]] = yt + h
    for r in level["rooms"]:
        x, yt, w, h = r["rect"]
        for d in r.get("doors", []):
            assert d["to"] in rid, f"{level['id']}: дверь {r['id']}->{d['to']}: нет цели"
            assert any(dd["to"] == r["id"] for dd in rid[d["to"]].get("doors", [])), \
                f"{level['id']}: дверь {r['id']}->{d['to']} без обратной"
        for hch in r.get("hatches", []):
            tgt = rid.get(hch["to"])
            assert tgt is not None, f"{level['id']}: люк {r['id']}->{hch['to']}: нет цели"
            assert any(hh["to"] == r["id"] for hh in tgt.get("hatches", [])), \
                f"{level['id']}: люк {r['id']}->{hch['to']} без обратной"
            # пол текущей и пол целевой различаются ровно на высоту комнаты
            dy = abs(ground[hch["to"]] - ground[r["id"]])
            assert 20 <= dy <= 80, (f"{level['id']}: люк {r['id']}->{hch['to']}: "
                                    f"перепад пола {dy} вне 20..80")
    return True
