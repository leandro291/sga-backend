"""Alumnos avanzados: `uv run python -m app.seed.avanzados <csv>` (y `--borrar <csv>`).

Convierte a (hasta 4) compañeros que ya tienen cuenta y están en ciclo 1 de 2026B en
alumnos de ciclo 5: 4 periodos aprobados (2024B a 2026A, con secciones, matrículas y
notas), la matrícula de ciclo 5 en 2026B (sin notas) y su deuda de 2026B pagada. No
vacía nada ni toca Clerk, Stripe ni Cloudinary: la persona ya existe y conserva su
código.

El CSV (columna `correo`; las demás se ignoran) vive fuera de git. La salida solo trae
conteos: nunca un correo, un nombre ni un código. Si algo no cuadra se detiene sin
escribir (`main` no hace `commit` si hubo un error). Se puede repetir: quien ya es
avanzado se salta.

`--borrar <csv>` borra a la persona completa (matrículas, notas, marcas, constancias,
deudas, pagos, `usuario`, estudiante y persona); la estructura que se creó queda. Clerk
y Stripe se borran a mano.
"""

import argparse
import asyncio
import csv
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, exists, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import engine, session_factory
from app.core.fecha import LIMA, ahora, hoy
from app.modules.asistencia.models import Asistencia
from app.modules.constancias.models import Documento
from app.modules.estructura_academica import service as estructura_academica
from app.modules.estructura_academica.models import Aula
from app.modules.evaluacion.models import Calificacion, Evaluacion
from app.modules.identidad.models import Docente, Persona, Usuario, UsuarioRol
from app.modules.matricula import service as matricula
from app.modules.matricula.models import (
    DetalleMatricula,
    DetalleMatriculaGrupo,
    Estudiante,
    Matricula,
)
from app.modules.pagos import service as pagos
from app.modules.pagos.models import ConceptoPago, Deuda, Pago
from app.modules.planes_estudio.models import Curso, PlanEstudios
from app.modules.programacion import service as programacion
from app.modules.programacion.models import Grupo, Periodo, Seccion
from app.seed import clerk, datos
from app.seed.estructura import Estructura, PeriodoSeed, _periodos
from app.seed.primer_ciclo import _ocupacion_del_periodo
from app.seed.produccion import armar_secciones, matricular
from app.seed.programacion import _Ocupacion, _piezas_del_curso, _Plan

PASADOS = ("2024B", "2025A", "2025B", "2026A")  # ciclos 1 a 4
ACTUAL = "2026B"  # ciclo 5
PERIODOS = (*PASADOS, ACTUAL)
MAX_ALUMNOS = 4
INGRESO_AVANZADO = PASADOS[0]
PLAN_AVANZADO, PLAN_NUEVO = "2023A", "2026A"  # `vigente_desde` de cada plan
SECCION = "01S"
NO = "No se tocó nada."


def leer(ruta: Path) -> list[str]:
    """Los correos de la columna `correo`, ya revisados: de 1 a 4, `@unac.edu.pe` y sin
    repetidos."""
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if lector.fieldnames is None or "correo" not in lector.fieldnames:
            raise SystemExit(f"El CSV debe traer la columna correo. {NO}")
        correos = [(f.get("correo") or "").strip().lower() for f in lector]
    if not 1 <= len(correos) <= MAX_ALUMNOS:
        raise SystemExit(f"El CSV debe traer de 1 a {MAX_ALUMNOS} filas. {NO}")
    for n, correo in enumerate(correos, 2):
        if (
            not correo.endswith(clerk.DOMINIO)
            or correo == clerk.DOMINIO
            or " " in correo
        ):
            raise SystemExit(
                f"Fila {n}: el correo debe terminar en {clerk.DOMINIO}. {NO}"
            )
    if len(set(correos)) != len(correos):
        raise SystemExit(f"Hay correos repetidos en el CSV. {NO}")
    return correos


@dataclass
class _Alumno:
    persona_id: int
    codigo: str
    nivel: int
    matricula_id: int  # la de 2026B de ciclo 1
    completada_en: datetime | None


