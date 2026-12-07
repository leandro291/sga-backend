from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True)

    database_url: str
    # Orígenes permitidos separados por coma.
    cors_origins: str = "http://localhost:5173"
    # Día que la demo toma como «hoy»; vacío = la fecha real (usa `app.core.fecha.hoy`).
    fecha_demo: date | None = None


settings = Settings()  # pyright: ignore[reportCallIssue]  # database_url llega del entorno
