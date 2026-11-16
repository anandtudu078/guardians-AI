from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Guardians"
    VERSION: str = "1.0.0-MVP"
    API_V1_STR: str = "/v1"

    # Database URL for Supabase PostgreSQL (will be loaded from .env)
    DATABASE_URL: str

    # Security / API Key for agents connecting to our gateway
    GATEWAY_API_KEY: str

    # Reject agent intercept calls that do not present a valid gkey token
    REQUIRE_API_KEY: bool = False

    # Comma-separated browser origins allowed to call the gateway
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Log every SQL statement; useful locally, noisy (and leaks payloads) in production
    SQL_ECHO: bool = False

    # Pydantic configuration to read from a local .env file
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


# Instantiate settings to be imported across the app
settings = Settings()