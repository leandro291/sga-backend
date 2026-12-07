from datetime import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Documento(Base):
    __tablename__ = "documento"

    matricula_id: Mapped[int] = mapped_column(
        ForeignKey("matricula.id"), primary_key=True
    )
    codigo_verificacion: Mapped[str] = mapped_column(unique=True)
    emitido_en: Mapped[datetime]
