from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.db.models import Station

TZ_OFFSET_H = 7  # Новокузнецк, UTC+7


@dataclass
class RawReading:
    station_code: str
    ts: datetime  # UTC naive
    pm25: float | None = None
    pm10: float | None = None
    no2: float | None = None
    bap_pdk: float | None = None
    temp: float | None = None
    humidity: float | None = None
    wind_speed: float | None = None
    wind_dir: float | None = None
    source: str = ""


class Collector(Protocol):
    async def fetch(self, stations: list[Station], now: datetime) -> list[RawReading]: ...
