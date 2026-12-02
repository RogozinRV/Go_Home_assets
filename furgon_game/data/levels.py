# -*- coding: utf-8 -*-
"""
data/levels.py — data-driven определения локаций (карт).

ГЛАВНОЕ ПРАВИЛО РАСШИРЯЕМОСТИ: чтобы добавить новую карту, нужно только
добавить словарь в LEVELS ниже (и, при желании, interior-layout для её
зданий в config.INTERIOR_LAYOUTS). Никаких правок в сценах не требуется:
  - StreetScene строит улицу из level["street"];
  - InteriorScene строит интерьер по имени layout из buildings[i]["layout"]
    (или level["interiors"][name] — см. resolve_layout);
  - road_map / future scenes берут метаданные уровня (id/name/kind/risk).

Схема уровня:
  id        уникальный ключ (для сохранений/дорожной карты)
  name      немецкое название (вывески, HUD)
  kind      "village" | "town" | "factory" | "military" | "shelter" ...
            (из пула топонимов дампа 11; влияет на vibe и, позже, риск)
  risk      0..1 — шанс атаки на фургон во время вылазки (реестр 1)
  fuel_need сколько бензина стоит переезд сюда по дороге (этап дорог)
  street:   {
      world_w, ground_y, van_x,
      lamps: [x, ...],
      buildings: [{x1,x2,door,layout,name}, ...],
      gas_station: {x1,x2,pump_x,fuel_gain} | None,
      loot:  [(x, kind, amount), ...],
      zombies: [(x, fat_bool), ...],
      signs: ["ZUTRITT VERBOTEN", ...],   # немецкие вывески (рисуруются над зданиями)
      intro  стартовое сообщение цели вылазки
  }
  interiors: {"имя": <полный layout-словарь>} — опциональные интерьеры,
             объявленные прямо здесь (не обязательно, можно в config).

Layout интерьера (совместим со старым C.INTERIOR_LAYOUTS):
  width, floors[y,...], stairs[(x,y_top,y_bottom),...], code_pos|None,
  exit_x, has_fuel_code, loot[(x,y,kind,amount)], zombies[(x,y)],
  lamps[(x,y)], furniture[(x,y,w,h)]
"""

LEVELS = {
    # ============================================================
    # ПЕРВАЯ ЛОКАЦИЯ: ДЕРЕВНЯ FUCHSBAU (дамп раздел 10)
    # ============================================================
    "fuchsbau": {
        "id": "fuchsbau",
        "name": "Fuchsbau",
        "kind": "village",
        "risk": 0.05,               # деревня — почти безопасно (дамп 6)
        "fuel_need": 10,
        "street": {
            "world_w": 820,
            "ground_y": 200,
            "van_x": 20,
            "lamps": [120, 470, 610],
            "buildings": [
                {"x1": 170, "x2": 250, "door": 205, "layout": "small",  "name": "Haus"},
                {"x1": 320, "x2": 440, "door": 375, "layout": "multi",  "name": "Wohnblock"},
                {"x1": 500, "x2": 580, "door": 535, "layout": "small2", "name": "Haus II"},
            ],
            "gas_station": {"x1": 640, "x2": 780, "pump_x": 700, "fuel_gain": 40},
            "loot": [(300, "ammo", 4), (470, "food", 2), (620, "scrap", 2)],
            "zombies": [(360, False), (560, True)],
            "signs": {320: "WOHNBLOCK", 640: "SPRIT"},
            "intro": "Fuchsbau. Найди код в Wohnblock, заправься, вернись к фургону.",
        },
    },

    # ============================================================
    # ВТОРАЯ КАРТА (демо расширяемости): ПОСЕЛОК DORNFELD.
    # Добавлена одним словарём — сцены подхватят её без правок кода.
    # Другая компоновка: два дома + церквушка, заправки нет, патроны
    # и аптечки в интерьерах, выше риск.
    # ============================================================
    "dornfeld": {
        "id": "dornfeld",
        "name": "Dornfeld",
        "kind": "settlement",
        "risk": 0.25,
        "fuel_need": 15,
        "street": {
            "world_w": 700,
            "ground_y": 200,
            "van_x": 16,
            "lamps": [90, 330, 560],
            "buildings": [
                {"x1": 150, "x2": 230, "door": 190, "layout": "df_house",  "name": "Bauernhaus"},
                {"x1": 300, "x2": 420, "door": 360, "layout": "df_church", "name": "Kapelle"},
            ],
            "gas_station": None,          # заправки нет — бензин только лут/канистры
            "loot": [(260, "medkits", 1), (470, "ammo", 6), (520, "food", 2)],
            "zombies": [(300, False), (420, False), (500, True)],
            "signs": {300: "KAPPELLE", 150: "HOF Nr.4"},
            "intro": "Dornfeld. Тихо слишком тихо. Обыщи Kapelle и уезжай.",
        },
        # интерьеры объявлены прямо здесь — демонстрация второго способа
        "interiors": {
            "df_house": {
                "width": 200,
                "floors": [150, 190],
                "stairs": [(160, 150, 190)],
                "code_pos": None,
                "exit_x": 14,
                "has_fuel_code": False,
                "loot": [(70, 190, "food", 3), (170, 150, "scrap", 2)],
                "zombies": [(110, 190)],
                "lamps": [(100, 156)],
                "furniture": [(40, 190, 24, 12), (120, 150, 20, 14)],
            },
            "df_church": {
                "width": 240,
                "floors": [120, 190],           # высокий зал, антресоль
                "stairs": [(200, 120, 190)],
                "code_pos": None,
                "exit_x": 16,
                "has_fuel_code": False,
                "loot": [(200, 120, "medkits", 1), (60, 190, "ammo", 8)],
                "zombies": [(140, 190), (90, 120)],
                "lamps": [(120, 126), (60, 196)],
                "furniture": [(100, 190, 40, 10), (30, 120, 18, 16)],
            },
        },
    },
}


def get_level(level_id):
    """Вернуть словарь уровня или fuchsbau по умолчанию."""
    return LEVELS.get(level_id, LEVELS["fuchsbau"])


def resolve_layout(layout_name, level=None):
    """
    Найти layout интерьера: сначала в level["interiors"], затем в
    config.INTERIOR_LAYOUTS. Возвращает копию — сцена может менять её
    без порчи данных.
    """
    import config as C
    if level and layout_name in level.get("interiors", {}):
        return dict(level["interiors"][layout_name])
    if layout_name in C.INTERIOR_LAYOUTS:
        return dict(C.INTERIOR_LAYOUTS[layout_name])
    raise KeyError(f"Interior layout '{layout_name}' not found "
                   f"(level={level['id'] if level else None})")
