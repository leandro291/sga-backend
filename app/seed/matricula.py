"""Matrículas, periodo por periodo y en orden cronológico (tarea 6, decisión 12)."""

import random
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA
from app.modules.matricula.models import (
    DetalleMatricula,
    DetalleMatriculaGrupo,
    Matricula,
)
from app.seed import datos
from app.seed.estructura import Estructura, PeriodoSeed
from app.seed.personas import Alumno, Personas
from app.seed.programacion import Programacion, SeccionSeed


@dataclass
class Inscripcion:
    detalle_id: int
    alumno: Alumno
    seccion: SeccionSeed


def _elegir(
    alumno: Alumno,
    periodo: PeriodoSeed,
    est: Estructura,
    prog: Programacion,
    aprobados: set[int],
) -> list[SeccionSeed]:
    """Cursos de su ciclo o anteriores sin aprobar y con prerrequisitos aprobados."""
    ciclo = periodo.indice - est.periodos[alumno.cohorte].indice + 1
    requisitos = est.requisitos
    cursos = [
        c
        for c in est.cursos[alumno.plan].values()
        if c.ciclo <= ciclo
        and c.id not in aprobados
        and all(r in aprobados for r in requisitos.get(c.id, []))
    ]
    # Primero los que son requisito de otro curso.
    cursos.sort(key=lambda c: (c.id not in est.son_requisito, c.ciclo, c.codigo))
    elegidas: list[SeccionSeed] = []
    creditos, celdas = 0, set[tuple[int, int]]()
    for curso in cursos:
        if creditos + curso.creditos > datos.MAX_CREDITOS:
            continue
        # Primero las de su bloque de alumnos, luego las demás.
        opciones = sorted(
            prog.por_curso.get((periodo.codigo, curso.id), []),
            key=lambda s: (s.cohorte, s.bloque) != (alumno.cohorte, alumno.bloque),
        )
        for seccion in opciones:
            if seccion.inscritos < seccion.cupo and not seccion.celdas & celdas:
                seccion.inscritos += 1
                celdas |= seccion.celdas
                creditos += curso.creditos
                elegidas.append(seccion)
                break
    return elegidas


def _completada(periodo: PeriodoSeed, rng: random.Random) -> datetime:
    """Un día hábil de las dos semanas de matrícula, entre las 8:00 y las 20:59."""
    dia = rng.randrange(10)
    fecha = (
        periodo.inicio - timedelta(days=14) + timedelta(weeks=dia // 5, days=dia % 5)
    )
    return datetime.combine(fecha, time(rng.randrange(8, 21), rng.randrange(60)), LIMA)


async def cargar(
    session: AsyncSession,
    est: Estructura,
    per: Personas,
    prog: Programacion,
    rng: random.Random,
) -> list[Inscripcion]:
    periodos = list(est.periodos.values())
    aprobados: dict[int, set[int]] = {a.persona_id: set() for a in per.alumnos}
    matriculas: list[Matricula] = []
    elegidas: list[tuple[Alumno, list[SeccionSeed]]] = []
    numero = 1_000_000
    for periodo in periodos[:-1]:  # 2027A solo lleva el borrador de Alejandra
        del_periodo: list[tuple[Alumno, list[SeccionSeed]]] = []
        for alumno in per.alumnos:
            ingreso = est.periodos[alumno.cohorte]
            if periodo.indice < ingreso.indice:
                continue
            secciones = _elegir(
                alumno, periodo, est, prog, aprobados[alumno.persona_id]
            )
            numero += 1
            fija = alumno.codigo == datos.ALEJANDRA and periodo.codigo == "2026B"
            matriculas.append(
                Matricula(
                    numero=datos.NUMEROS_ALEJANDRA["2026B"]
                    if fija
                    else f"52-{numero:07d}",
                    estudiante_id=alumno.persona_id,
                    periodo_id=periodo.id,
                    estado="completado",
                    ciclo=periodo.indice - ingreso.indice + 1,
                    completada_en=(
                        datetime.combine(*datos.COMPLETADA_ALEJANDRA_2026B, LIMA)
                        if fija
                        else _completada(periodo, rng)
                    ),
                )
            )
            del_periodo.append((alumno, secciones))
        for alumno, secciones in del_periodo:
            aprobados[alumno.persona_id] |= {s.curso.id for s in secciones}
        elegidas += del_periodo

    # El borrador 2027A de Alejandra (Constancia de matrícula, Matrícula).
    alejandra = next(a for a in per.alumnos if a.codigo == datos.ALEJANDRA)
    de_2027a = {
        (s.curso.codigo, s.codigo): s for s in prog.secciones if s.periodo == "2027A"
    }
    borrador = [de_2027a[(c, s)] for c, s, _ in datos.MATRICULA_2027A_ALEJANDRA]
    # En 2027A se guarda solo el grupo elegido; en otros periodos, los de la sección.
    elegido = {
        de_2027a[(c, s)].id: [de_2027a[(c, s)].grupos[g]] if g else []
        for c, s, g in datos.MATRICULA_2027A_ALEJANDRA
    }
    for s in borrador:
        s.inscritos += 1
    matriculas.append(
        Matricula(
            numero=datos.NUMEROS_ALEJANDRA["2027A"],
            estudiante_id=alejandra.persona_id,
            periodo_id=est.periodos["2027A"].id,
            estado="borrador",
            ciclo=6,
            completada_en=None,
        )
    )
    elegidas.append((alejandra, borrador))
    session.add_all(matriculas)
    await session.flush()

    detalles = [
        (DetalleMatricula(matricula_id=m.id, seccion_id=s.id), alumno, s)
        for m, (alumno, secciones) in zip(matriculas, elegidas, strict=True)
        for s in secciones
    ]
    session.add_all(d for d, _, _ in detalles)
    await session.flush()
    session.add_all(
        DetalleMatriculaGrupo(detalle_id=d.id, grupo_id=g)
        for d, _, s in detalles
        for g in (elegido[s.id] if s.periodo == "2027A" else s.grupos.values())
    )
    await session.flush()
    return [Inscripcion(d.id, a, s) for d, a, s in detalles]
