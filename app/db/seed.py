"""Начальные данные: районы Новокузнецка и станции.

ВАЖНО: координаты центров и контуры районов приблизительные (эллипсы вокруг центра).
Для точных границ подставьте GeoJSON из OSM (relation «Новокузнецк», admin_level=9)
в таблицу districts.polygon.
"""
import math

from geoalchemy2.elements import WKTElement
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import District, Station

# slug, имя, lat, lon, ry(°lat), rx(°lon), описание
DISTRICTS = [
    ("central", "Центральный", 53.755, 87.115, 0.025, 0.040,
     "Левый берег, пр. Курако. Высокий трафик, пики NO2."),
    ("zavodskoy", "Заводской", 53.815, 87.135, 0.030, 0.045,
     "Район Запсибметкомбината. Промышленные взвешенные частицы."),
    ("kuznetsky", "Кузнецкий", 53.780, 87.195, 0.025, 0.040,
     "Промплощадка НЛМК, близость к металлургическим узлам."),
    ("kuibyshevsky", "Куйбышевский", 53.715, 87.285, 0.030, 0.050,
     "Дальнее Куйбышево, Листвяги. Дым частного сектора."),
    ("ordzhonikidzevsky", "Орджоникидзевский", 53.860, 87.230, 0.030, 0.050,
     "Байдаевка, Абашево. Влияние угольных предприятий."),
    ("novoilyinsky", "Новоильинский", 53.710, 87.075, 0.025, 0.040,
     "Спальный район, относительно чистый."),
]

# code, имя, district slug, lat, lon, kind
STATIONS = [
    ("PNZ-1", "Пост ПНЗ-1 (Росгидромет)", "central", 53.757, 87.122, "official"),
    ("C-KURAKO", "Пр. Курако", "central", 53.750, 87.105, "community"),
    ("PNZ-11", "Пост ПНЗ-11 (Росгидромет)", "zavodskoy", 53.815, 87.135, "official"),
    ("C-ZAPSIB", "У Запсибметкомбината", "zavodskoy", 53.828, 87.150, "community"),
    ("PNZ-4", "Пост ПНЗ-4 (Росгидромет)", "kuznetsky", 53.775, 87.185, "official"),
    ("C-NLMK", "Промплощадка НЛМК", "kuznetsky", 53.790, 87.205, "community"),
    ("C-LISTV", "Листвяги", "kuibyshevsky", 53.700, 87.300, "community"),
    ("C-DKUIB", "Дальнее Куйбышево", "kuibyshevsky", 53.725, 87.270, "community"),
    ("C-BAYD", "Байдаевка", "ordzhonikidzevsky", 53.875, 87.210, "community"),
    ("C-ABASH", "Абашево", "ordzhonikidzevsky", 53.845, 87.255, "community"),
    ("C-NOVOIL1", "Новоильинский, кварталы", "novoilyinsky", 53.715, 87.065, "community"),
    ("C-NOVOIL2", "Новоильинский, юг", "novoilyinsky", 53.700, 87.090, "community"),
]


def ellipse(lat: float, lon: float, ry: float, rx: float, n: int = 20) -> list[list[float]]:
    return [
        [round(lat + ry * math.sin(2 * math.pi * i / n), 5),
         round(lon + rx * math.cos(2 * math.pi * i / n), 5)]
        for i in range(n)
    ]


async def seed(session: AsyncSession) -> None:
    if (await session.execute(select(District.id).limit(1))).first():
        return
    by_slug: dict[str, District] = {}
    for slug, name, lat, lon, ry, rx, desc in DISTRICTS:
        d = District(slug=slug, name=name, lat=lat, lon=lon,
                     polygon=ellipse(lat, lon, ry, rx), description=desc)
        session.add(d)
        by_slug[slug] = d
    await session.flush()
    for code, name, slug, lat, lon, kind in STATIONS:
        session.add(
            Station(
                code=code,
                name=name,
                district_id=by_slug[slug].id,
                lat=lat,
                lon=lon,
                geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
                kind=kind,
            )
        )
    await session.commit()