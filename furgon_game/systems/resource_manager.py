# -*- coding: utf-8 -*-
"""
resource_manager.py — учёт ресурсов в фургоне (без лимита слотов).

Виды (дамп, раздел 6): еда, патроны, техно-лом, аптечки, деньги,
бензин (канистры), код заправки.

Код заправки: fuel_code хранится как строка/число; 0 или "" = кода нет.
Заправка на колонке одноразовая — это состояние лежит в сцене улицы,
здесь только выдача/потребление кода.
"""

import config as C


class ResourceManager:
    def __init__(self):
        self.res = dict(C.START_RESOURCES)

    # ---------- базовые операции ----------
    def get(self, name):
        return self.res.get(name, 0)

    def add(self, name, amount=1):
        """Пополнить ресурс. Возвращает новое значение."""
        self.res[name] = self.res.get(name, 0) + amount
        return self.res[name]

    def spend(self, name, amount=1):
        """Списать ресурс; False, если не хватает."""
        if self.res.get(name, 0) >= amount:
            self.res[name] -= amount
            return True
        return False

    def has(self, name, amount=1):
        return self.res.get(name, 0) >= amount

    # ---------- специализированные ----------
    def add_loot(self, loot_type, amount):
        """Подобрать лут вида (type, count) — единая точка для сцен."""
        return self.add(loot_type, amount)

    def use_medkit_on_player(self):
        """Аптечка для ГГ: True, если была аптечка и она применена."""
        return self.spend("medkits", 1)

    @property
    def has_fuel_code(self):
        code = self.res.get("fuel_code", 0)
        return bool(code) and code != 0

    def consume_fuel_code(self):
        """Код одноразовый: при заправке сгорает."""
        spent = self.has_fuel_code
        self.res["fuel_code"] = 0
        return spent

    # ---------- сериализация ----------
    def as_dict(self):
        return dict(self.res)

    def load_dict(self, d):
        self.res.update(d)

    def summary_lines(self):
        """Для HUD: список строк 'Еда: 10' и т.д."""
        lines = []
        for key, label in C.RESOURCE_LABELS.items():
            val = self.res.get(key, 0)
            if key == "fuel_code":
                txt = "есть" if self.has_fuel_code else "нет"
                lines.append(f"{label}: {txt}")
            else:
                lines.append(f"{label}: {val}")
        return lines
