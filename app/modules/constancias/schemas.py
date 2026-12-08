from datetime import datetime

from pydantic import BaseModel


class Verificacion(BaseModel):
    """Lo único que ve quien escanea el QR: de quién es y cuándo se emitió."""

    titular: str
    emitido_en: datetime
