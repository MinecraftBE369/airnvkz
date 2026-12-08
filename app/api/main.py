from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.aqi import CATEGORIES
from app.db.models import Feedback
from app.db.session import SessionLocal
from app.services import aggregator as agg
from app.services.pipeline import bootstrap, poll

log = logging.getLogger(__name__)
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


async def get_session():
    async with SessionLocal() as s:
        yield s


@asynccontextmanager
async def lifespan(app: FastAPI):
    await bootstrap()
    scheduler = AsyncIOScheduler()
    scheduler.add_job(poll, "interval", minutes=settings.poll_interval_min, id="poll")
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="Воздух Новокузнецка", version="0.1.0", lifespan=lifespan)


@app.get("/api/districts")
async def districts(s: AsyncSession = Depends(get_session)):
    """Текущее состояние воздуха по районам (AQI, PM, NO2, бензпирен, цвет, рекомендации)."""
    return await agg.districts_current(s)


@app.get("/api/stations")
async def stations(s: AsyncSession = Depends(get_session)):
    return await agg.stations_current(s)


@app.get("/api/districts/{slug}/history")
async def history(slug: str, hours: int = Query(48, ge=1, le=24 * 14),
                  s: AsyncSession = Depends(get_session)):
    """Почасовая история района + сравнение день/ночь."""
    h = await agg.district_history(s, slug, hours)
    if not h:
        raise HTTPException(404, "Район не найден или нет данных")
    return {"slug": slug, "hours": hours, "points": h, "day_night": agg.day_night_stats(h)}


@app.get("/api/grid")
async def grid(nx: int = Query(40, ge=5, le=100), ny: int = Query(40, ge=5, le=100),
               s: AsyncSession = Depends(get_session)):
    """Сетка AQI, интерполированная методом IDW (для тепловой карты)."""
    return await agg.idw_layer(s, nx, ny)


@app.get("/api/scale")
async def scale():
    return [{"key": c.key, "label": c.label, "color": c.color, "lo": c.lo, "hi": c.hi,
             "advice": c.advice} for c in CATEGORIES]


class FeedbackIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


@app.post("/api/feedback", status_code=201)
async def feedback(body: FeedbackIn, s: AsyncSession = Depends(get_session)):
    s.add(Feedback(text=body.text.strip(), channel="web"))
    await s.commit()
    return {"ok": True}


@app.get("/api/health")
async def health():
    return {"status": "ok", "mode": settings.data_mode}


@app.get("/")
async def index():
    return FileResponse(WEB_DIR / "index.html")


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
