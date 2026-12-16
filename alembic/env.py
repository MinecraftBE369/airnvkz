from logging.config import fileConfig
from alembic import context
import asyncio

from app.config import settings
from app.db.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
config.set_main_option("sqlalchemy.url", settings.database_url)

# Системные схемы — игнорируем
EXCLUDE_SCHEMAS = {
    "auth", "storage", "realtime", "graphql", "graphql_public",
    "extensions", "vault", "net", "pgbouncer",
    "tiger", "tiger_data", "topology",
    "information_schema", "pg_catalog",
}

# Системные таблицы PostGIS в схеме public — игнорируем по имени
EXCLUDE_TABLE_NAMES = {
    "spatial_ref_sys",
    "geography_columns", "geometry_columns",
    "raster_columns", "raster_overviews",
}

def include_object(object, name, type_, reflected, compare_to):
    schema = getattr(object, "schema", None)
    
    # Фильтр по схеме
    if schema in EXCLUDE_SCHEMAS:
        return False
    
    # Фильтр по имени таблицы (для PostGIS в схеме public)
    if type_ == "table" and name in EXCLUDE_TABLE_NAMES:
        return False
    
    # Фильтр индексов на системных таблицах
    if type_ == "index":
        tbl = getattr(object, "table", None)
        if tbl is not None:
            tbl_schema = getattr(tbl, "schema", None)
            tbl_name = getattr(tbl, "name", None)
            if tbl_schema in EXCLUDE_SCHEMAS:
                return False
            if tbl_name in EXCLUDE_TABLE_NAMES:
                return False
    
    return True

def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()

def do_run_migrations(connection):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()

async def run_async_migrations() -> None:
    from sqlalchemy.ext.asyncio import create_async_engine
    engine = create_async_engine(settings.database_url, connect_args={"ssl": "require"})
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()

def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()