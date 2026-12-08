from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class MaterialSubido(BaseModel):
    """El material recién subido; `url` es la descarga firmada (sin `cloudinary_*`)."""

    id: int
    seccion_id: int
    semana: int | None
    tipo: Literal["silabo", "archivo"]
    titulo: str
    formato: str
    bytes: int
    publicado_en: datetime
    url: str
