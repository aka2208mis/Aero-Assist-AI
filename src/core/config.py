from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    groq_api_key: str = ""
    serpapi_api_key: str = ""
    groq_model_primary: str = "openai/gpt-oss-120b"
    groq_model_backup: str = "openai/gpt-oss-20b"
    qdrant_mode: str = "local"
    qdrant_path: str = "./qdrant_data"
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    rag_similarity_threshold: float = 0.35
    flight_currency: str = "INR"
    flight_cache_hours: int = 6
    flight_session_daily_limit: int = 3
    flight_hourly_limit: int = 50
    flight_monthly_limit: int = 240
    chat_session_hourly_limit: int = 15
    policy_answer_cache_hours: int = 24
    session_retention_hours: int = 24
    source_stale_days: int = 90
    flight_search_enabled: bool = True
    sample_data_mode: bool = True
    database_path: str = "./aeroassist.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
