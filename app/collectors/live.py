"""Реальные источники (DATA_MODE=live) с приоритетной цепочкой и fallback.

Погода:  OWM (если есть ключ) → Open-Meteo Forecast
PM:      Sensor.Community (по external_id или ближайший ≤5 км) → WAQI → Open-Meteo AQ (CAMS)
NO2:     WAQI → Open-Meteo AQ (SDS011 газы не меряет)
Каждый источник в своём try/except — падение одного не роняет сбор.
"""
from __future__ import annotations

import logging
from datetime import datetime
from math import cos, radians, sqrt

import httpx

from app.collectors.base import RawReading
from app.config import settings
from app.db.models import Station

log = logging.getLogger(__name__)

CENTER = (53.76, 87.15)
SC_RADIUS_KM = 20
SC_MAX_DISTANCE_KM = 5.0
WAQI_MAX_DISTANCE_KM = 10.0
WAQI_BOUNDS = "53.65,87.00,53.92,87.35"  # lat_min,lon_min,lat_max,lon_max


# ---------- OpenWeatherMap ----------
async def _fetch_owm_weather(client: httpx.AsyncClient, lat: float, lon: float) -> dict | None:
    if not settings.owm_api_key:
        return None
    try:
        r = await client.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={"lat": lat, "lon": lon, "appid": settings.owm_api_key,
                    "units": "metric", "lang": "ru"},
            timeout=10,
        )
        r.raise_for_status()
        d = r.json()
        return {
            "temp": d.get("main", {}).get("temp"),
            "humidity": d.get("main", {}).get("humidity"),
            "wind_speed": d.get("wind", {}).get("speed"),
            "wind_dir": d.get("wind", {}).get("deg"),
        }
    except Exception as e:  # noqa: BLE001
        log.warning("OWM weather (%s,%s): %s", lat, lon, e)
        return None


# ---------- Open-Meteo Weather (fallback) ----------
async def _fetch_meteo_weather(client: httpx.AsyncClient, lat: float, lon: float) -> dict:
    try:
        r = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m",
                    "wind_speed_unit": "ms"},
            timeout=10,
        )
        r.raise_for_status()
        c = r.json().get("current", {})
        return {
            "temp": c.get("temperature_2m"),
            "humidity": c.get("relative_humidity_2m"),
            "wind_speed": c.get("wind_speed_10m"),
            "wind_dir": c.get("wind_direction_10m"),
        }
    except Exception as e:  # noqa: BLE001
        log.warning("Open-Meteo weather (%s,%s): %s", lat, lon, e)
        return {}


# ---------- Open-Meteo Air Quality ----------
async def _fetch_meteo_aq(client: httpx.AsyncClient, lat: float, lon: float) -> dict:
    try:
        r = await client.get(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            params={"latitude": lat, "longitude": lon,
                    "current": "pm2_5,pm10,nitrogen_dioxide"},
            timeout=10,
        )
        r.raise_for_status()
        c = r.json().get("current", {})
        return {
            "pm25": c.get("pm2_5"),
            "pm10": c.get("pm10"),
            "no2": c.get("nitrogen_dioxide"),
        }
    except Exception as e:  # noqa: BLE001
        log.warning("Open-Meteo AQ (%s,%s): %s", lat, lon, e)
        return {}


# ---------- Sensor.Community ----------
async def _fetch_sensor_community(client: httpx.AsyncClient) -> list[dict]:
    try:
        url = (f"https://data.sensor.community/airrohr/v1/filter/area="
               f"{CENTER[0]},{CENTER[1]},{SC_RADIUS_KM}")
        r = await client.get(url, timeout=20)
        r.raise_for_status()
        return r.json()
    except Exception as e:  # noqa: BLE001
        log.warning("Sensor.Community fetch failed: %s", e)
        return []


def _group_sc_by_location(items: list[dict]) -> dict[str, dict]:
    locations: dict[str, dict] = {}
    for item in items:
        loc = item.get("location", {})
        loc_id = str(loc.get("id"))
        if not loc_id:
            continue
        if loc_id not in locations:
            locations[loc_id] = {
                "lat": float(loc.get("latitude", 0)),
                "lon": float(loc.get("longitude", 0)),
                "pm25": None, "pm10": None,
                "temp": None, "humidity": None, "pressure": None,
            }
        sensor_type = item.get("sensor", {}).get("sensor_type", {}).get("name", "")
        vals: dict[str, float] = {}
        for v in item.get("sensordatavalues", []):
            try:
                vals[v["value_type"]] = float(v["value"])
            except (ValueError, TypeError):
                pass
        if sensor_type == "SDS011":
            if vals.get("P2") is not None:
                locations[loc_id]["pm25"] = vals["P2"]
            if vals.get("P1") is not None:
                locations[loc_id]["pm10"] = vals["P1"]
        elif sensor_type == "BME280":
            if vals.get("temperature") is not None:
                locations[loc_id]["temp"] = vals["temperature"]
            if vals.get("humidity") is not None:
                locations[loc_id]["humidity"] = vals["humidity"]
            if vals.get("pressure") is not None:
                locations[loc_id]["pressure"] = vals["pressure"]
    return locations


# ---------- WAQI ----------
async def _fetch_waqi_bounds(client: httpx.AsyncClient) -> dict[str, dict]:
    if not settings.waqi_api_key:
        return {}
    try:
        r = await client.get(
            "https://api.waqi.info/map/bounds/",
            params={"latlng": WAQI_BOUNDS, "token": settings.waqi_api_key},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        if data.get("status") != "ok":
            log.warning("WAQI bounds error: %s", data.get("data"))
            return {}
        stations: dict[str, dict] = {}
        for item in data.get("data", []):
            lat, lon = item.get("lat", 0), item.get("lon", 0)
            aqi = item.get("aqi")
            iaqi = item.get("iaqi", {})
            name = item.get("station", {}).get("name", "")
            if not name:
                continue
            stations[name] = {
                "lat": lat, "lon": lon,
                "aqi": aqi if isinstance(aqi, (int, float)) else None,
                "pm25": iaqi.get("pm25", {}).get("v") if isinstance(iaqi.get("pm25"), dict) else None,
                "pm10": iaqi.get("pm10", {}).get("v") if isinstance(iaqi.get("pm10"), dict) else None,
                "no2": iaqi.get("no2", {}).get("v") if isinstance(iaqi.get("no2"), dict) else None,
            }
        return stations
    except Exception as e:  # noqa: BLE001
        log.warning("WAQI bounds fetch failed: %s", e)
        return {}


# ---------- Гео ----------
def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = (dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * (dlon / 2) ** 2
    return R * 2 * sqrt(max(a, 0.0))


def _find_nearest(lat: float, lon: float, items: dict[str, dict], max_km: float) -> tuple[str | None, float]:
    best_id: str | None = None
    best_d = float("inf")
    for item_id, d in items.items():
        dist = _haversine_km(lat, lon, d["lat"], d["lon"])
        if dist < best_d and dist <= max_km:
            best_d = dist
            best_id = item_id
    return best_id, best_d


# ---------- Collector ----------
class LiveCollector:
    async def fetch(self, stations: list[Station], now: datetime) -> list[RawReading]:
        out: list[RawReading] = []

        async with httpx.AsyncClient(timeout=20) as client:
            raw_sc = await _fetch_sensor_community(client)
            sc_locs = _group_sc_by_location(raw_sc)
            log.info("Sensor.Community: %d active locations in %d km radius",
                     len(sc_locs), SC_RADIUS_KM)

            waqi_stations = await _fetch_waqi_bounds(client)
            log.info("WAQI: %d stations in Novokuznetsk bounds", len(waqi_stations))

            for st in stations:
                # Инициализируем ВСЕ переменные до ветвления (фикс UnboundLocalError)
                weather = await _fetch_owm_weather(client, st.lat, st.lon)
                if weather is None:
                    weather = await _fetch_meteo_weather(client, st.lat, st.lon)

                pm25: float | None = None
                pm10: float | None = None
                no2: float | None = None
                temp = weather.get("temp")
                humidity = weather.get("humidity")
                source = "open-meteo"

                # --- Приоритет 1: Sensor.Community ---
                direct = sc_locs.get(st.external_id) if st.external_id else None
                nearest_sc_id, _ = _find_nearest(st.lat, st.lon, sc_locs, SC_MAX_DISTANCE_KM)
                nearest_sc = sc_locs.get(nearest_sc_id) if nearest_sc_id else None
                sc_data = direct or nearest_sc

                if sc_data and (sc_data["pm25"] is not None or sc_data["pm10"] is not None):
                    pm25 = sc_data["pm25"]
                    pm10 = sc_data["pm10"]
                    if sc_data["temp"] is not None:
                        temp = sc_data["temp"]
                    if sc_data["humidity"] is not None:
                        humidity = sc_data["humidity"]
                    source = "sensor.community"

                # --- Приоритет 2: WAQI (всегда ищем, т.к. NO2 там есть даже если PM с SC) ---
                waqi_id, _ = _find_nearest(st.lat, st.lon, waqi_stations, WAQI_MAX_DISTANCE_KM)
                if waqi_id:
                    w = waqi_stations[waqi_id]
                    if pm25 is None:
                        pm25 = w.get("pm25")
                        pm10 = w.get("pm10")
                        if pm25 is not None or pm10 is not None:
                            source = "waqi"
                    if no2 is None and w.get("no2") is not None:
                        no2 = w.get("no2")
                        if source == "open-meteo":
                            source = "waqi"

                # --- Приоритет 3: Open-Meteo Air Quality (добиваем пустые поля) ---
                if pm25 is None or no2 is None:
                    aq = await _fetch_meteo_aq(client, st.lat, st.lon)
                    if pm25 is None:
                        pm25 = aq.get("pm25")
                        pm10 = aq.get("pm10")
                        source = "open-meteo"
                    if no2 is None:
                        no2 = aq.get("no2")

                out.append(RawReading(
                    station_code=st.code,
                    ts=now,
                    pm25=pm25,
                    pm10=pm10,
                    no2=no2,
                    temp=temp,
                    humidity=humidity,
                    wind_speed=weather.get("wind_speed"),
                    wind_dir=weather.get("wind_dir"),
                    source=source,
                ))

        log.info("LiveCollector: %d stations processed", len(out))
        return out