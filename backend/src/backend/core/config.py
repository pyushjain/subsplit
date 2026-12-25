from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Backend API"
    api_prefix: str = "/api"
    cors_origins: list[str] = ["http://localhost:3000"]
    sarvam_api_key: str = ""
    supabase_url: str = ""
    supabase_service_key: str = ""
    vault_master_key: str = ""
    public_api_url: str = "http://localhost:8000"
    mcp_local_bridge: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
