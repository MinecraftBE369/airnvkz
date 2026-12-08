"""Агрегация: приём измерений (верификация, коррекция, AQI) и выборки для API/бота."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.collectors.base import TZ_OFFSET_H, RawReading
from app.core.aqi import category, compute_aqi, is_black_sky
from app.core.correction import correct_community_pm, validate
from app.core.idw import idw_grid
from app.db.models import District, Measurement, Station


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def local_hour(ts: datetime) -> int:
    return (ts.hour + TZ_OFFSET_H) % 24


async def ingest(session: AsyncSession, readings: list[RawReading]) -> int:
    stations = {s.code: s for s in (await session.execute(select(Station))).scalars()}
    if not readings:
        return 0
    existing = set((await session.execute(
        select(Measurement.station_id, Measurement.ts).where(
            Measurement.ts >= min(r.ts for r in readings)))).all())
    added = 0
    for r in readings:
        st = stations.get(r.station_code)
        if not st or (st.id, r.ts) in existing:
            continue
        raw25, raw10 = validate(r.pm25, r.pm10)
        if st.kind == "community":
            pm25, pm10 = correct_community_pm(raw25, raw10, r.humidity)
        else:
            pm25, pm10 = raw25, raw10
        aqi, _ = compute_aqi(pm25, pm10, r.no2)
        session.add(Measurement(
            station_id=st.id, ts=r.ts, pm25_raw=raw25, pm10_raw=raw10, pm25=pm25, pm10=pm10,
            no2=r.no2, bap_pdk=r.bap_pdk, temp=r.temp, humidity=r.humidity,
            wind_speed=r.wind_speed, wind_dir=r.wind_dir, aqi=aqi, source=r.source))
        added += 1
    await session.commit()
    return added


def _mean(vals: list[float | None]) -> float | None:
    v = [x for x in vals if x is not None]
    return round(sum(v) / len(v), 1) if v else None


async def latest_by_station(session: AsyncSession, max_age_h: int = 3) -> dict[int, Measurement]:
    """Последнее измерение каждой станции не старше max_age_h часов."""
    since = utcnow() - timedelta(hours=max_age_h)
    rows = (await session.execute(
        select(Measurement).where(Measurement.ts >= since).order_by(Measurement.ts))).scalars()
    out: dict[int, Measurement] = {}
    for m in rows:
        out[m.station_id] = m
    return out


def _wmean(items: list[tuple[float | None, float]]) -> float | None:
    num = sum(v * w for v, w in items if v is not None)
    den = sum(w for v, w in items if v is not None)
    return round(num / den, 1) if den else None


async def districts_current(session: AsyncSession) -> list[dict]:
    districts = (await session.execute(
        select(District).options(selectinload(District.stations)).order_by(District.id))).scalars().all()
    latest = await latest_by_station(session)

    # Газы (NO2, БаП) измеряют только посты: для районов без поста — IDW от постов
    gas_pts = {"no2": [], "bap_pdk": []}
    for d in districts:
        for s in d.stations:
            m = latest.get(s.id)
            if m and s.kind == "official":
                for k in gas_pts:
                    if getattr(m, k) is not None:
                        gas_pts[k].append((s.lat, s.lon, getattr(m, k)))

    def interp(key: str, lat: float, lon: float) -> float | None:
        pts = gas_pts[key]
        if not pts:
            return None
        g = idw_grid(pts, (lat, lon, lat, lon), nx=1, ny=1)
        return g["values"][0][0]

    result = []
    for d in districts:
        ms = [(latest[s.id], 2.0 if s.kind == "official" else 1.0) for s in d.stations if s.id in latest]
        pm25 = _wmean([(m.pm25, w) for m, w in ms])
        pm10 = _wmean([(m.pm10, w) for m, w in ms])
        own_no2 = _wmean([(m.no2, w) for m, w in ms])
        own_bap = _wmean([(m.bap_pdk, w) for m, w in ms])
        no2 = own_no2 if own_no2 is not None else interp("no2", d.lat, d.lon)
        bap = own_bap if own_bap is not None else interp("bap_pdk", d.lat, d.lon)
        # В AQI идут только измеренные значения; интерполированные газы — справочно
        aqi, dom = compute_aqi(pm25, pm10, own_no2)
        cat = category(aqi)
        newest = max((m.ts for m, _ in ms), default=None)
        wind = next((m for m, _ in ms if m.wind_speed is not None), None)
        result.append({
            "slug": d.slug, "name": d.name, "description": d.description,
            "lat": d.lat, "lon": d.lon, "polygon": d.polygon,
            "pm25": pm25, "pm10": pm10, "no2": no2, "bap_pdk": bap,
            "gas_interpolated": own_no2 is None,
            "aqi": aqi, "dominant": dom,
            "category": cat.key if cat else None, "label": cat.label if cat else "Нет данных",
            "color": cat.color if cat else "#9aa0a6", "advice": cat.advice if cat else "",
            "black_sky": is_black_sky(aqi),
            "updated": newest.isoformat() + "Z" if newest else None,
            "weather": {"temp": wind.temp, "humidity": wind.humidity,
                        "wind_speed": wind.wind_speed, "wind_dir": wind.wind_dir} if wind else None,
        })
    return result


async def stations_current(session: AsyncSession) -> list[dict]:
    stations = (await session.execute(
        select(Station).options(selectinload(Station.district)))).scalars().all()
    latest = await latest_by_station(session)
    out = []
    for s in stations:
        m = latest.get(s.id)
        cat = category(m.aqi) if m else None
        out.append({
            "code": s.code, "name": s.name, "district": s.district.name, "kind": s.kind,
            "lat": s.lat, "lon": s.lon,
            "pm25": m.pm25 if m else None, "pm10": m.pm10 if m else None,
            "no2": m.no2 if m else None, "bap_pdk": m.bap_pdk if m else None,
            "aqi": m.aqi if m else None, "color": cat.color if cat else "#9aa0a6",
            "updated": m.ts.isoformat() + "Z" if m else None,
        })
    return out


async def district_history(session: AsyncSession, slug: str, hours: int = 48) -> list[dict]:
    d = (await session.execute(select(District).where(District.slug == slug))).scalar_one_or_none()
    if not d:
        return []
    since = utcnow() - timedelta(hours=hours)
    rows = (await session.execute(
        select(Measurement, Station).join(Station, Station.id == Measurement.station_id)
        .where(Station.district_id == d.id, Measurement.ts >= since).order_by(Measurement.ts))).all()
    buckets: dict[datetime, list[Measurement]] = defaultdict(list)
    for m, _s in rows:
        buckets[m.ts.replace(minute=0, second=0, microsecond=0)].append(m)
    out = []
    for ts in sorted(buckets):
        ms = buckets[ts]
        pm25, pm10, no2 = (_mean([getattr(m, k) for m in ms]) for k in ("pm25", "pm10", "no2"))
        aqi, _ = compute_aqi(pm25, pm10, no2)
        out.append({"ts": ts.isoformat() + "Z", "local_hour": local_hour(ts), "pm25": pm25, "pm10": pm10,
                    "no2": no2, "bap_pdk": _mean([m.bap_pdk for m in ms]), "aqi": aqi,
                    "temp": _mean([m.temp for m in ms]), "wind_speed": _mean([m.wind_speed for m in ms])})
    return out


def day_night_stats(history: list[dict]) -> dict:
    """День: 09–21 по местному времени, ночь: 21–09."""
    day = [h["aqi"] for h in history if h["aqi"] is not None and 9 <= h["local_hour"] < 21]
    night = [h["aqi"] for h in history if h["aqi"] is not None and not 9 <= h["local_hour"] < 21]
    avg = lambda v: round(sum(v) / len(v)) if v else None  # noqa: E731
    return {"day_avg_aqi": avg(day), "night_avg_aqi": avg(night),
            "day_max_aqi": max(day) if day else None, "night_max_aqi": max(night) if night else None}


async def idw_layer(session: AsyncSession, nx: int = 40, ny: int = 40) -> dict:
    sts = await stations_current(session)
    pts = [(s["lat"], s["lon"], s["aqi"]) for s in sts if s["aqi"] is not None]
    if not pts:
        return {"values": []}
    lats, lons = [p[0] for p in pts], [p[1] for p in pts]
    pad = 0.04
    bbox = (min(lats) - pad, min(lons) - pad, max(lats) + pad, max(lons) + pad)
    return idw_grid(pts, bbox, nx, ny)
