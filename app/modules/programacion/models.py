from datetime import date, datetime, time

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Periodo(Base):
    __tablename__ = "periodo"
    __table_args__ = (
        CheckConstraint("codigo ~ '^[0-9]{4}[AB]$'", name="codigo_formato"),
        CheckConstraint("fin > inicio", name="fechas"),
        CheckConstraint("max_creditos > 0", name="max_creditos_positivo"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    codigo: Mapped[str] = mapped_column(CHAR(5), unique=True)
    inicio: Mapped[date]
    fin: Mapped[date]
    max_creditos: Mapped[int] = mapped_column(SmallInteger)


class EventoCalendario(Base):
    __tablename__ = "evento_calendario"
    __table_args__ = (
        UniqueConstraint("periodo_id", "unidad_numero"),
        CheckConstraint(
            "tipo IN ('matricula', 'clases', 'evaluaciones', 'fin_unidad')", name="tipo"
        ),
        CheckConstraint("fin >= inicio", name="fechas"),
        # La fecha límite de cada unidad (regla 11); el fin_unidad 4 cierra el acta.
        CheckConstraint(
            "(tipo = 'fin_unidad') = (unidad_numero IS NOT NULL)",
            name="unidad_numero_solo_fin_unidad",
        ),
        CheckConstraint("unidad_numero BETWEEN 1 AND 4", name="unidad_numero_rango"),
        CheckConstraint(
            "tipo <> 'fin_unidad' OR inicio = fin", name="fin_unidad_un_dia"
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    periodo_id: Mapped[int] = mapped_column(ForeignKey("periodo.id"))
    tipo: Mapped[str]
    nombre: Mapped[str]
    inicio: Mapped[date]
    fin: Mapped[date]
    unidad_numero: Mapped[int | None] = mapped_column(SmallInteger)


class Seccion(Base):
    __tablename__ = "seccion"
    __table_args__ = (
        UniqueConstraint("periodo_id", "curso_id", "codigo"),
        CheckConstraint("cupo > 0", name="cupo_positivo"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    periodo_id: Mapped[int] = mapped_column(ForeignKey("periodo.id"))
    curso_id: Mapped[int] = mapped_column(ForeignKey("curso.id"))
    codigo: Mapped[str]
    docente_id: Mapped[int] = mapped_column(ForeignKey("docente.persona_id"))
    cupo: Mapped[int] = mapped_column(SmallInteger)
    enlace_clase: Mapped[str | None]


class Grupo(Base):
    __tablename__ = "grupo"
    __table_args__ = (
        UniqueConstraint("seccion_id", "codigo"),
        CheckConstraint("cupo > 0", name="cupo_positivo"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    seccion_id: Mapped[int] = mapped_column(ForeignKey("seccion.id"))
    codigo: Mapped[str]
    cupo: Mapped[int] = mapped_column(SmallInteger)


class Horario(Base):
    __tablename__ = "horario"
    __table_args__ = (
        # De una sección o de un grupo, nunca de los dos (3FN).
        CheckConstraint(
            "num_nonnulls(seccion_id, grupo_id) = 1", name="seccion_o_grupo"
        ),
        CheckConstraint("tipo IN ('T', 'P', 'L')", name="tipo"),
        CheckConstraint("dia BETWEEN 1 AND 7", name="dia_rango"),
        CheckConstraint("hora_fin > hora_inicio", name="horas"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    seccion_id: Mapped[int | None] = mapped_column(ForeignKey("seccion.id"))
    grupo_id: Mapped[int | None] = mapped_column(ForeignKey("grupo.id"))
    tipo: Mapped[str] = mapped_column(CHAR(1))
    dia: Mapped[int] = mapped_column(SmallInteger)
    hora_inicio: Mapped[time]
    hora_fin: Mapped[time]
    aula_id: Mapped[int] = mapped_column(ForeignKey("aula.id"))


class TemaSemana(Base):
    __tablename__ = "tema_semana"
    __table_args__ = (CheckConstraint("semana BETWEEN 1 AND 16", name="semana_rango"),)

    seccion_id: Mapped[int] = mapped_column(ForeignKey("seccion.id"), primary_key=True)
    semana: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    tema: Mapped[str]


class Material(Base):
    __tablename__ = "material"
    __table_args__ = (
        UniqueConstraint("seccion_id", "semana", "titulo"),
        # Un sílabo por sección.
        Index(
            "ix_material_silabo_unico",
            "seccion_id",
            unique=True,
            postgresql_where=text("tipo = 'silabo'"),
        ),
        CheckConstraint(
            "tipo IN ('silabo', 'archivo', 'enlace', 'grabacion')", name="tipo"
        ),
        CheckConstraint(
            "cloudinary_resource_type IN ('image', 'video', 'raw')",
            name="cloudinary_resource_type",
        ),
        CheckConstraint("bytes <= 52428800", name="bytes_max_50_mb"),
        CheckConstraint("semana BETWEEN 1 AND 16", name="semana_rango"),
        CheckConstraint(
            "(semana IS NULL) = (tipo = 'silabo')", name="semana_salvo_silabo"
        ),
        CheckConstraint(
            "tipo NOT IN ('enlace', 'grabacion') OR (url IS NOT NULL AND num_nonnulls("
            "cloudinary_asset_id, cloudinary_public_id, cloudinary_resource_type, "
            "cloudinary_version, formato, bytes) = 0)",
            name="enlace_sin_archivo",
        ),
        # formato puede faltar en archivos raw.
        CheckConstraint(
            "tipo NOT IN ('silabo', 'archivo') OR (url IS NULL AND num_nulls("
            "cloudinary_asset_id, cloudinary_public_id, cloudinary_resource_type, "
            "cloudinary_version, bytes) = 0)",
            name="archivo_en_cloudinary",
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    seccion_id: Mapped[int] = mapped_column(ForeignKey("seccion.id"))
    semana: Mapped[int | None] = mapped_column(SmallInteger)
    tipo: Mapped[str]
    titulo: Mapped[str] = mapped_column(String(120))
    url: Mapped[str | None]
    cloudinary_asset_id: Mapped[str | None] = mapped_column(unique=True)
    cloudinary_public_id: Mapped[str | None]
    cloudinary_resource_type: Mapped[str | None]
    cloudinary_version: Mapped[int | None]
    formato: Mapped[str | None]
    bytes: Mapped[int | None] = mapped_column(Integer)
    publicado_en: Mapped[datetime | None]
