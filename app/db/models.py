from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from geoalchemy2 import Geometry

class Base(DeclarativeBase):
    pass

class District(Base):
    __tablename__ = "districts"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    polygon: Mapped[list] = mapped_column(JSON)  # GeoJSON контур района
    description: Mapped[str] = mapped_column(String(256), default="")

    stations: Mapped[list[Station]] = relationship(back_populates="district")

class Station(Base):
    __tablename__ = "stations"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(96))
    district_id: Mapped[int] = mapped_column(ForeignKey("districts.id"))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    geom: Mapped[Geometry] = mapped_column(Geometry('POINT', srid=4326, spatial_index=False))
    kind: Mapped[str] = mapped_column(String(16), default="community")
    external_id: Mapped[str | None] = mapped_column(String(32), nullable=True)

    district: Mapped[District] = relationship(back_populates="stations")

class Measurement(Base):
    __tablename__ = "measurements"
    __table_args__ = (UniqueConstraint("station_id", "ts", name="uq_station_ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    pm25_raw: Mapped[float | None] = mapped_column(Float, nullable=True)
    pm10_raw: Mapped[float | None] = mapped_column(Float, nullable=True)
    pm25: Mapped[float | None] = mapped_column(Float, nullable=True)
    pm10: Mapped[float | None] = mapped_column(Float, nullable=True)
    no2: Mapped[float | None] = mapped_column(Float, nullable=True)
    bap_pdk: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp: Mapped[float | None] = mapped_column(Float, nullable=True)
    humidity: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_speed: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_dir: Mapped[float | None] = mapped_column(Float, nullable=True)
    aqi: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(24), default="simulator")

class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("chat_id", "district_id", name="uq_chat_district"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(Integer, index=True)
    district_id: Mapped[int] = mapped_column(ForeignKey("districts.id"))
    threshold: Mapped[int] = mapped_column(Integer, default=151)
    last_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_level: Mapped[int] = mapped_column(Integer, default=0)

class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    channel: Mapped[str] = mapped_column(String(16), default="bot")
    text: Mapped[str] = mapped_column(String(2000))

class CitizenReport(Base):
    """Жалобы от горожан (Гражданский контроль)."""
    __tablename__ = "citizen_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    geom: Mapped[Geometry] = mapped_column(
        Geometry('POINT', srid=4326, spatial_index=False), nullable=False
    )
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="new")  # new/reviewed/dismissed
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )

class EcoRoutePoint(Base):
    """Точки эко-маршрута (промежуточные waypoints)."""
    __tablename__ = "eco_route_points"

    id: Mapped[int] = mapped_column(primary_key=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    geom: Mapped[Geometry] = mapped_column(
        Geometry('POINT', srid=4326, spatial_index=False), nullable=False
    )
    aqi: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )