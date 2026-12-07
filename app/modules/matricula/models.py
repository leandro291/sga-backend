from datetime import datetime

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    ForeignKey,
    Identity,
    SmallInteger,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Estudiante(Base):
    __tablename__ = "estudiante"
    __table_args__ = (CheckConstraint("codigo ~ '^[0-9]{10}$'", name="codigo_formato"),)

    persona_id: Mapped[int] = mapped_column(ForeignKey("persona.id"), primary_key=True)
    codigo: Mapped[str] = mapped_column(CHAR(10), unique=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plan_estudios.id"))
    sede_id: Mapped[int] = mapped_column(ForeignKey("sede.id"))
    periodo_ingreso_id: Mapped[int] = mapped_column(ForeignKey("periodo.id"))
    # Dato fijo del seed; en la fase futura se deriva de deuda y pago.
    deuda_pendiente: Mapped[bool]


class Matricula(Base):
    __tablename__ = "matricula"
    __table_args__ = (
        UniqueConstraint("estudiante_id", "periodo_id"),
        CheckConstraint("estado IN ('borrador', 'completado')", name="estado"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    numero: Mapped[str] = mapped_column(unique=True)
    estudiante_id: Mapped[int] = mapped_column(ForeignKey("estudiante.persona_id"))
    periodo_id: Mapped[int] = mapped_column(ForeignKey("periodo.id"))
    estado: Mapped[str]
    ciclo: Mapped[int] = mapped_column(SmallInteger)
    completada_en: Mapped[datetime | None]


class DetalleMatricula(Base):
    __tablename__ = "detalle_matricula"
    __table_args__ = (UniqueConstraint("matricula_id", "seccion_id"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    matricula_id: Mapped[int] = mapped_column(ForeignKey("matricula.id"))
    seccion_id: Mapped[int] = mapped_column(ForeignKey("seccion.id"))


class DetalleMatriculaGrupo(Base):
    __tablename__ = "detalle_matricula_grupo"

    detalle_id: Mapped[int] = mapped_column(
        ForeignKey("detalle_matricula.id"), primary_key=True
    )
    grupo_id: Mapped[int] = mapped_column(ForeignKey("grupo.id"), primary_key=True)
