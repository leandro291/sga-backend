"""Personas, docentes y estudiantes (tarea 4). Nadie es las dos cosas (regla 9)."""

import random
import unicodedata
from dataclasses import dataclass
from typing import NamedTuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identidad.models import Docente, Persona
from app.modules.matricula.models import Estudiante
from app.seed import datos
from app.seed.estructura import Estructura


@dataclass
class Alumno:
    persona_id: int
    codigo: str
    cohorte: str  # periodo de ingreso
    plan: int  # año del plan
    bloque: int  # grupo de 22 de su cohorte: comparten secciones
    # Notas del lienzo en ISEE504 02S: (U1 a U3, U4 o None).
    fijo: tuple[tuple[int, int, int], int | None] | None = None


@dataclass
class Personas:
    # «Dr. Jorge Villanueva» → persona.id, en el orden de creación.
    docentes: dict[str, int]
    alumnos: list[Alumno]


def _correo(nombres: str, paterno: str, usados: set[str]) -> str:
    base = unicodedata.normalize("NFD", nombres[0] + paterno)
    base = "".join(c for c in base if c.isalpha() and ord(c) < 128).lower()
    correo, n = base, 1
    while f"{correo}@unac.edu.pe" in usados:
        n += 1
        correo = f"{base}{n}"
    usados.add(f"{correo}@unac.edu.pe")
    return f"{correo}@unac.edu.pe"


class _Fila(NamedTuple):
    cohorte: str
    codigo: str
    nombres: str
    paterno: str
    materno: str
    fijo: tuple[tuple[int, int, int], int | None] | None


def _filas(rng: random.Random) -> list[_Fila]:
    """Los 90 estudiantes en orden: por cohorte, primero los alumnos del lienzo."""
    del_lienzo = {a[0]: a for a in datos.ALUMNOS_ISEE504_02S}
    codigos = set(del_lienzo)
    filas: list[_Fila] = []
    for cohorte, cantidad, _, prefijo, primero in datos.COHORTES:
        if cohorte == datos.PERIODOS[0][0]:  # los del lienzo ingresaron en 2024B
            filas += [
                _Fila(cohorte, a[0], a[3], a[1], a[2], (a[4], a[5]))
                for a in del_lienzo.values()
            ]
        numero = primero
        while sum(f.cohorte == cohorte for f in filas) < cantidad:
            codigo = f"{prefijo}15210{numero:03d}"
            numero += 1
            if codigo in codigos:
                continue
            codigos.add(codigo)
            nombres = rng.choice(datos.NOMBRES)
            if rng.random() < 0.3:
                nombres += " " + rng.choice(datos.NOMBRES)
            paterno, materno = rng.choice(datos.APELLIDOS), rng.choice(datos.APELLIDOS)
            filas.append(_Fila(cohorte, codigo, nombres, paterno, materno, None))
    return filas


async def cargar(
    session: AsyncSession, est: Estructura, rng: random.Random
) -> Personas:
    usados: set[str] = set()
    docentes = [*datos.DOCENTES]
    for _ in range(datos.DOCENTES_GENERADOS):
        docentes.append(
            (
                rng.choice(datos.GRADOS),
                rng.choice(datos.NOMBRES),
                rng.choice(datos.APELLIDOS),
                rng.choice(datos.APELLIDOS),
            )
        )
    filas = _filas(rng)

    p_docentes = [
        Persona(
            nombres=nombres,
            apellido_paterno=paterno,
            apellido_materno=materno,
            correo=_correo(nombres, paterno, usados),
        )
        for _, nombres, paterno, materno in docentes
    ]
    p_alumnos = [
        Persona(
            nombres=f.nombres,
            apellido_paterno=f.paterno,
            apellido_materno=f.materno,
            correo=_correo(f.nombres, f.paterno, usados),
        )
        for f in filas
    ]
    session.add_all([*p_docentes, *p_alumnos])
    await session.flush()

    session.add_all(
        Docente(persona_id=p.id, grado=d[0], departamento_id=est.departamento_id)
        for d, p in zip(docentes, p_docentes, strict=True)
    )
    plan_de = {c[0]: c[2] for c in datos.COHORTES}
    alumnos: list[Alumno] = []
    puesto: dict[str, int] = {}
    for f, p in zip(filas, p_alumnos, strict=True):
        orden = puesto[f.cohorte] = puesto.get(f.cohorte, -1) + 1
        alumnos.append(
            Alumno(
                p.id,
                f.codigo,
                f.cohorte,
                plan_de[f.cohorte],
                orden // datos.CUPO,
                f.fijo,
            )
        )
    session.add_all(
        Estudiante(
            persona_id=a.persona_id,
            codigo=a.codigo,
            plan_id=est.planes[a.plan],
            sede_id=est.sede_id,
            periodo_ingreso_id=est.periodos[a.cohorte].id,
            deuda_pendiente=a.codigo == datos.ALEJANDRA or i % datos.DEUDA_CADA == 3,
        )
        for i, a in enumerate(alumnos)
    )
    await session.flush()
    return Personas(
        {
            f"{d[0]} {d[1]} {d[2]}": p.id
            for d, p in zip(docentes, p_docentes, strict=True)
        },
        alumnos,
    )
