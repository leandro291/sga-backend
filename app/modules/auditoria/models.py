from datetime import datetime
from typing import Any

from sqlalchemy import Identity
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Auditoria(Base):
    __tablename__ = "auditoria"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    # Sin FK; nulo = acción del sistema (p. ej., el cierre automático del acta).
    usuario_id: Mapped[int | None]
    accion: Mapped[str]
    tabla: Mapped[str]
    registro_id: Mapped[int]
    cambios: Mapped[dict[str, Any]] = mapped_column(JSONB)
    ocurrido_en: Mapped[datetime]
