# -*- coding: utf-8 -*-
"""
van.py — фургон ГГ: база + транспорт.

По дампу (раздел 6): hp 100, fuel 100, пассажиры до 3 (COMPANION_LIMIT).
Все ресурсы хранятся в ResourceManager (без лимита слотов) — сам Van
хранит только состояние транспорта и список компаньонов.
"""

import config as C


class Van:
    def __init__(self):
        self.hp_max = C.VAN_HP_MAX
        self.fuel_max = C.VAN_FUEL_MAX
        self.hp = float(C.VAN_HP)
        self.fuel = float(C.VAN_FUEL)
        self.companions = []          # объекты Companion (пока пусто)

    # ---------- топливо ----------
    def add_fuel(self, amount):
        """Заправка; возвращает фактически добавленное количество."""
        before = self.fuel
        self.fuel = min(self.fuel_max, self.fuel + amount)
        return self.fuel - before

    def consume_fuel(self, amount):
        """Расход при переезде между точками. Возвращает True, если хватило."""
        if self.fuel >= amount:
            self.fuel -= amount
            return True
        self.fuel = 0
        return False

    @property
    def can_drive(self):
        return self.fuel > 0 and self.hp > 0

    # ---------- прочность ----------
    def take_damage(self, amount):
        """Урон фургону (например, атака во время вылазки без защитника)."""
        self.hp = max(0, self.hp - amount)

    def repair(self, amount):
        """Ремонт (механик / аптечки-запчасти). Возвращает фактически починенное."""
        before = self.hp
        self.hp = min(self.hp_max, self.hp + amount)
        return self.hp - before

    # ---------- пассажиры ----------
    def add_companion(self, companion):
        if len(self.companions) >= C.COMPANION_LIMIT:
            return False
        self.companions.append(companion)
        return True

    def remove_companion(self, companion):
        if companion in self.companions:
            self.companions.remove(companion)
            return True
        return False

    # ---------- утилиты ----------
    def as_dict(self):
        return {"hp": self.hp, "fuel": self.fuel}

    def load_dict(self, d):
        self.hp = d.get("hp", self.hp)
        self.fuel = d.get("fuel", self.fuel)

    def __repr__(self):
        return f"Van(hp={self.hp:.0f}, fuel={self.fuel:.0f}, crew={len(self.companions)})"
