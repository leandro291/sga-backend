from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Numeric,
    SmallInteger,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Unidad(Base):
    __tablename__ = "unidad"
    # Regla 11: 4 unidades de 4 semanas.
    __table_args__ = (CheckConstraint("numero BETWEEN 1 AND 4", name="numero_rango"),)

    seccion_id: Mapped[int] = mapped_column(ForeignKey("seccion.id"), primary_key=True)
    numero: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    nombre: Mapped[str]


class Evaluacion(Base):
    __tablename__ = "evaluacion"
    __table_args__ = (
        UniqueConstraint("seccion_id", "codigo"),
        ForeignKeyConstraint(
            ["seccion_id", "unidad_numero"],
            ["unidad.seccion_id", "unidad.numero"],
            name="fk_evaluacion_unidad",
        ),
        CheckConstraint("peso BETWEEN 1 AND 100", name="peso_rango"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    seccion_id: Mapped[int] = mapped_column(ForeignKey("seccion.id"))
    codigo: Mapped[str]
    nombre: Mapped[str]
    peso: Mapped[int] = mapped_column(SmallInteger)
    unidad_numero: Mapped[int] = mapped_column(SmallInteger)
    # Solo la escribe el docente al publicar; nula = no publicada.
    publicada_en: Mapped[datetime | None]


class Calificacion(Base):
    __tablename__ = "calificacion"
    __table_args__ = (CheckConstraint("nota BETWEEN 0 AND 20", name="nota_rango"),)

    evaluacion_id: Mapped[int] = mapped_column(
        ForeignKey("evaluacion.id"), primary_key=True
    )
    detalle_id: Mapped[int] = mapped_column(
        ForeignKey("detalle_matricula.id"), primary_key=True
    )
    nota: Mapped[Decimal] = mapped_column(Numeric(4, 2))


class Acta(Base):
    __tablename__ = "acta"

    seccion_id: Mapped[int] = mapped_column(ForeignKey("seccion.id"), primary_key=True)
    cerrada_en: Mapped[datetime]
    # Nulo = cierre automático al vencer la Unidad 4.
    cerrada_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
