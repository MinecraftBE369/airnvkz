"""Сравнение общественных датчиков с эталонным постом района (метод «сравнительный анализ»).

Запуск: python -m app.tools.compare
Сравнивает PM2.5 до и после коррекции по влажности с постом Росгидромета в том же районе.
"""
import asyncio
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.correction import relative_error
from app.db.models import Measurement, Station
from app.db.session import SessionLocal


async def main() -> None:
    async with SessionLocal() as s:
        stations = (await s.execute(select(Station).options(selectinload(Station.district)))).scalars().all()
        rows = (await s.execute(select(Measurement))).scalars().all()
    series: dict[tuple[int, str], dict] = defaultdict(dict)
    for m in rows:
        series[(m.station_id, "raw")][m.ts] = m.pm25_raw
        series[(m.station_id, "cor")][m.ts] = m.pm25
    ref = {st.district_id: st for st in stations if st.kind == "official"}
    print(f"{'Датчик':28}{'Район':20}{'MAE сырой':>10}{'MAE корр.':>10}{'MBE сырой':>10}{'MBE корр.':>10}{'R':>7}")
    for st in stations:
        r = ref.get(st.district_id)
        if st.kind != "community" or not r:
            continue
        common = sorted(set(series[(st.id, "raw")]) & set(series[(r.id, "cor")]))
        ref_v = [series[(r.id, "cor")][t] for t in common]
        raw = relative_error([series[(st.id, "raw")][t] for t in common], ref_v)
        cor = relative_error([series[(st.id, "cor")][t] for t in common], ref_v)
        print(f"{st.name:28}{st.district.name:20}{raw['mae']:>10}{cor['mae']:>10}{raw['mbe']:>10}{cor['mbe']:>10}{cor['r']:>7}")


if __name__ == "__main__":
    asyncio.run(main())
