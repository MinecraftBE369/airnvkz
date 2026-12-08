"""Запуск сбора данных: бэкфилл истории и периодический опрос."""
from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.collectors.live import LiveCollector
from app.collectors.simulator import SimulatorCollector
from app.config import settings
from app.db.models import Measurement, Station
from app.db.seed import seed
from app.db.session import SessionLocal, init_db
from app.services.aggregator import ingest, utcnow

log = logging.getLogger(__name__)
simulator = SimulatorCollector()
live = LiveCollector()


async def _stations(session) -> list[Station]:
    return list((await session.execute(
        select(Station).options(selectinload(Station.district)))).scalars())


async def bootstrap() -> None:
    await init_db()
    async with SessionLocal() as s:
        await seed(s)
        if settings.data_mode == "simulator":
            count = (await s.execute(select(func.count(Measurement.id)))).scalar()
            if not count:
                n = await ingest(s, simulator.backfill(await _stations(s), utcnow(), hours=72))
                log.info("Backfill: %d измерений", n)
    await poll()


async def poll() -> int:
    async with SessionLocal() as s:
        stations = await _stations(s)
        collector = simulator if settings.data_mode == "simulator" else live
        readings = await collector.fetch(stations, utcnow())
        n = await ingest(s, readings)
        log.info("Poll (%s): %d новых измерений", settings.data_mode, n)
        return n