async def _quitar_matriculas(session: AsyncSession, matriculas: list[int]) -> None:
    """Borra esas matrículas con lo que cuelga de ellas: notas, marcas, grupos, detalle
    y constancia emitida."""
    detalles = select(DetalleMatricula.id).where(
        DetalleMatricula.matricula_id.in_(matriculas)
    )
    for tabla in (Calificacion, Asistencia, DetalleMatriculaGrupo):
        await session.execute(delete(tabla).where(tabla.detalle_id.in_(detalles)))
    await session.execute(
        delete(DetalleMatricula).where(DetalleMatricula.matricula_id.in_(matriculas))
    )
    await session.execute(
        delete(Documento).where(Documento.matricula_id.in_(matriculas))
    )
    await session.execute(delete(Matricula).where(Matricula.id.in_(matriculas)))


async def _periodo_id(session: AsyncSession, codigo: str) -> int | None:
    return await session.scalar(select(Periodo.id).where(Periodo.codigo == codigo))


async def _plan_id(session: AsyncSession, vigente_desde: str) -> int | None:
    return await session.scalar(
        select(PlanEstudios.id).where(PlanEstudios.vigente_desde == vigente_desde)
    )


async def _clasificar(
    session: AsyncSession,
    correos: list[str],
    plan_nuevo: int,
    plan_avanzado: int,
    actual: int,
) -> tuple[list[_Alumno], int]:
    """Quiénes se convierten y cuántos ya son avanzados. Se niega si una fila no cuadra:
    sin persona, sin `usuario` o en otro estado que ciclo 1."""
    ingreso = await _periodo_id(session, INGRESO_AVANZADO)
    convertir: list[_Alumno] = []
    ya = 0
    for n, correo in enumerate(correos, 2):
        persona = await session.scalar(
            select(Persona.id).where(Persona.correo == correo)
        )
        if persona is None:
            raise SystemExit(f"Fila {n}: no hay una persona con ese correo. {NO}")
        if not await session.scalar(
            select(exists().where(Usuario.persona_id == persona))
        ):
            raise SystemExit(f"Fila {n}: la persona no tiene cuenta (usuario). {NO}")
        est = await session.get(Estudiante, persona)
        if est is None:
            raise SystemExit(f"Fila {n}: la persona no es estudiante. {NO}")
        propias = (
            (
                await session.execute(
                    select(Matricula).where(Matricula.estudiante_id == persona)
                )
            )
            .scalars()
            .all()
        )
        if (
            est.plan_id == plan_avanzado
            and ingreso is not None
            and est.periodo_ingreso_id == ingreso
            and any(
                m.periodo_id == actual and m.estado == "completado" and m.ciclo == 5
                for m in propias
            )
        ):
            ya += 1
            continue
        solo = len(propias) == 1 and propias[0]
        de_otro_ciclo = solo and await session.scalar(
            select(
                exists().where(
                    DetalleMatricula.matricula_id == solo.id,
                    DetalleMatricula.seccion_id == Seccion.id,
                    Seccion.curso_id == Curso.id,
                    Curso.ciclo != 1,
                )
            )
        )
        if not (
            est.plan_id == plan_nuevo
            and est.periodo_ingreso_id == actual
            and solo
            and solo.periodo_id == actual
            and solo.estado == "completado"
            and solo.ciclo == 1
            and not de_otro_ciclo
        ):
            raise SystemExit(f"Fila {n}: el alumno no está en ciclo 1. {NO}")
        convertir.append(
            _Alumno(
                persona, est.codigo, datos.NIVELES[n - 2], solo.id, solo.completada_en
            )
        )
    return convertir, ya


async def _cursos(session: AsyncSession, plan: int) -> dict[int, list[Curso]]:
    """Los cursos del plan 2023 de cada ciclo (1 a 5), sin los que no se cursan."""
    filas = await session.scalars(
        select(Curso)
        .where(
            Curso.plan_id == plan,
            Curso.ciclo <= len(PERIODOS),
            Curso.codigo.not_in(datos.SIN_CURSAR),
        )
        .order_by(Curso.codigo)
    )
    cursos: dict[int, list[Curso]] = {c: [] for c in range(1, len(PERIODOS) + 1)}
    for curso in filas:
        cursos[curso.ciclo].append(curso)
    return cursos


