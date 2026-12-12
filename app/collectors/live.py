"""Реальные источники (DATA_MODE=live).
Sensor.Community: группировка по location (один location = несколько sensors).
Open-Meteo: погода и модельный NO2.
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
    """Open-Meteo: температура, влажность, ветер."""
    r = await client.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": CENTER[0],
            "longitude": CENTER[1],
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
            "wind_speed_unit": "ms"
        }
    )
    c = r.json()["current"]
    return {
        "temp": c["temperature_2m"],
        "humidity": c["relative_humidity_2m"],
        "wind_speed": c["wind_speed_10m"],
        "wind_dir": c["wind_direction_10m"]
    }

async def fetch_no2(client: httpx.AsyncClient) -> float | None:
    """Open-Meteo Air Quality: модельный NO2."""
    r = await client.get(
        "https://air-quality-api.open-meteo.com/v1/air-quality",
        params={
            "latitude": CENTER[0],
            "longitude": CENTER[1],
            "current": "nitrogen_dioxide"
        }
    )
    return r.json().get("current", {}).get("nitrogen_dioxide")

async def fetch_sensor_community(client: httpx.AsyncClient) -> list[dict]:
    """Sensor.Community: все датчики в радиусе."""
    url = f"https://data.sensor.community/airrohr/v1/filter/area={CENTER[0]},{CENTER[1]},{RADIUS_KM}"
    return (await client.get(url)).json()

class LiveCollector:
    async def fetch(self, stations: list[Station], now: datetime) -> list[RawReading]:
        """
        Группируем данные по location.id, т.к. один location может иметь
        несколько sensors (SDS011 для PM, BME280 для метео).
        """
        by_loc = {s.external_id: s for s in stations if s.external_id}
        out: list[RawReading] = []
        
        async with httpx.AsyncClient(timeout=20) as client:
            # Погода из Open-Meteo (резерв, если у датчика нет BME280)
            try:
                weather = await fetch_weather(client)
            except Exception as e:
                log.warning("Open-Meteo weather failed: %s", e)
                weather = {}
            
            # NO2 из Open-Meteo
            try:
                no2 = await fetch_no2(client)
            except Exception as e:
                log.warning("Open-Meteo NO2 failed: %s", e)
                no2 = None
            
            # Датчики Sensor.Community
            try:
                sensors = await fetch_sensor_community(client)
            except Exception as e:
                log.warning("Sensor.Community failed: %s", e)
                sensors = []
        
        # Группируем по location
        locations: dict[str, dict] = {}
        for item in sensors:
            loc_id = str(item.get("location", {}).get("id"))
            if loc_id not in by_loc:
                continue
            
            sensor = item.get("sensor", {})
            sensor_type = sensor.get("sensor_type", {}).get("name", "")
            values = {v["value_type"]: float(v["value"]) for v in item.get("sensordatavalues", [])}
            
            if loc_id not in locations:
                locations[loc_id] = {
                    "station": by_loc[loc_id],
                    "pm25": None,
                    "pm10": None,
                    "temp": None,
                    "humidity": None,
                    "pressure": None
                }
            
            # SDS011: PM10 (P1) и PM2.5 (P2)
            if sensor_type == "SDS011":
                locations[loc_id]["pm10"] = values.get("P1")
                locations[loc_id]["pm25"] = values.get("P2")
            
            # BME280: температура, влажность, давление
            elif sensor_type == "BME280":
                locations[loc_id]["temp"] = values.get("temperature")
                locations[loc_id]["humidity"] = values.get("humidity")
                locations[loc_id]["pressure"] = values.get("pressure")
        
        # Создаём RawReading для каждого location
        for loc_id, data in locations.items():
            # Если нет метео с датчика — берём из Open-Meteo
            temp = data["temp"] if data["temp"] is not None else weather.get("temp")
            humidity = data["humidity"] if data["humidity"] is not None else weather.get("humidity")
            wind_speed = weather.get("wind_speed")
            wind_dir = weather.get("wind_dir")
            
            out.append(RawReading(
                station_code=data["station"].code,
                ts=now,
                pm25=data["pm25"],
                pm10=data["pm10"],
                no2=no2,
                temp=temp,
                humidity=humidity,
                wind_speed=wind_speed,
                wind_dir=wind_dir,
                source="sensor.community"
            ))
        
        log.info(f"Sensor.Community: {len(out)} locations with data")
        return out