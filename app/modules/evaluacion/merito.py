"""Orden de mérito (RF-25): se calcula al pedirlo, no se guarda. Solo lee.
La 9.3 (reconocimiento) usa `merito_de`."""

from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import hoy
from app.modules.evaluacion.schemas import Merito, OrdenDeMerito, PeriodoMerito
from app.modules.evaluacion.service import promedios_finales
from app.modules.matricula import service as matricula
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion import service as programacion

_CENTESIMAS = Decimal("0.01")

# (créditos, promedio final) de un curso con promedio.
Curso = tuple[int, int]


def puestos(promedios: dict[int, Decimal]) -> dict[int, tuple[int, bool]]:
    """`{id: (puesto, empate)}`: el mismo promedio da el mismo puesto y el siguiente
    salta (1, 1, 3); `empate` solo para quienes lo comparten."""
    ordenados = sorted(promedios.values(), reverse=True)
    iguales = Counter(ordenados)
    return {i: (ordenados.index(p) + 1, iguales[p] > 1) for i, p in promedios.items()}


def _ponderado(cursos: list[Curso]) -> Decimal | None:
    """`Σ(promedio × créditos) / Σ(créditos)` a 2 decimales, mitad hacia arriba."""
    if not cursos:
        return None
    creditos = sum(c for c, _ in cursos)
    suma = sum(c * p for c, p in cursos)
    return (Decimal(suma) / creditos).quantize(_CENTESIMAS, ROUND_HALF_UP)


async def _publicado(session: AsyncSession, periodo_id: int) -> bool:
    """El orden vale cuando venció la fecha límite de la U4 del periodo (regla 11)."""
    limites = await programacion.fechas_limite(session, periodo_id)
    return 4 in limites and limites[4] < hoy()


async def _del_periodo(
    session: AsyncSession, persona_id: int, periodo_id: int, ciclo: int
) -> tuple[Merito | None, list[Curso]]:
    """Su mérito en ese periodo, comparado con quienes cursaron el mismo ciclo, y sus
    cursos con promedio. `(None, [])` si no tiene ninguno."""
    cursadas = await matricula.cursadas_del_ciclo(session, periodo_id, ciclo)
    finales = await promedios_finales(
        session, periodo_id, {detalle: seccion for _, detalle, seccion in cursadas}
    )
    secciones = {
        s.id: s.curso_id
        for s in await programacion.secciones_por_id(
            session, [seccion for _, _, seccion in cursadas]
        )
    }
    creditos = await planes_estudio.creditos_de_cursos(
        session, list(set(secciones.values()))
    )
    cursos: dict[int, list[Curso]] = {}
    for estudiante, detalle, seccion in cursadas:
        if (promedio := finales[detalle]) is not None:
            cursos.setdefault(estudiante, []).append(
                (creditos[secciones[seccion]], promedio)
            )
    ponderados = {e: _ponderado(c) for e, c in cursos.items()}
    grupo = {e: p for e, p in ponderados.items() if p is not None}
    if persona_id not in grupo:
        return None, []
    puesto, empate = puestos(grupo)[persona_id]
    merito = Merito(
        puesto=puesto,
        total=len(grupo),
        promedio=float(grupo[persona_id]),
        ciclo=ciclo,
        empate=empate,
    )
    return merito, cursos[persona_id]


async def merito_de(
    session: AsyncSession, persona_id: int, periodo_id: int
) -> Merito | None:
    """Su puesto en ese periodo, o `None` si el periodo aún no está publicado o el
    alumno no tiene matrícula completada ni notas en él."""
    ciclo = dict(await matricula.periodos_del_estudiante(session, persona_id)).get(
        periodo_id
    )
    if ciclo is None or not await _publicado(session, periodo_id):
        return None
    return (await _del_periodo(session, persona_id, periodo_id, ciclo))[0]


async def orden_de_merito(session: AsyncSession, persona_id: int) -> OrdenDeMerito:
    """Sus periodos ya empezados, del más nuevo al más viejo, con su mérito (`None` en
    curso) y el promedio ponderado de todos los cursos de los periodos publicados."""
    ciclos = dict(await matricula.periodos_del_estudiante(session, persona_id))
    empezados = [
        p
        for p in await programacion.periodos_por_id(session, list(ciclos))
        if p.inicio <= hoy()
    ]
    periodos: list[PeriodoMerito] = []
    todos: list[Curso] = []
    for p in empezados:
        merito = None
        if await _publicado(session, p.id):
            merito, cursos = await _del_periodo(session, persona_id, p.id, ciclos[p.id])
            todos += cursos
        periodos.append(
            PeriodoMerito(periodo=p.codigo, ciclo=ciclos[p.id], merito=merito)
        )
    acumulado = _ponderado(todos)
    return OrdenDeMerito(
        promedio_acumulado=None if acumulado is None else float(acumulado),
        periodos=periodos,
    )