async def _secciones(session: AsyncSession, plan: int) -> dict[str, dict[int, int]]:
    """Por periodo, `curso_id → sección` de las `01S` del plan 2023."""
    filas = await session.execute(
        select(Periodo.codigo, Seccion.curso_id, Seccion.id)
        .join(Seccion, Seccion.periodo_id == Periodo.id)
        .join(Curso, Curso.id == Seccion.curso_id)
        .where(
            Periodo.codigo.in_(PERIODOS),
            Curso.plan_id == plan,
            Seccion.codigo == SECCION,
        )
    )
    resultado: dict[str, dict[int, int]] = {p: {} for p in PERIODOS}
    for periodo, curso, seccion in filas:
        resultado[periodo][curso] = seccion
    return resultado


async def _crear_estructura(
    session: AsyncSession, cursos: dict[int, list[Curso]], docentes: list[int]
) -> int:
    """Crea los 4 periodos pasados y una `01S` por curso en cada periodo (también en
    2026B). Da cuántas secciones creó. Sin cruces de docente ni de aula."""
    actual = await session.scalar(select(Periodo).where(Periodo.codigo == ACTUAL))
    assert actual is not None
    calendario = tuple((c, i) for c, i in datos.PERIODOS if c in PASADOS)
    periodos = await _periodos(session, calendario)
    periodos[ACTUAL] = PeriodoSeed(actual.id, ACTUAL, 0, actual.inicio, {})
    est = Estructura(
        sede_id=await estructura_academica.sede_id(session),
        departamento_id=await estructura_academica.departamento_id(session),
        aulas={n: i for n, i in await session.execute(select(Aula.nombre, Aula.id))},
        planes={},
        cursos={},
        requisitos={},
        periodos=periodos,
    )
    rng = random.Random(datos.SEMILLA)
    creadas = 0
    for ciclo, codigo in enumerate(PERIODOS, 1):
        # Los cursos de un periodo son de un mismo bloque: sus secciones no se cruzan.
        planes = [
            _Plan(
                codigo,
                curso,
                SECCION,
                codigo,
                0,
                docentes[(creadas + i) % len(docentes)],
                _piezas_del_curso(curso),
            )
            for i, curso in enumerate(cursos[ciclo])
        ]
        ocupacion = (
            await _ocupacion_del_periodo(session, actual.id)
            if codigo == ACTUAL
            else _Ocupacion()
        )
        try:
            creadas += len(
                await armar_secciones(session, est, planes, codigo, ocupacion, rng)
            )
        except RuntimeError as e:  # la asignación se agota antes de escribir secciones
            raise SystemExit(f"El horario no alcanza ({e}). {NO}") from None
    return creadas


async def _convertir(
    session: AsyncSession,
    a: _Alumno,
    oferta: dict[str, tuple[int, date, list[int]]],
    grupos: dict[int, list[int]],
    evaluaciones: dict[int, list[int]],
    plan: int,
    concepto: ConceptoPago,
    rng: random.Random,
) -> None:
    """Deja al alumno con 4 periodos aprobados, la matrícula de ciclo 5 y la deuda de
    2026B pagada. `oferta`: periodo → (id, inicio, secciones)."""
    await _quitar_matriculas(session, [a.matricula_id])
    await session.execute(
        update(Estudiante)
        .where(Estudiante.persona_id == a.persona_id)
        .values(plan_id=plan, periodo_ingreso_id=oferta[INGRESO_AVANZADO][0])
    )
    notas: list[dict[str, int | Decimal]] = []
    deudas: list[tuple[Deuda, str, datetime]] = []
    for ciclo, codigo in enumerate(PERIODOS, 1):
        periodo_id, inicio, secciones = oferta[codigo]
        actual = codigo == ACTUAL
        completada = (
            a.completada_en
            if actual and a.completada_en
            else datetime.combine(inicio - timedelta(days=5), time(10), LIMA)
        )
        await matricular(
            session,
            [(a.persona_id, a.codigo, {s: grupos[s] for s in secciones})],
            periodo_id,
            completada,
            ciclo,
            "" if actual else f"-{codigo[2:]}",
        )
        if actual:
            continue
        detalles = await matricula.detalles_matriculados(
            session, a.persona_id, periodo_id
        )
        for seccion in secciones:
            for evaluacion in evaluaciones[seccion]:
                nota = max(11, min(20, a.nivel + rng.randint(-2, 2)))
                notas.append(
                    {
                        "evaluacion_id": evaluacion,
                        "detalle_id": detalles[seccion][0],
                        "nota": Decimal(nota),
                    }
                )
        deudas.append(
            (
                Deuda(
                    persona_id=a.persona_id,
                    concepto_id=concepto.id,
                    periodo_id=periodo_id,
                    codigo_pago=f"{a.codigo}-{codigo[2:]}-0001",
                    monto_centimos=concepto.monto_centimos,
                    moneda=concepto.moneda,
                    emitida_el=inicio - timedelta(days=14),
                    vence_el=inicio - timedelta(days=3),
                ),
                codigo,
                completada,
            )
        )
    await session.execute(insert(Calificacion), notas)
    session.add_all(d for d, _, _ in deudas)
    await session.flush()
    session.add_all(
        Pago(
            deuda_id=d.id,
            estado="succeeded",
            monto_centimos=d.monto_centimos,
            moneda=d.moneda,
            recibo=f"R-{a.codigo}-{codigo}",
            pagado_en=pagada_en,
        )
        for d, codigo, pagada_en in deudas
    )
    await session.flush()


