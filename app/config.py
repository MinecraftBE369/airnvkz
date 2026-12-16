import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str = ""
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres.wdwhkeetomtjmtzvnahc:air-nvkz66%3F@aws-1-eu-west-1.pooler.supabase.com:5432/postgres"
    )
    data_mode: str = os.getenv("DATA_MODE", "live")
    poll_interval_min: int = 10
    web_base_url: str = os.getenv("WEB_BASE_URL", "http://localhost:8000")
    black_sky_aqi: int = 151
    owm_api_key: str | None = os.getenv("OWM_API_KEY")
    waqi_api_key: str | None = os.getenv("WAQI_API_KEY")

settings = Settings()