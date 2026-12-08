"""Расчёт AQI (по методике US EPA, кусочно-линейная интерполяция).

PM2.5 и PM10 — мкг/м3 (суточные/скользящие значения),
NO2 — мкг/м3 (пороги EPA в ppb пересчитаны коэффициентом 1.88).
Бензпирен в AQI не входит (нет стандартной шкалы) — выводится в долях ПДК.
"""
from __future__ import annotations

from dataclasses import dataclass

# (conc_lo, conc_hi, aqi_lo, aqi_hi)
_PM25 = [(0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
         (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 500.4, 301, 500)]
_PM10 = [(0, 54, 0, 50), (55, 154, 51, 100), (155, 254, 101, 150),
         (255, 354, 151, 200), (355, 424, 201, 300), (425, 604, 301, 500)]
_NO2 = [(0, 100, 0, 50), (101, 188, 51, 100), (189, 677, 101, 150),
        (678, 1220, 151, 200), (1221, 2348, 201, 300), (2349, 3852, 301, 500)]

BREAKPOINTS = {"pm25": _PM25, "pm10": _PM10, "no2": _NO2}

# Ориентиры ПДК, мкг/м3 (СанПиН 1.2.3685-21): максимально разовая и среднесуточная
PDK = {
    "pm25": {"max_single": 160.0, "daily": 35.0},
    "pm10": {"max_single": 300.0, "daily": 60.0},
    "no2": {"max_single": 200.0, "daily": 40.0},
    "bap": {"daily": 0.001},  # мкг/м3 (1 нг/м3), среднегодовая — для информации
}


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    color: str
    advice: str
    lo: int
    hi: int


CATEGORIES = [
    Category("good", "Чисто", "#2e9e4f", "Воздух чистый. Можно открывать окна и гулять.", 0, 50),
    Category("moderate", "Умеренно", "#e6c200", "Возможен дискомфорт для аллергиков и астматиков.", 51, 100),
    Category("sensitive", "Вредно для чувствительных", "#f08a24",
             "Детям, пожилым и людям с болезнями лёгких и сердца стоит сократить время на улице.", 101, 150),
    Category("unhealthy", "Опасно", "#d63a2f",
             "Режим «Чёрного неба». Ограничьте прогулки, закройте окна, используйте респиратор N95/FFP2 и очиститель воздуха.",
             151, 200),
    Category("very_unhealthy", "Очень опасно", "#8e3fa0",
             "Оставайтесь в помещении, не проветривайте, при необходимости выхода — респиратор FFP2/FFP3.", 201, 300),
    Category("hazardous", "Чрезвычайно опасно", "#7a1f2b",
             "Избегайте любого пребывания на улице. Обратитесь к врачу при ухудшении самочувствия.", 301, 500),
]


def sub_index(pollutant: str, conc: float | None) -> int | None:
    """AQI по одному загрязнителю; None, если данных нет."""
    if conc is None or conc < 0:
        return None
    table = BREAKPOINTS[pollutant]
    for c_lo, c_hi, i_lo, i_hi in table:
        if conc <= c_hi or (c_hi == table[-1][1]):
            c = min(max(conc, c_lo), c_hi)
            return round((i_hi - i_lo) / (c_hi - c_lo) * (c - c_lo) + i_lo)
    return 500


def compute_aqi(pm25: float | None = None, pm10: float | None = None,
                no2: float | None = None) -> tuple[int | None, str | None]:
    """Итоговый AQI = максимум по загрязнителям. Возвращает (aqi, доминирующий загрязнитель)."""
    subs = {"pm25": sub_index("pm25", pm25), "pm10": sub_index("pm10", pm10),
            "no2": sub_index("no2", no2)}
    subs = {k: v for k, v in subs.items() if v is not None}
    if not subs:
        return None, None
    dom = max(subs, key=subs.get)
    return subs[dom], dom


def category(aqi: int | None) -> Category | None:
    if aqi is None:
        return None
    for c in CATEGORIES:
        if aqi <= c.hi:
            return c
    return CATEGORIES[-1]


def is_black_sky(aqi: int | None, threshold: int = 151) -> bool:
    return aqi is not None and aqi >= threshold