async def _pagar_2026b(
    session: AsyncSession,
    a: _Alumno,
    concepto: ConceptoPago,
    periodo: programacion.PeriodoEnCurso,
) -> None:
    """La deuda del derecho de matrícula de 2026B, pagada: se conserva la que tiene (y
    su pago); si falta se emite y, si no tiene pago, se paga con uno simulado."""
    de_2026b = select(Deuda).where(
        Deuda.persona_id == a.persona_id,
        Deuda.periodo_id == periodo.id,
        Deuda.concepto_id == concepto.id,
    )
    if await session.scalar(de_2026b) is None:
        await pagos.emitir_derecho_de_matricula(
            session, a.persona_id, a.codigo, periodo, hoy() + timedelta(days=30)
        )
    deuda = (await session.scalars(de_2026b)).first()
    assert deuda is not None
    pagada = exists().where(Pago.deuda_id == deuda.id, Pago.estado == "succeeded")
    if not await session.scalar(select(pagada)):
        session.add(
            Pago(
                deuda_id=deuda.id,
                estado="succeeded",
                monto_centimos=deuda.monto_centimos,
                moneda=deuda.moneda,
                recibo=f"R-{a.codigo}-{ACTUAL}",
                pagado_en=ahora(),
            )
        )
        await session.flush()


async def convertir(session: AsyncSession, correos: list[str]) -> tuple[int, int, int]:
    """Convierte a cada alumno del CSV (sin `commit`) y da `(convertidos, ya estaban,
    secciones creadas)`. Todas las negativas ocurren antes de escribir."""
    periodo = await programacion.periodo_actual(session)
    if periodo is None or periodo.codigo != ACTUAL:
        raise SystemExit(f"El periodo en curso no es {ACTUAL}. {NO}")
    plan_avanzado, plan_nuevo = (
        await _plan_id(session, PLAN_AVANZADO),
        await _plan_id(session, PLAN_NUEVO),
    )
    if plan_avanzado is None or plan_nuevo is None:
        raise SystemExit(f"Faltan los planes 2023 y 2026 (seed). {NO}")
    alumnos, ya = await _clasificar(
        session, correos, plan_nuevo, plan_avanzado, periodo.id
    )
    if not alumnos:
        return 0, ya, 0

    concepto = await session.scalar(
        select(ConceptoPago).where(ConceptoPago.nombre == pagos.DERECHO_DE_MATRICULA)
    )
    if concepto is None:
        raise SystemExit(f"Falta el concepto de matrícula (seed). {NO}")
    cursos = await _cursos(session, plan_avanzado)
    esperado = {
        codigo: {c.id for c in cursos[ciclo]}
        for ciclo, codigo in enumerate(PERIODOS, 1)
    }
    if not all(esperado.values()):
        raise SystemExit(f"Faltan cursos del plan 2023 (seed). {NO}")
    presentes = await _secciones(session, plan_avanzado)
    existentes = {p for p in PASADOS if await _periodo_id(session, p) is not None}
    nuevas = 0
    if all(set(presentes[p]) == esperado[p] for p in PERIODOS):
        pass  # estructura de una corrida previa: se reutiliza
    elif not existentes and not any(presentes.values()):
        docentes = list(
            await session.scalars(
                select(Docente.persona_id)
                .join(Usuario, Usuario.persona_id == Docente.persona_id)
                .order_by(Docente.persona_id)
            )
        )
        if not docentes:
            raise SystemExit(f"Ningún docente tiene cuenta (usuario). {NO}")
        nuevas = await _crear_estructura(session, cursos, docentes)
        presentes = await _secciones(session, plan_avanzado)
    else:
        raise SystemExit(f"La estructura de periodos pasados está incompleta. {NO}")

    secciones = {s for por_curso in presentes.values() for s in por_curso.values()}
    oferta: dict[str, tuple[int, date, list[int]]] = {}
    for ciclo, codigo in enumerate(PERIODOS, 1):
        fila = (
            await session.execute(
                select(Periodo.id, Periodo.inicio).where(Periodo.codigo == codigo)
            )
        ).one()
        oferta[codigo] = (
            fila.id,
            fila.inicio,
            [presentes[codigo][c.id] for c in cursos[ciclo]],
        )
    grupos: dict[int, list[int]] = {s: [] for s in secciones}
    for seccion, grupo in await session.execute(
        select(Grupo.seccion_id, Grupo.id).where(Grupo.seccion_id.in_(secciones))
    ):
        grupos[seccion].append(grupo)
    evaluaciones: dict[int, list[int]] = {s: [] for s in secciones}
    for seccion, evaluacion in await session.execute(
        select(Evaluacion.seccion_id, Evaluacion.id)
        .where(Evaluacion.seccion_id.in_(secciones))
        .order_by(Evaluacion.id)
    ):
        evaluaciones[seccion].append(evaluacion)

    rng = random.Random(datos.SEMILLA)
    for a in alumnos:
        await _convertir(
            session, a, oferta, grupos, evaluaciones, plan_avanzado, concepto, rng
        )
        await _pagar_2026b(session, a, concepto, periodo)
    return len(alumnos), ya, nuevas


