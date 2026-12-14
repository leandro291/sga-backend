"""Seed de producción: `uv run python -m app.seed.produccion --inicio AAAA-MM-DD`.

No vacía nada (se niega si la base tiene datos). Deja la estructura, un periodo en curso
que empieza en `--inicio` (un lunes), 4 docentes, 7 secciones del ciclo 1 del plan 2026
y 70 estudiantes ficticios (10 distintos por sección, cada uno en una sola). Sin notas,
asistencia, actas ni deudas. Los estudiantes reales llegan después con `app.seed.reales`
(sus matrículas caben en el cupo de 22: 10 ficticios + hasta 12 reales por sección).
Con `--docentes` crea además la cuenta de Clerk de cada docente (`app.seed.clerk`).
"""

import argparse
import asyncio
import random
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import Base, engine, session_factory
from app.core.fecha import LIMA, hoy
from app.modules.evaluacion.models import Evaluacion, Unidad
from app.modules.identidad.models import Docente, Persona
from app.modules.matricula.models import (
    DetalleMatricula,
    DetalleMatriculaGrupo,
    Estudiante,
    Matricula,
)
from app.modules.pagos.models import ConceptoPago
from app.modules.programacion.models import Periodo
from app.seed import clerk, datos, estructura
from app.seed.estructura import Estructura
from app.seed.personas import _correo
from app.seed.programacion import (
    SeccionSeed,
    _asignar,
    _Ocupacion,
    _piezas_del_curso,
    _Plan,
    insertar,
)

ANIO_PLAN = 2026
DOCENTES = 4
FICTICIOS = 70
POR_SECCION = 10  # ficticios por sección
# Códigos `AA15210NNN`: los ficticios desde el 101 y los reales desde el 201.
PREFIJO_CODIGO = "2615210"
PRIMER_FICTICIO, PRIMER_REAL = 101, 201
CODIGOS_FICTICIOS = tuple(
    f"{PREFIJO_CODIGO}{PRIMER_FICTICIO + i}" for i in range(FICTICIOS)
)
Elecciones = dict[int, list[int]]  # sección → sus grupos


def codigo_periodo(inicio: date) -> str:
    """`2026B` para un inicio en el segundo semestre del año; `2026A` si no."""
    return f"{inicio.year}{'A' if inicio.month <= 6 else 'B'}"


async def matricular(
    session: AsyncSession,
    alumnos: list[tuple[int, str, Elecciones]],
    periodo_id: int,
    completada_en: datetime,
    ciclo: int = 1,
    sufijo: str = "",
) -> None:
    """Una matrícula `completado` de ese `ciclo` por `(persona_id, código, elecciones)`;
    su número es `52-{código sin AA}{sufijo}`."""
    matriculas = [
        Matricula(
            numero=f"52-{codigo[3:]}{sufijo}",
            estudiante_id=persona_id,
            periodo_id=periodo_id,
            estado="completado",
            ciclo=ciclo,
            completada_en=completada_en,
        )
        for persona_id, codigo, _ in alumnos
    ]
    session.add_all(matriculas)
    await session.flush()
    detalles = [
        (DetalleMatricula(matricula_id=m.id, seccion_id=seccion), grupos)
        for m, (_, _, elecciones) in zip(matriculas, alumnos, strict=True)
        for seccion, grupos in elecciones.items()
    ]
    session.add_all(d for d, _ in detalles)
    await session.flush()
    session.add_all(
        DetalleMatriculaGrupo(detalle_id=d.id, grupo_id=g)
        for d, grupos in detalles
        for g in grupos
    )
    await session.flush()


async def armar_secciones(
    session: AsyncSession,
    est: Estructura,
    planes: list[_Plan],
    periodo: str,
    ocupacion: _Ocupacion,
    rng: random.Random,
) -> list[SeccionSeed]:
    """Asigna días, franjas y aulas sin cruces (contra lo puesto en `ocupacion`) e
    inserta las secciones del `periodo` con sus grupos y horarios, y las 4 unidades y
    la fórmula general de cada una. Devuelve las secciones en el orden de `planes`."""
    for plan in planes:
        _asignar(plan, ocupacion, [], est, rng)
    secciones = await insertar(session, est, planes, periodo)
    session.add_all(
        Unidad(seccion_id=s.id, numero=u, nombre=f"Unidad {u}")
        for s in secciones
        for u in range(1, 5)
    )
    await session.flush()
    session.add_all(
        Evaluacion(
            seccion_id=s.id,
            codigo=cod,
            nombre=nombre,
            peso=peso,
            unidad_numero=unidad,
        )
        for s in secciones
        for cod, nombre, peso, unidad in datos.FORMULA_GENERAL
    )
    return secciones


