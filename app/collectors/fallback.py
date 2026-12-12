"""Fallback-логика: если внешний API упал — используем последние данные из БД или симулятор."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Measurement, Station
from app.services.aggregator import utcnow

log = logging.getLogger(__name__)

async def get_latest_measurements(session: AsyncSession, max_age_hours: int = 6) -> dict[int, Measurement]:
    """Получить последние измерения станций не старше max_age_hours."""
    since = utcnow() - timedelta(hours=max_age_hours)
    rows = (await session.execute(
        select(Measurement)
        .where(Measurement.ts >= since)
        .order_by(Measurement.ts.desc())
    )).scalars()
    
    latest: dict[int, Measurement] = {}
    for m in rows:
        if m.station_id not in latest:
            latest[m.station_id] = m
    return latest

async def fallback_to_simulator(stations: list[Station], now: datetime) -> list:
    """Если все внешние источники упали — генерируем данные симулятором."""
    from app.collectors.simulator import SimulatorCollector
    
    log.warning("Все внешние источники недоступны, используем симулятор")
    simulator = SimulatorCollector()
    return await simulator.fetch(stations, now)

async def collect_with_fallback(session: AsyncSession, stations: list[Station], now: datetime) -> list:
    """
    Стратегия сбора данных:
    1. Пробуем live-источники (Open-Meteo, Sensor.Community)
    2. Если упали — берём последние данные из БД (не старше 6 часов)
    3. Если и их нет — симулятор
    """
    from app.collectors.live import LiveCollector
    
    # Пробуем live
    try:
        collector = LiveCollector()
        readings = await collector.fetch(stations, now)
        if readings:
            log.info(f"Live-данные получены: {len(readings)} измерений")
            return readings
    except Exception as e:
        log.warning(f"Live-источники недоступны: {e}")
    
    # Fallback на БД
    latest = await get_latest_measurements(session, max_age_hours=6)
    if latest:
        log.info(f"Используем последние данные из БД: {len(latest)} станций")
        # Конвертируем Measurement в RawReading для pipeline
        from app.collectors.base import RawReading
        readings = []
        for m in latest.values():
            station = next((s for s in stations if s.id == m.station_id), None)
            if station:
                readings.append(RawReading(
                    station_code=station.code,
                    ts=m.ts,
                    pm25=m.pm25,
                    pm10=m.pm10,
                    no2=m.no2,
                    bap_pdk=m.bap_pdk,
                    temp=m.temp,
                    humidity=m.humidity,
                    wind_speed=m.wind_speed,
                    wind_dir=m.wind_dir,
                    source="fallback_db"
                ))
        return readings
    
    # Fallback на симулятор
    return await fallback_to_simulator(stations, now)