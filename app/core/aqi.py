"""Расчёт NVKZ-AQI с учётом режима НМУ (Чёрное небо)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import logging

log = logging.getLogger(__name__)

# (conc_lo, conc_hi, aqi_lo, aqi_hi)
_PM25 = [(0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
         (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 500.4, 301, 500)]
_PM10 = [(0, 54, 0, 50), (55, 154, 51, 100), (155, 254, 101, 150),
         (255, 354, 151, 200), (355, 424, 201, 300), (425, 604, 301, 500)]
_NO2 = [(0, 100, 0, 50), (101, 188, 51, 100), (189, 677, 101, 150),
        (678, 1220, 151, 200), (1221, 2348, 201, 300), (2349, 3852, 301, 500)]

BREAKPOINTS = {"pm25": _PM25, "pm10": _PM10, "no2": _NO2}

@dataclass(frozen=True)
class Category:
    key: str
    label: str
    color: str
    advice: str
    lo: int
    hi: int

CATEGORIES = [
    Category("good", "Чисто", "#2e9e4f", "Воздух чистый. Можно открывать окна.", 0, 50),
    Category("moderate", "Умеренно", "#e6c200", "Возможен дискомфорт для аллергиков.", 51, 100),
    Category("sensitive", "Вредно для чувствительных", "#f08a24",
             "Детям и пожилым сократить время на улице.", 101, 150),
    Category("unhealthy", "Опасно (Чёрное небо)", "#d63a2f",
             "Режим НМУ. Закройте окна, используйте респиратор.", 151, 200),
    Category("very_unhealthy", "Очень опасно", "#8e3fa0",
             "Оставайтесь в помещении, не проветривайте.", 201, 300),
    Category("hazardous", "Чрезвычайно опасно", "#7a1f2b",
             "Избегайте любого пребывания на улице.", 301, 500),
]

def sub_index(pollutant: str, conc: float | None) -> int | None:
    if conc is None or conc < 0:
        return None
    table = BREAKPOINTS[pollutant]
    for c_lo, c_hi, i_lo, i_hi in table:
        if conc <= c_hi or (c_hi == table[-1][1]):
            c = min(max(conc, c_lo), c_hi)
            return round((i_hi - i_lo) / (c_hi - c_lo) * (c - c_lo) + i_lo)
    return 500

def compute_nvkz_aqi(
    pm25: float | None = None,
    pm10: float | None = None,
    no2: float | None = None,
    bap_pdk: float | None = None,
    nmu_active: bool = False,
    humidity: float | None = None
) -> tuple[int | None, str | None]:
    """
    NVKZ-AQI с учётом:
    - режима НМУ (минимальный AQI = 151 если активен)
    - коррекции PM2.5 при влажности >85%
    - бензпирена (вес 1.5 в режиме НМУ)
    """
    # Коррекция PM2.5 по влажности
    if pm25 is not None and humidity is not None and humidity > 85:
        correction_factor = 1 + 0.25 * (humidity / 100) ** 5
        pm25_corrected = pm25 / correction_factor
        log.info(f"Коррекция PM2.5: {pm25} -> {pm25_corrected} (влажность {humidity}%)")
    else:
        pm25_corrected = pm25
    
    # Базовый AQI
    subs = {
        "pm25": sub_index("pm25", pm25_corrected),
        "pm10": sub_index("pm10", pm10),
        "no2": sub_index("no2", no2)
    }
    subs = {k: v for k, v in subs.items() if v is not None}
    
    if not subs:
        return None, None
    
    aqi = max(subs.values())
    dominant = max(subs, key=subs.get)
    
    # Режим НМУ: минимальный AQI = 151
    if nmu_active and aqi < 151:
        aqi = 151
        dominant = "nmu_forced"
    
    # Бензпирен: вес 1.5 в режиме НМУ
    if bap_pdk is not None and nmu_active:
        bap_aqi = min(round(bap_pdk * 100 * 1.5), 500)
        if bap_aqi > aqi:
            aqi = bap_aqi
            dominant = "bap"
    
    return aqi, dominant

def category(aqi: int | None) -> Category | None:
    if aqi is None:
        return None
    for c in CATEGORIES:
        if aqi <= c.hi:
            return c
    return CATEGORIES[-1]

def is_black_sky(aqi: int | None, threshold: int = 151) -> bool:
    return aqi is not None and aqi >= threshold

# Алиас для совместимости с aggregator.py из макета
def compute_aqi(pm25=None, pm10=None, no2=None):
    return compute_nvkz_aqi(pm25=pm25, pm10=pm10, no2=no2)