async def sembrar_produccion(session: AsyncSession, inicio: date) -> dict[str, int]:
    """Carga todo en una sola transacción y devuelve las filas de cada tabla con datos.

    Se detiene sin escribir si `inicio` no es lunes, si el periodo ya terminó o si la
    base ya tiene personas o periodos.
    """
    codigo = codigo_periodo(inicio)
    fin = inicio + timedelta(days=datos.DIAS_PERIODO)
    if inicio.weekday() != 0:
        raise SystemExit(f"--inicio {inicio} no es lunes: no se tocó nada.")
    if hoy() > fin:
        raise SystemExit(
            f"El periodo {codigo} ({inicio} a {fin}) ya terminó: hoy es {hoy()}."
            + (
                " FECHA_DEMO está puesta: comenta o borra su línea del .env, o exporta"
                " FECHA_DEMO con la fecha de hoy (vacía no sirve)."
                if settings.fecha_demo
                else ""
            )
            + " No se tocó nada."
        )
    for modelo in (Persona, Periodo):
        if await session.scalar(select(modelo.id).limit(1)) is not None:
            raise SystemExit(
                "La base ya tiene datos (personas o periodos): este comando no vacía "
                "nada. Usa una base nueva. No se tocó nada."
            )

    est = await estructura.cargar(session, ((codigo, inicio),))
    periodo = est.periodos[codigo]
    rng = random.Random(datos.SEMILLA)
    usados: set[str] = set()
    docentes = [
        Persona(
            nombres=nombres,
            apellido_paterno=paterno,
            apellido_materno=materno,
            correo=_correo(nombres, paterno, usados),
        )
        for _, nombres, paterno, materno in datos.DOCENTES[:DOCENTES]
    ]
    ficticios: list[Persona] = []
    for _ in range(FICTICIOS):
        nombres = rng.choice(datos.NOMBRES)
        if rng.random() < 0.3:
            nombres += " " + rng.choice(datos.NOMBRES)
        paterno, materno = rng.choice(datos.APELLIDOS), rng.choice(datos.APELLIDOS)
        ficticios.append(
            Persona(
                nombres=nombres,
                apellido_paterno=paterno,
                apellido_materno=materno,
                correo=_correo(nombres, paterno, usados),
            )
        )
    session.add_all([*docentes, *ficticios])
    await session.flush()
    session.add_all(
        Docente(persona_id=p.id, grado=d[0], departamento_id=est.departamento_id)
        for d, p in zip(datos.DOCENTES[:DOCENTES], docentes, strict=True)
    )
    codigos = CODIGOS_FICTICIOS
    session.add_all(
        Estudiante(
            persona_id=p.id,
            codigo=c,
            plan_id=est.planes[ANIO_PLAN],
            sede_id=est.sede_id,
            periodo_ingreso_id=periodo.id,
        )
        for p, c in zip(ficticios, codigos, strict=True)
    )

    # 7 secciones, 2-2-2-1 por docente; todas en un mismo bloque: no se cruzan entre sí.
    cursos = sorted(
        (c for c in est.cursos[ANIO_PLAN].values() if c.ciclo == 1),
        key=lambda c: c.codigo,
    )
    planes = [
        _Plan(codigo, c, "01S", codigo, 0, docentes[i // 2].id, _piezas_del_curso(c))
        for i, c in enumerate(cursos)
    ]
    secciones = await armar_secciones(session, est, planes, codigo, _Ocupacion(), rng)
    session.add_all(
        ConceptoPago(nombre=nombre, monto_centimos=monto, moneda=datos.MONEDA)
        for nombre, monto in datos.CONCEPTOS
    )
    # El bloque `k` de ficticios cursa solo la sección `k` (y su laboratorio).
    await matricular(
        session,
        [
            (
                p.id,
                c,
                {
                    secciones[i // POR_SECCION].id: list(
                        secciones[i // POR_SECCION].grupos.values()
                    )
                },
            )
            for i, (p, c) in enumerate(zip(ficticios, codigos, strict=True))
        ],
        periodo.id,
        datetime.combine(inicio - timedelta(days=5), time(10), LIMA),
    )
    await session.flush()

    conteos = {
        t.name: await session.scalar(select(func.count()).select_from(t)) or 0
        for t in Base.metadata.sorted_tables
    }
    await session.commit()
    return {t: n for t, n in conteos.items() if n}


async def main(inicio: date, docentes: bool) -> None:
    if docentes:
        clerk.exigir_configuracion(docentes=True)
    try:
        async with session_factory() as session:
            conteos = await sembrar_produccion(session, inicio)
            usuarios = await clerk.codigos_de_docentes(session)
    finally:
        await engine.dispose()
    for tabla, filas in conteos.items():
        print(f"{tabla}: {filas}")
    for persona, codigo in usuarios:
        print(f"docente {codigo}: {persona.nombres} {persona.apellido_paterno}")
    if docentes:
        await clerk.main(docentes=True)
    else:
        print("Cuentas de los docentes: uv run python -m app.seed.clerk --docentes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--inicio", type=date.fromisoformat, required=True)
    parser.add_argument("--docentes", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.inicio, args.docentes))
