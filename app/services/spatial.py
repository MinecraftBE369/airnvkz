"""Пространственные запросы PostGIS."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

async def find_nearby_stations(
    session: AsyncSession,
    lat: float,
    lon: float,
    radius_km: float = 2.0
) -> list[dict]:
    """
    Найти станции в радиусе radius_km от точки (lat, lon).
    Использует ST_DWithin с географическим типом для точного расчёта расстояния.
    """
    query = text("""
        SELECT 
            s.id, s.code, s.name, s.kind,
            ST_Distance(
                s.geom::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
            ) / 1000 as distance_km
        FROM stations s
        WHERE ST_DWithin(
            s.geom::geography,
            ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
            :radius_m
        )
        ORDER BY distance_km
    """)
    
    result = await session.execute(query, {
        "lat": lat,
        "lon": lon,
        "radius_m": radius_km * 1000
    })
    
    return [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "kind": row.kind,
            "distance_km": round(row.distance_km, 2)
        }
        for row in result
    ]

async def get_citizen_reports_in_radius(
    session: AsyncSession,
    lat: float,
    lon: float,
    radius_km: float = 5.0,
    status: str = "new"
) -> list[dict]:
    """Получить жалобы в радиусе."""
    query = text("""
        SELECT 
            id, lat, lon, photo_url, description, status, created_at,
            ST_Distance(
                geom::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
            ) / 1000 as distance_km
        FROM citizen_reports
        WHERE status = :status
          AND ST_DWithin(
            geom::geography,
            ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
            :radius_m
          )
        ORDER BY created_at DESC
    """)
    
    result = await session.execute(query, {
        "lat": lat,
        "lon": lon,
        "radius_m": radius_km * 1000,
        "status": status
    })
    
    return [
        {
            "id": row.id,
            "lat": row.lat,
            "lon": row.lon,
            "photo_url": row.photo_url,
            "description": row.description,
            "status": row.status,
            "created_at": row.created_at.isoformat(),
            "distance_km": round(row.distance_km, 2)
        }
        for row in result
    ]