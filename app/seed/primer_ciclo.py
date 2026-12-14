"""Siembra el primer ciclo del siguiente periodo.

`uv run python -m app.seed.primer_ciclo --inicio AAAA-MM-DD [--turnos N]`

Es lo que ve al matricularse el estudiante que entra en ese periodo (el nuevo: el que
está en curso o, en vacaciones, el siguiente). No vacía nada: crea el periodo (16
semanas y su calendario, con la matrícula del 15 al 26 de marzo en el 2027A) si no
existe y, por turno, las 7 secciones del ciclo 1 del plan vigente más reciente, con sus
grupos, horarios, unidades y fórmula, a cargo de los docentes del periodo más reciente.
Cada turno suma 22 cupos por sección. Si el periodo ya tiene esas secciones, no cambia
nada. `--inicio` es el lunes de la semana 1; ha de ser posterior a hoy (`hoy()` respeta
`FECHA_DEMO`: en producción se corre sin la del demo o con la fecha de hoy): solo se
siembra un periodo que aún no empezó. Los docentes
y las aulas se agotan: con el seed de producción caben 8 turnos, con más se niega sin
escribir.

Sin cruces vale entre las secciones nuevas y, si el periodo ya existía con otras
secciones, también contra sus horarios (docente y aula).
"""

import argparse
import asyncio
import random
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import engine, session_factory
from app.core.fecha import hoy
from app.modules.estructura_academica import service as estructura_academica
from app.modules.estructura_academica.models import Aula
from app.modules.planes_estudio import service as planes_estudio
from app.modules.planes_estudio.models import Curso
from app.modules.programacion.models import Grupo, Horario, Periodo, Seccion
from app.seed import datos
from app.seed.estructura import Estructura, PeriodoSeed, _periodos
from app.seed.produccion import armar_secciones, codigo_periodo
from app.seed.programacion import _Ocupacion, _piezas_del_curso, _Plan


async def _ocupacion_del_periodo(session: AsyncSession, periodo_id: int) -> _Ocupacion:
    """Las celdas día-franja que docentes y aulas ya ocupan en el periodo."""
    ocupacion = _Ocupacion()
    filas = await session.execute(
        select(
            Seccion.docente_id,
            Horario.aula_id,
            Horario.dia,
            Horario.hora_inicio,
            Horario.hora_fin,
        )
        .outerjoin(Grupo, Grupo.id == Horario.grupo_id)
        .join(
            Seccion, Seccion.id == func.coalesce(Horario.seccion_id, Grupo.seccion_id)
        )
        .where(Seccion.periodo_id == periodo_id)
    )
    for docente, aula, dia, inicio, fin in filas:
        celdas = {
            (dia - 1, i)
            for i, (desde, hasta) in enumerate(datos.FRANJAS)
            if inicio <= desde and hasta <= fin
        }
        ocupacion.docente[docente] |= celdas
        ocupacion.aula[aula] |= celdas
    return ocupacion


async def sembrar_primer_ciclo(session: AsyncSession, inicio: date, turnos: int) -> int:
    """Deja el periodo con `7 × turnos` secciones de ciclo 1 y da cuántas creó (0 si ya
    las tenía). Sin `commit`. Se niega, sin escribir, si `inicio` no es lunes ni
    posterior a hoy, si `turnos` es menor que 1, si no caben en el horario o si el
    periodo ya existe con otro inicio."""
    if inicio.weekday() != 0:
        raise SystemExit(f"--inicio {inicio} no es lunes: no se tocó nada.")
    if inicio <= hoy():
        raise SystemExit(
            f"--inicio {inicio} no es posterior a hoy ({hoy()}): el alta no lo tomaría "
            "como periodo de matrícula. Si FECHA_DEMO está puesta, quítala o ponla en "
            "la fecha de hoy. No se tocó nada."
        )
    if turnos < 1:
        raise SystemExit("--turnos debe ser 1 o más: no se tocó nada.")
    codigo = codigo_periodo(inicio)
    plan_id = await planes_estudio.plan_vigente_reciente(session)
    cursos = list(
        await session.scalars(
            select(Curso)
            .where(Curso.plan_id == plan_id, Curso.ciclo == 1)
            .order_by(Curso.codigo)
        )
    )
    docentes = list(
        await session.scalars(
            select(Seccion.docente_id)
            .join(Periodo, Periodo.id == Seccion.periodo_id)
            .where(
                Periodo.inicio
                == select(func.max(Periodo.inicio))
                .join(Seccion, Seccion.periodo_id == Periodo.id)
                .scalar_subquery()
            )
            .distinct()
            .order_by(Seccion.docente_id)
        )
    )
    if not cursos or not docentes:
        raise SystemExit(
            "Falta el seed (cursos de ciclo 1 o docentes): no se tocó nada."
        )

    periodo = await session.scalar(select(Periodo).where(Periodo.codigo == codigo))
    ocupacion = _Ocupacion()
    if periodo is None:
        # El calendario es el del demo (matrícula del día 15 al 3 antes del inicio).
        seed = (await _periodos(session, ((codigo, inicio),)))[codigo]
    else:
        if periodo.inicio != inicio:
            raise SystemExit(
                f"El periodo {codigo} ya existe y empieza el {periodo.inicio}, no el "
                f"{inicio}: no se tocó nada."
            )
        ya = select(Seccion.id).where(
            Seccion.periodo_id == periodo.id,
            Seccion.curso_id.in_([c.id for c in cursos]),
        )
        if await session.scalar(ya.limit(1)) is not None:
            return 0
        ocupacion = await _ocupacion_del_periodo(session, periodo.id)
        seed = PeriodoSeed(periodo.id, codigo, 0, periodo.inicio, {})

    est = Estructura(
        sede_id=await estructura_academica.sede_id(session),
        departamento_id=await estructura_academica.departamento_id(session),
        aulas={n: i for n, i in await session.execute(select(Aula.nombre, Aula.id))},
        planes={},
        cursos={},
        requisitos={},
        periodos={codigo: seed},
    )
    # Cada turno es un bloque de alumnos: sus 7 secciones no se cruzan entre sí; los
    # docentes y las aulas se reparten sin cruces entre todos los turnos.
    planes = [
        _Plan(
            codigo,
            curso,
            f"{turno + 1:02d}S",
            codigo,
            turno,
            docentes[(i // 2) % len(docentes)],
            _piezas_del_curso(curso),
        )
        for turno in range(turnos)
        for i, curso in enumerate(cursos)
    ]
    try:
        secciones = await armar_secciones(
            session, est, planes, codigo, ocupacion, random.Random(datos.SEMILLA)
        )
    except RuntimeError as e:  # la asignación se agota antes de escribir secciones
        raise SystemExit(
            f"--turnos {turnos} no cabe en el horario ({e}): usa menos. "
            "No se tocó nada."
        ) from None
    return len(secciones)


async def main(inicio: date, turnos: int) -> None:
    try:
        async with session_factory() as session:
            creadas = await sembrar_primer_ciclo(session, inicio, turnos)
            await session.commit()
    finally:
        await engine.dispose()
    codigo = codigo_periodo(inicio)
    print(
        f"{creadas} secciones nuevas en {codigo}."
        if creadas
        else f"El primer ciclo de {codigo} ya está: no se cambió nada."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--inicio", type=date.fromisoformat, required=True)
    parser.add_argument("--turnos", type=int, default=1)
    args = parser.parse_args()
    asyncio.run(main(args.inicio, args.turnos))
