from sqlalchemy import CheckConstraint, ForeignKey, Identity, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Organizacion(Base):
    __tablename__ = "organizacion"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('universidad', 'facultad', 'escuela', 'departamento')",
            name="tipo",
        ),
        # La raíz es la universidad: la única sin padre.
        CheckConstraint(
            "(padre_id IS NULL) = (tipo = 'universidad')", name="padre_solo_en_raiz"
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    padre_id: Mapped[int | None] = mapped_column(ForeignKey("organizacion.id"))
    nombre: Mapped[str]
    tipo: Mapped[str]


class Carrera(Base):
    __tablename__ = "carrera"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    escuela_id: Mapped[int] = mapped_column(ForeignKey("organizacion.id"))
    nombre: Mapped[str]


class Sede(Base):
    __tablename__ = "sede"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    nombre: Mapped[str] = mapped_column(unique=True)


class Aula(Base):
    __tablename__ = "aula"
    __table_args__ = (UniqueConstraint("sede_id", "nombre"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    sede_id: Mapped[int] = mapped_column(ForeignKey("sede.id"))
    nombre: Mapped[str]
