from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context
import asyncio
import geoalchemy2  # ← обязательно
from app.config import settings
from app.db.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
config.set_main_option("sqlalchemy.url", settings.database_url)

# Системные таблицы PostGIS — не трогаем
EXCLUDE_TABLES = {
    "spatial_ref_sys", "topology", "layer",
    "geocode_settings", "geocode_settings_default",
    "loader_platform", "loader_variables", "loader_lookuptables",
    "county", "county_lookup", "state", "state_lookup",
    "place", "place_lookup", "cousub", "countysub_lookup",
    "edges", "faces", "featnames", "addr", "addrfeat",
    "zcta5", "zip_lookup", "zip_lookup_all", "zip_lookup_base",
    "zip_state", "zip_state_loc", "tract", "tabblock", "tabblock20",
    "bg", "pagc_gaz", "pagc_lex", "pagc_rules",
    "direction_lookup", "secondary_unit_lookup", "street_type_lookup",
}

def include_object(object, name, type_, reflected, compare_to):
    if type_ == "table" and name in EXCLUDE_TABLES:
        return False
    return True

def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url, target_metadata=target_metadata,
        literal_binds=True, include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()

def do_run_migrations(connection):
    context.configure(
        connection=connection, target_metadata=target_metadata,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()

async def run_async_migrations() -> None:
    from sqlalchemy.ext.asyncio import create_async_engine
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()

def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()