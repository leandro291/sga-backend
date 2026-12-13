from datetime import datetime

from sqlalchemy import CHAR, CheckConstraint, ForeignKey, SmallInteger
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Asistencia(Base):
    __tablename__ = "asistencia"
    __table_args__ = (
        CheckConstraint("estado IN ('A', 'T', 'F', 'J')", name="estado"),
        CheckConstraint("semana BETWEEN 1 AND 16", name="semana_rango"),
    )

    horario_id: Mapped[int] = mapped_column(ForeignKey("horario.id"), primary_key=True)
    semana: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    detalle_id: Mapped[int] = mapped_column(
        ForeignKey("detalle_matricula.id"), primary_key=True
    )
    estado: Mapped[str] = mapped_column(CHAR(1))
    registrada_en: Mapped[datetime]
