"""Реальные источники (DATA_MODE=live).

- Sensor.Community (бывш. Luftdaten): общественные лазерные датчики PM, без ключа.
  https://data.sensor.community/airrohr/v1/filter/area=lat,lon,radius_km
- Open-Meteo: погода (температура, влажность, ветер) и модельный NO2 (CAMS).
Посты Росгидромета публичного API не имеют — подключаются отдельным адаптером
(например, при получении доступа к данным «Чистого воздуха»).
"""
from __future__ import annotations

import logging
from datetime import datetime

import httpx

from app.collectors.base import RawReading
from app.db.models import Station

log = logging.getLogger(__name__)
CENTER = (53.76, 87.15)
RADIUS_KM = 20


async def fetch_weather(client: httpx.AsyncClient) -> dict:
    r = await client.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": CENTER[0], "longitude": CENTER[1],
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
        "wind_speed_unit": "ms"})
    c = r.json()["current"]
    return {"temp": c["temperature_2m"], "humidity": c["relative_humidity_2m"],
            "wind_speed": c["wind_speed_10m"], "wind_dir": c["wind_direction_10m"]}


async def fetch_no2(client: httpx.AsyncClient) -> float | None:
    r = await client.get("https://air-quality-api.open-meteo.com/v1/air-quality", params={
        "latitude": CENTER[0], "longitude": CENTER[1], "current": "nitrogen_dioxide"})
    return r.json().get("current", {}).get("nitrogen_dioxide")


async def fetch_sensor_community(client: httpx.AsyncClient) -> list[dict]:
    url = f"https://data.sensor.community/airrohr/v1/filter/area={CENTER[0]},{CENTER[1]},{RADIUS_KM}"
    return (await client.get(url)).json()


class LiveCollector:
    async def fetch(self, stations: list[Station], now: datetime) -> list[RawReading]:
        by_ext = {s.external_id: s for s in stations if s.external_id}
        out: list[RawReading] = []
        async with httpx.AsyncClient(timeout=20) as client:
            try:
                weather = await fetch_weather(client)
            except Exception as e:  # noqa: BLE001
                log.warning("Open-Meteo weather failed: %s", e)
                weather = {}
            try:
                no2 = await fetch_no2(client)
            except Exception as e:  # noqa: BLE001
                log.warning("Open-Meteo NO2 failed: %s", e)
                no2 = None
            try:
                sensors = await fetch_sensor_community(client)
            except Exception as e:  # noqa: BLE001
                log.warning("Sensor.Community failed: %s", e)
                sensors = []
        for item in sensors:
            sid = str(item.get("sensor", {}).get("id"))
            st = by_ext.get(sid)
            if not st:
                continue
            vals = {v["value_type"]: float(v["value"]) for v in item.get("sensordata_values", [])}
            out.append(RawReading(station_code=st.code, ts=now, pm25=vals.get("P2"),
                                  pm10=vals.get("P1"), no2=no2, source="sensor.community", **weather))
        return out
