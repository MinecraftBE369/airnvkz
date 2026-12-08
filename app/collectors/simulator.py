"""Симулятор данных по суточным профилям из раздела 4.3 проекта.

- Куйбышевский, Орджоникидзевский: вечерний скачок после 18:00 (печное отопление);
- Центральный: два пика (утренний и вечерний час пик);
- Заводской, Кузнецкий: стабильно высокие значения, небольшое снижение днём;
- Новоильинский: рост ночью (дым от разрезов при СВ-ветре).
Общественные датчики выдают «сырые» PM с влажностным смещением — коррекция восстанавливает значение.
"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta

from app.collectors.base import TZ_OFFSET_H, RawReading
from app.db.models import Station


def _wrap_gauss(h: float, c: float, sd: float) -> float:
    d = min(abs(h - c), 24 - abs(h - c))
    return math.exp(-(d**2) / (2 * sd**2))


def _gauss(h: float, c: float, sd: float) -> float:
    return math.exp(-((h - c) ** 2) / (2 * sd**2))


# slug -> (база PM2.5 мкг/м3, функция множителя от местного часа)
PROFILES = {
    "central": (42.0, lambda h: 0.8 + 0.6 * _gauss(h, 8.5, 1.5) + 0.8 * _gauss(h, 18, 1.8)),
    "kuibyshevsky": (30.0, lambda h: 0.6 + 2.8 * _wrap_gauss(h, 21, 3.2)),
    "ordzhonikidzevsky": (20.0, lambda h: 0.7 + 1.6 * _wrap_gauss(h, 20.5, 3.0)),
    "zavodskoy": (36.0, lambda h: 1.05 - 0.15 * _gauss(h, 14, 3)),
    "kuznetsky": (55.0, lambda h: 1.05 - 0.12 * _gauss(h, 14, 3)),
    "novoilyinsky": (8.0, lambda h: 0.8 + 1.2 * _wrap_gauss(h, 2, 3.5)),
}
# slug -> (NO2 база мкг/м3, БаП база в долях ПДК) — только для постов
GAS_BASE = {
    "central": (95.0, 6.5), "zavodskoy": (70.0, 7.0), "kuznetsky": (75.0, 6.0),
    "kuibyshevsky": (45.0, 8.0), "ordzhonikidzevsky": (40.0, 4.0), "novoilyinsky": (25.0, 2.5),
}


def weather(local_hour: float, rng: random.Random) -> dict:
    """Зимняя погода: ночью — холодно, штиль (инверсия), ветер СВ."""
    temp = -14 + 4 * math.sin((local_hour - 9) / 24 * 2 * math.pi) + rng.gauss(0, 0.5)
    night = _wrap_gauss(local_hour, 3, 4.5)
    wind = max(0.3, 3.2 - 2.6 * night + rng.gauss(0, 0.3))
    wdir = (45 + rng.gauss(0, 20)) % 360 if night > 0.4 else (225 + rng.gauss(0, 30)) % 360
    hum = min(95, max(55, 72 + 14 * night + rng.gauss(0, 3)))
    return {"temp": round(temp, 1), "humidity": round(hum, 0),
            "wind_speed": round(wind, 1), "wind_dir": round(wdir, 0)}


class SimulatorCollector:
    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)

    def reading(self, st: Station, slug: str, ts: datetime) -> RawReading:
        local_h = ((ts.hour + ts.minute / 60) + TZ_OFFSET_H) % 24
        base, shape = PROFILES[slug]
        w = weather(local_h, self.rng)
        # Штиль/инверсия усиливают накопление примесей
        inversion = 1.0 + 0.25 * max(0.0, (1.5 - w["wind_speed"]) / 1.5)
        true25 = max(1.0, base * shape(local_h) * inversion * self.rng.lognormvariate(0, 0.07))
        r = RawReading(station_code=st.code, ts=ts, source="simulator", **w)
        if st.kind == "official":
            r.pm25 = round(true25, 1)
            r.pm10 = round(true25 * self.rng.uniform(1.5, 1.8), 1)
            no2_base, bap_base = GAS_BASE[slug]
            traffic = 0.6 + 0.5 * _gauss(local_h, 8.5, 1.8) + 0.6 * _gauss(local_h, 18, 2) \
                if slug in ("central", "kuibyshevsky") else 0.9 + 0.2 * self.rng.random()
            r.no2 = round(no2_base * traffic * self.rng.lognormvariate(0, 0.08), 1)
            heating = 0.7 + 0.9 * _wrap_gauss(local_h, 21, 4)
            r.bap_pdk = round(bap_base * heating * self.rng.lognormvariate(0, 0.1), 2)
        else:
            # «сырое» показание лазерного датчика: завышено влажностью
            raw25 = (true25 + 0.0862 * w["humidity"] - 5.75) / 0.524
            raw25 *= self.rng.lognormvariate(0, 0.08)
            r.pm25 = round(max(raw25, 0.5), 1)
            r.pm10 = round(r.pm25 * self.rng.uniform(1.4, 1.9), 1)
        return r

    async def fetch(self, stations: list[Station], now: datetime) -> list[RawReading]:
        return [self.reading(s, s.district.slug, now) for s in stations]

    def backfill(self, stations: list[Station], now: datetime, hours: int = 72) -> list[RawReading]:
        out = []
        base = now.replace(minute=0, second=0, microsecond=0)
        for k in range(hours, 0, -1):
            ts = base - timedelta(hours=k)
            out += [self.reading(s, s.district.slug, ts) for s in stations]
        return out
