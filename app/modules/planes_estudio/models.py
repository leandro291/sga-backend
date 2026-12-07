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


class PlanEstudios(Base):
    __tablename__ = "plan_estudios"
    __table_args__ = (
        CheckConstraint("estado IN ('vigente', 'cerrado')", name="estado"),
        CheckConstraint(
            "vigente_desde ~ '^[0-9]{4}[AB]$'", name="vigente_desde_formato"
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    carrera_id: Mapped[int] = mapped_column(ForeignKey("carrera.id"))
    nombre: Mapped[str]
    resolucion: Mapped[str] = mapped_column(unique=True)
    vigente_desde: Mapped[str] = mapped_column(CHAR(5))
    estado: Mapped[str]
    creditos_electivos: Mapped[int] = mapped_column(SmallInteger)


class Curso(Base):
    __tablename__ = "curso"
    __table_args__ = (
        UniqueConstraint("plan_id", "codigo"),
        CheckConstraint("condicion IN ('obligatorio', 'electivo')", name="condicion"),
        CheckConstraint("ciclo >= 1", name="ciclo_positivo"),
        CheckConstraint("creditos > 0", name="creditos_positivos"),
        CheckConstraint(
            "horas_teoria >= 0 AND horas_practica >= 0 AND horas_laboratorio >= 0",
            name="horas_no_negativas",
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plan_estudios.id"))
    codigo: Mapped[str]
    nombre: Mapped[str]
    ciclo: Mapped[int] = mapped_column(SmallInteger)
    creditos: Mapped[int] = mapped_column(SmallInteger)
    condicion: Mapped[str]
    horas_teoria: Mapped[int] = mapped_column(SmallInteger)
    horas_practica: Mapped[int] = mapped_column(SmallInteger)
    horas_laboratorio: Mapped[int] = mapped_column(SmallInteger)


class Prerrequisito(Base):
    __tablename__ = "prerrequisito"
    __table_args__ = (
        CheckConstraint("tipo IN ('prerrequisito', 'correquisito')", name="tipo"),
        CheckConstraint("curso_id <> requisito_id", name="no_a_si_mismo"),
    )

    curso_id: Mapped[int] = mapped_column(ForeignKey("curso.id"), primary_key=True)
    requisito_id: Mapped[int] = mapped_column(ForeignKey("curso.id"), primary_key=True)
    tipo: Mapped[str]


class Equivalencia(Base):
    __tablename__ = "equivalencia"
    __table_args__ = (
        CheckConstraint("tipo IN ('directa', 'contenido')", name="tipo"),
        CheckConstraint("curso_id <> equivalente_id", name="no_a_si_mismo"),
    )

    curso_id: Mapped[int] = mapped_column(ForeignKey("curso.id"), primary_key=True)
    equivalente_id: Mapped[int] = mapped_column(
        ForeignKey("curso.id"), primary_key=True
    )
    tipo: Mapped[str]
