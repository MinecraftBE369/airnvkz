from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str = ""
    database_url: str = "postgresql+asyncpg://nvkz_user:nvkz_password@localhost:5432/clean_nvkz"
    data_mode: str = "simulator"
    poll_interval_min: int = 10
    web_base_url: str = "http://localhost:8000"
    black_sky_aqi: int = 151

    # API ключи (опциональные)
    owm_api_key: str | None = None
    waqi_api_key: str | None = None

settings = Settings()