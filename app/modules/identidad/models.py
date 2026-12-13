from sqlalchemy import ForeignKey, Identity
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Persona(Base):
    __tablename__ = "persona"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    nombres: Mapped[str]
    apellido_paterno: Mapped[str]
    apellido_materno: Mapped[str]
    correo: Mapped[str] = mapped_column(unique=True)
    # Se crea la primera vez que pulsa «Pagar».
    stripe_customer_id: Mapped[str | None] = mapped_column(unique=True)


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    persona_id: Mapped[int] = mapped_column(ForeignKey("persona.id"), unique=True)
    clerk_user_id: Mapped[str] = mapped_column(unique=True)


class Rol(Base):
    __tablename__ = "rol"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    nombre: Mapped[str] = mapped_column(unique=True)


class UsuarioRol(Base):
    __tablename__ = "usuario_rol"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    rol_id: Mapped[int] = mapped_column(ForeignKey("rol.id"), primary_key=True)
    # Un rol global usa la organización raíz: la PK queda sin nulos.
    organizacion_id: Mapped[int] = mapped_column(
        ForeignKey("organizacion.id"), primary_key=True
    )


class Docente(Base):
    __tablename__ = "docente"

    persona_id: Mapped[int] = mapped_column(ForeignKey("persona.id"), primary_key=True)
    grado: Mapped[str]
    departamento_id: Mapped[int] = mapped_column(ForeignKey("organizacion.id"))
