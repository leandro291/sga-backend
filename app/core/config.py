from datetime import date
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True)

    database_url: str
    # `produccion` hace que `python -m app.seed` (vacía la BD) se niegue a correr.
    entorno: Literal["desarrollo", "produccion"] = "desarrollo"
    # Orígenes permitidos separados por coma.
    cors_origins: str = "http://localhost:5173"
    # Día que la demo toma como «hoy»; vacío = la fecha real (usa `app.core.fecha.hoy`).
    fecha_demo: date | None = None
    # Clerk: la Secret key solo la usa `app.seed.clerk`; la PEM verifica sin red.
    clerk_secret_key: str | None = None
    clerk_jwt_key: str | None = None
    # Valores aceptados del claim `azp`, separados por coma.
    clerk_authorized_parties: str = "http://localhost:5173"
    # Correos de las cuentas de demo (`app.seed.clerk`); deben terminar en @unac.edu.pe.
    demo_correo_estudiante: str | None = None
    demo_correo_docente: str | None = None
    # Contraseña de las dos cuentas de demo; secreta, solo la usa `app.seed.clerk`.
    demo_password: str | None = None
    # Página del front que verifica un documento; el QR lleva a `{esta}/{código}`.
    verificar_url_base: str = "http://localhost:5173/verificar"
    # Cloudinary: de Console › Settings › API Keys; los usa `app.core.archivos`.
    cloudinary_cloud_name: str | None = None
    cloudinary_api_key: str | None = None
    cloudinary_api_secret: str | None = None
    # Stripe en modo prueba (`app.core.pasarela`): sin ellas no hay pagos en línea.
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    # Página del front a la que Stripe devuelve tras pagar o cancelar.
    pagos_url_retorno: str = "http://localhost:5173/deudas"


settings = Settings()  # pyright: ignore[reportCallIssue]  # database_url llega del entorno
