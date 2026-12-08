from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class District(Base):
    __tablename__ = "districts"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    # Контур района: список [lat, lon]; приблизительный, заменяется GeoJSON из OSM
    polygon: Mapped[list] = mapped_column(JSON)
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
    # official — пост Росгидромета (эталон); community — общественный лазерный датчик
    kind: Mapped[str] = mapped_column(String(16), default="community")
    # id датчика во внешнем источнике (для live-режима)
    external_id: Mapped[str | None] = mapped_column(String(32), nullable=True)

    district: Mapped[District] = relationship(back_populates="stations")


class Measurement(Base):
    __tablename__ = "measurements"
    __table_args__ = (UniqueConstraint("station_id", "ts", name="uq_station_ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)  # UTC, naive
    pm25_raw: Mapped[float | None] = mapped_column(Float, nullable=True)
    pm10_raw: Mapped[float | None] = mapped_column(Float, nullable=True)
    pm25: Mapped[float | None] = mapped_column(Float, nullable=True)  # после коррекции
    pm10: Mapped[float | None] = mapped_column(Float, nullable=True)
    no2: Mapped[float | None] = mapped_column(Float, nullable=True)  # мкг/м3
    bap_pdk: Mapped[float | None] = mapped_column(Float, nullable=True)  # бензпирен, доли ПДК
    temp: Mapped[float | None] = mapped_column(Float, nullable=True)
    humidity: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_speed: Mapped[float | None] = mapped_column(Float, nullable=True)  # м/с
    wind_dir: Mapped[float | None] = mapped_column(Float, nullable=True)  # градусы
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
