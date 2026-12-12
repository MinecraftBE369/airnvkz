"""Построение эко-маршрута через зоны с лучшим воздухом."""
from __future__ import annotations

from app.services.spatial import find_nearby_stations
from app.services.aggregator import latest_by_station
from sqlalchemy.ext.asyncio import AsyncSession

async def build_eco_route(
    session: AsyncSession,
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    max_detour_km: float = 2.0
) -> dict:
    """
    Построить маршрут от start до end через точки с лучшим AQI.
    Упрощённый алгоритм: ищем станции с низким AQI в радиусе max_detour_km.
    """
    # Находим станции рядом с началом и концом
    start_stations = await find_nearby_stations(session, start_lat, start_lon, max_detour_km)
    end_stations = await find_nearby_stations(session, end_lat, end_lon, max_detour_km)
    
    # Получаем текущие измерения
    latest = await latest_by_station(session)
    
    # Оцениваем AQI для каждой станции
    def get_aqi(station_id: int) -> int | None:
        m = latest.get(station_id)
        return m.aqi if m else None
    
    # Сортируем по AQI (лучшие первые)
    start_stations.sort(key=lambda s: get_aqi(s["id"]) or 999)
    end_stations.sort(key=lambda s: get_aqi(s["id"]) or 999)
    
    # Берём лучшую точку рядом с началом и концом
    waypoints = []
    if start_stations:
        waypoints.append({
            "lat": start_lat,
            "lon": start_lon,
            "type": "start"
        })
        if start_stations[0]["distance_km"] > 0.1:  # Если станция не в точке старта
            waypoints.append({
                "lat": start_stations[0]["lat"],
                "lon": start_stations[0]["lon"],
                "type": "via",
                "station": start_stations[0]["name"],
                "aqi": get_aqi(start_stations[0]["id"])
            })
    
    if end_stations:
        if end_stations[0]["distance_km"] > 0.1:
            waypoints.append({
                "lat": end_stations[0]["lat"],
                "lon": end_stations[0]["lon"],
                "type": "via",
                "station": end_stations[0]["name"],
                "aqi": get_aqi(end_stations[0]["id"])
            })
        waypoints.append({
            "lat": end_lat,
            "lon": end_lon,
            "type": "end"
        })
    
    return {
        "waypoints": waypoints,
        "total_distance_km": sum(
            _haversine(waypoints[i]["lat"], waypoints[i]["lon"],
                      waypoints[i+1]["lat"], waypoints[i+1]["lon"])
            for i in range(len(waypoints)-1)
        ),
        "avg_aqi": _avg_aqi(waypoints)
    }

def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Расстояние между точками в км (формула Haversine)."""
    from math import radians, sin, cos, sqrt, atan2
    
    R = 6371  # Радиус Земли в км
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    return R * c

def _avg_aqi(waypoints: list[dict]) -> float | None:
    aqis = [w["aqi"] for w in waypoints if w.get("aqi") is not None]
    return round(sum(aqis) / len(aqis)) if aqis else None