async def main(ruta: Path) -> None:
    correos = leer(ruta)
    try:
        async with session_factory() as session:
            convertidos, ya, nuevas = await convertir(session, correos)
            await session.commit()
    finally:
        await engine.dispose()
    print(f"{convertidos} convertidos, {ya} ya estaban; +{nuevas} secciones.")


async def borrar(session: AsyncSession, correos: list[str]) -> tuple[int, int]:
    """Borra a cada persona del CSV (sin `commit`) y da `(personas, con cliente de
    Stripe)`. Se niega, sin escribir, si una fila no es un estudiante existente."""
    ids: list[int] = []
    for n, correo in enumerate(correos, 2):
        persona = await session.scalar(
            select(Persona.id)
            .join(Estudiante, Estudiante.persona_id == Persona.id)
            .where(Persona.correo == correo)
        )
        if persona is None:
            raise SystemExit(f"Fila {n}: no hay un estudiante con ese correo. {NO}")
        ids.append(persona)
    con_stripe = (
        await session.scalar(
            select(func.count()).where(
                Persona.id.in_(ids), Persona.stripe_customer_id.is_not(None)
            )
        )
        or 0
    )
    matriculas = list(
        await session.scalars(
            select(Matricula.id).where(Matricula.estudiante_id.in_(ids))
        )
    )
    await _quitar_matriculas(session, matriculas)
    deudas = select(Deuda.id).where(Deuda.persona_id.in_(ids))
    await session.execute(delete(Pago).where(Pago.deuda_id.in_(deudas)))
    await session.execute(delete(Deuda).where(Deuda.persona_id.in_(ids)))
    usuarios = select(Usuario.id).where(Usuario.persona_id.in_(ids))
    await session.execute(delete(UsuarioRol).where(UsuarioRol.usuario_id.in_(usuarios)))
    await session.execute(delete(Usuario).where(Usuario.persona_id.in_(ids)))
    await session.execute(delete(Estudiante).where(Estudiante.persona_id.in_(ids)))
    await session.execute(delete(Persona).where(Persona.id.in_(ids)))
    return len(ids), con_stripe


async def main_borrar(ruta: Path) -> None:
    correos = leer(ruta)
    try:
        async with session_factory() as session:
            personas, con_stripe = await borrar(session, correos)
            await session.commit()
    finally:
        await engine.dispose()
    print(
        f"{personas} personas borradas; {con_stripe} tenían cliente en Stripe "
        "(bórralos a mano, igual que su usuario en Clerk)."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("--borrar", action="store_true")
    args = parser.parse_args()
    asyncio.run((main_borrar if args.borrar else main)(args.csv))
