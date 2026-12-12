"""Начальные данные: районы Новокузнецка и станции.

Полигоны районов — приближённые контуры на основе реальных границ.
Для точных данных используйте Overpass API (relation admin_level=9).
"""
from geoalchemy2.elements import WKTElement
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import District, Station

# slug, имя, lat, lon, polygon (список [lat, lon]), описание
DISTRICTS = [
    (
        "central", "Центральный", 53.755, 87.115,
        [
            [53.780, 87.080], [53.785, 87.100], [53.785, 87.120], [53.780, 87.140],
            [53.770, 87.150], [53.760, 87.155], [53.745, 87.150], [53.730, 87.140],
            [53.725, 87.120], [53.725, 87.100], [53.730, 87.085], [53.745, 87.075],
            [53.760, 87.070], [53.770, 87.075],
        ],
        "Левый берег, пр. Курако. Высокий трафик, пики NO2.",
    ),
    (
        "zavodskoy", "Заводской", 53.815, 87.135,
        [
            [53.850, 87.100], [53.855, 87.120], [53.855, 87.140], [53.850, 87.160],
            [53.840, 87.170], [53.825, 87.175], [53.810, 87.170], [53.795, 87.160],
            [53.790, 87.140], [53.790, 87.120], [53.795, 87.105], [53.810, 87.095],
            [53.825, 87.090], [53.840, 87.095],
        ],
        "Район Запсибметкомбината. Промышленные взвешенные частицы.",
    ),
    (
        "kuznetsky", "Кузнецкий", 53.780, 87.195,
        [
            [53.810, 87.160], [53.815, 87.180], [53.815, 87.200], [53.810, 87.220],
            [53.800, 87.230], [53.785, 87.235], [53.770, 87.230], [53.755, 87.220],
            [53.750, 87.200], [53.750, 87.180], [53.755, 87.165], [53.770, 87.155],
            [53.785, 87.150], [53.800, 87.155],
        ],
        "Промплощадка НЛМК, близость к металлургическим узлам.",
    ),
    (
        "kuibyshevsky", "Куйбышевский", 53.715, 87.285,
        [
            [53.745, 87.240], [53.750, 87.260], [53.750, 87.280], [53.745, 87.300],
            [53.735, 87.315], [53.720, 87.320], [53.705, 87.315], [53.690, 87.300],
            [53.685, 87.280], [53.685, 87.260], [53.690, 87.245], [53.705, 87.235],
            [53.720, 87.230], [53.735, 87.235],
        ],
        "Дальнее Куйбышево, Листвяги. Дым частного сектора.",
    ),
    (
        "ordzhonikidzevsky", "Орджоникидзевский", 53.860, 87.230,
        [
            [53.890, 87.190], [53.895, 87.210], [53.895, 87.230], [53.890, 87.250],
            [53.880, 87.265], [53.865, 87.270], [53.850, 87.265], [53.835, 87.250],
            [53.830, 87.230], [53.830, 87.210], [53.835, 87.195], [53.850, 87.185],
            [53.865, 87.180], [53.880, 87.185],
        ],
        "Байдаевка, Абашево. Влияние угольных предприятий.",
    ),
    (
        "novoilyinsky", "Новоильинский", 53.710, 87.075,
        [
            [53.740, 87.040], [53.745, 87.060], [53.745, 87.080], [53.740, 87.100],
            [53.730, 87.110], [53.715, 87.115], [53.700, 87.110], [53.685, 87.100],
            [53.680, 87.080], [53.680, 87.060], [53.685, 87.045], [53.700, 87.035],
            [53.715, 87.030], [53.730, 87.035],
        ],
        "Спальный район, относительно чистый.",
    ),
]

# code, имя, district slug, lat, lon, kind
STATIONS = [
    ("PNZ-1", "Пост ПНЗ-1 (Росгидромет)", "central", 53.757, 87.122, "official", None),
    ("C-KURAKO", "Пр. Курако", "central", 53.750, 87.105, "community", None),
    ("PNZ-11", "Пост ПНЗ-11 (Росгидромет)", "zavodskoy", 53.815, 87.135, "official", None),
    ("C-ZAPSIB", "У Запсибметкомбината", "zavodskoy", 53.828, 87.150, "community", None),
    ("PNZ-4", "Пост ПНЗ-4 (Росгидромет)", "kuznetsky", 53.775, 87.185, "official", None),
    ("C-NLMK", "Промплощадка НЛМК", "kuznetsky", 53.790, 87.205, "community", None),
    ("C-LISTV", "Листвяги", "kuibyshevsky", 53.700, 87.300, "community", None),
    ("C-DKUIB", "Дальнее Куйбышево", "kuibyshevsky", 53.725, 87.270, "community", None),
    ("C-BAYD", "Байдаевка", "ordzhonikidzevsky", 53.875, 87.210, "community", None),
    ("C-ABASH", "Абашево", "ordzhonikidzevsky", 53.845, 87.255, "community", None),
    ("C-NOVOIL1", "Новоильинский, кварталы", "novoilyinsky", 53.715, 87.065, "community", None),
    ("C-NOVOIL2", "Новоильинский, юг", "novoilyinsky", 53.700, 87.090, "community", None),
    # РЕАЛЬНЫЙ ДАТЧИК Sensor.Community
    ("SC-85847", "Sensor.Community #85847 (Центральный)", "central", 53.75177, 87.14294, "community", "85847"),
]

async def seed(session: AsyncSession) -> None:
    if (await session.execute(select(District.id).limit(1))).first():
        return
    
    by_slug: dict[str, District] = {}
    for slug, name, lat, lon, polygon, desc in DISTRICTS:
        d = District(slug=slug, name=name, lat=lat, lon=lon,
                     polygon=polygon, description=desc)
        session.add(d)
        by_slug[slug] = d
    await session.flush()
    
    # Обновлённый цикл: теперь принимает 6 или 7 значений
    for station_data in STATIONS:
        if len(station_data) == 7:
            code, name, slug, lat, lon, kind, external_id = station_data
        else:
            code, name, slug, lat, lon, kind = station_data
            external_id = None
        
        session.add(
            Station(
                code=code,
                name=name,
                district_id=by_slug[slug].id,
                lat=lat,
                lon=lon,
                geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
                kind=kind,
                external_id=external_id
            )
        )
    await session.commit()