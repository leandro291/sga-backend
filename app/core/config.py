from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    database_url: str
    # Orígenes permitidos separados por coma.
    cors_origins: str = "http://localhost:5173"


settings = Settings()  # pyright: ignore[reportCallIssue]  # database_url llega del entorno
