from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str = ""
    database_url: str = "sqlite+aiosqlite:///./data/air.db"
    data_mode: str = "simulator"  # simulator | live
    poll_interval_min: int = 10
    web_base_url: str = "http://localhost:8000"
    # Порог AQI, с которого считаем режим «Чёрного неба» (НМУ)
    black_sky_aqi: int = 151


settings = Settings()
