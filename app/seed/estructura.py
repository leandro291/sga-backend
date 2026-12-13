"""Estructura académica, planes, periodos con su calendario y roles (tarea 3)."""

import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.estructura_academica.models import (
    Aula,
    Carrera,
    Organizacion,
    Sede,
)
from app.modules.identidad.models import Rol
from app.modules.planes_estudio.models import (
    Curso,
    Equivalencia,
    PlanEstudios,
    Prerrequisito,
)
from app.modules.programacion.models import EventoCalendario, Periodo
from app.seed import datos


@dataclass
class PeriodoSeed:
    id: int
    codigo: str
    indice: int
    inicio: date
    # Fecha límite de cada unidad (regla 11), por número de unidad.
    fin_unidad: dict[int, date]


@dataclass
class Estructura:
    sede_id: int
    departamento_id: int
    aulas: dict[str, int]
    planes: dict[int, int]
    # Año del plan → código → curso.
    cursos: dict[int, dict[str, Curso]]
    requisitos: dict[int, list[int]]
    periodos: dict[str, PeriodoSeed]

    @property
    def son_requisito(self) -> set[int]:
        return {r for rs in self.requisitos.values() for r in rs}


def _ciclo(codigo: str) -> int:
    n = codigo[4:]
    return int(n[:2]) if len(n) == 4 else int(n[0])


def _prefijo(nombre: str) -> str:
    sin_tildes = unicodedata.normalize("NFD", nombre)
    return "".join(c for c in sin_tildes if c.isalpha())[:2].upper()


def _curso(
    plan_id: int,
    codigo: str,
    nombre: str,
    ciclo: int,
    creditos: int,
    electivo: bool,
    horas: tuple[int, int, int],
) -> Curso:
    return Curso(
        plan_id=plan_id,
        codigo=codigo,
        nombre=nombre,
        ciclo=ciclo,
        creditos=creditos,
        condicion="electivo" if electivo else "obligatorio",
        horas_teoria=horas[0],
        horas_practica=horas[1],
        horas_laboratorio=horas[2],
    )


async def cargar(
    session: AsyncSession, periodos: tuple[tuple[str, date], ...] = datos.PERIODOS
) -> Estructura:
    # Organizaciones: cada nivel necesita el id de su padre.
    universidad = Organizacion(nombre=datos.UNIVERSIDAD, tipo="universidad")
    session.add(universidad)
    await session.flush()
    facultad = Organizacion(
        nombre=datos.FACULTAD, tipo="facultad", padre_id=universidad.id
    )
    session.add(facultad)
    await session.flush()
    escuela = Organizacion(nombre=datos.ESCUELA, tipo="escuela", padre_id=facultad.id)
    departamento = Organizacion(
        nombre=datos.DEPARTAMENTO, tipo="departamento", padre_id=facultad.id
    )
    session.add_all([escuela, departamento])
    await session.flush()
    carrera = Carrera(escuela_id=escuela.id, nombre=datos.CARRERA)
    sede = Sede(nombre=datos.SEDE)
    session.add_all([carrera, sede, Rol(nombre="estudiante"), Rol(nombre="docente")])
    await session.flush()
    aulas = [
        Aula(sede_id=sede.id, nombre=n) for n in (*datos.AULAS, *datos.LABORATORIOS)
    ]
    planes = [
        PlanEstudios(
            carrera_id=carrera.id,
            nombre=nombre,
            resolucion=resolucion,
            vigente_desde=desde,
            estado=estado,
            creditos_electivos=datos.CREDITOS_ELECTIVOS,
        )
        for _, nombre, resolucion, desde, estado in datos.PLANES
    ]
    session.add_all([*aulas, *planes])
    await session.flush()
    plan_id = {anio: p.id for (anio, *_), p in zip(datos.PLANES, planes, strict=True)}

    cursos, requisitos = await _planes(session, plan_id)
    por_codigo = await _periodos(session, periodos)
    return Estructura(
        sede_id=sede.id,
        departamento_id=departamento.id,
        aulas={a.nombre: a.id for a in aulas},
        planes=plan_id,
        cursos=cursos,
        requisitos=requisitos,
        periodos=por_codigo,
    )


async def _planes(
    session: AsyncSession, plan_id: dict[int, int]
) -> tuple[dict[int, dict[str, Curso]], dict[int, list[int]]]:
    """Cursos, prerrequisitos y equivalencias de los tres planes (decisión 8).

    Los planes 2019 y 2026 se arman con la lista del 2023: los tres se indexan por el
    código del 2023.
    """
    c2019: dict[str, Curso] = {}
    c2023: dict[str, Curso] = {}
    c2026: dict[str, Curso] = {}
    nuevos_2026: dict[str, Curso] = {}  # por código propio del 2026
    reservados = {v[0] for v in datos.EQUIVALENCIAS_2026.values()}
    contador: dict[int, int] = {}
    for codigo, nombre, creditos, tipo, _, electivo in datos.CURSOS_2023:
        ciclo = _ciclo(codigo)
        horas = datos.HORAS[tipo + str(creditos)]
        c2023[codigo] = _curso(
            plan_id[2023], codigo, nombre, ciclo, creditos, electivo, horas
        )
        c2019[codigo] = _curso(
            plan_id[2019],
            codigo.replace("ISE", datos.PREFIJO_2019, 1),
            nombre,
            ciclo,
            creditos,
            electivo,
            horas,
        )
        if codigo == datos.SIN_EQUIVALENTE_2026:
            continue
        fijo = datos.EQUIVALENCIAS_2026.get(codigo)
        cod26, nom26, cred26 = fijo[:3] if fijo else (None, nombre, creditos)
        while cod26 is None or (not fijo and cod26 in reservados | nuevos_2026.keys()):
            contador[ciclo] = contador.get(ciclo, 0) + 1
            cod26 = f"{_prefijo(nombre)}-{ciclo}{contador[ciclo]:02d}"
        if cod26 not in nuevos_2026:  # ISEE404 e ISEE504 comparten EL-301
            nuevos_2026[cod26] = _curso(
                plan_id[2026], cod26, nom26, ciclo, cred26, electivo, horas
            )
        c2026[codigo] = nuevos_2026[cod26]
    session.add_all([*c2019.values(), *c2023.values(), *nuevos_2026.values()])
    await session.flush()

    filas: list[Prerrequisito | Equivalencia] = []
    requisitos: dict[int, list[int]] = {}
    for plan in (c2019, c2023, c2026):
        for codigo, *_, reqs, _ in datos.CURSOS_2023:
            for req in reqs if codigo in plan else ():
                curso, requisito = plan[codigo].id, plan[req].id
                if curso != requisito and requisito not in requisitos.get(curso, []):
                    requisitos.setdefault(curso, []).append(requisito)
                    filas.append(
                        Prerrequisito(
                            curso_id=curso, requisito_id=requisito, tipo="prerrequisito"
                        )
                    )
    for codigo in c2023:
        filas.append(
            Equivalencia(
                curso_id=c2019[codigo].id,
                equivalente_id=c2023[codigo].id,
                tipo="directa",
            )
        )
        if codigo in c2026:
            tipo = "directa"
            if codigo in datos.EQUIVALENCIAS_2026:
                tipo = datos.EQUIVALENCIAS_2026[codigo][3]
            filas.append(
                Equivalencia(
                    curso_id=c2023[codigo].id,
                    equivalente_id=c2026[codigo].id,
                    tipo=tipo,
                )
            )
    session.add_all(filas)
    await session.flush()
    return {2019: c2019, 2023: c2023, 2026: c2026}, requisitos


async def _periodos(
    session: AsyncSession, calendario: tuple[tuple[str, date], ...]
) -> dict[str, PeriodoSeed]:
    """Periodos de 16 semanas con 8 eventos cada uno (decisión 7; el demo trae seis)."""
    filas = [
        Periodo(
            codigo=codigo,
            inicio=inicio,
            fin=inicio + timedelta(days=datos.DIAS_PERIODO),
            max_creditos=datos.MAX_CREDITOS,
        )
        for codigo, inicio in calendario
    ]
    session.add_all(filas)
    await session.flush()

    def semana(inicio: date, n: int, dia: int = 0) -> date:
        return inicio + timedelta(weeks=n - 1, days=dia)

    eventos: list[EventoCalendario] = []
    periodos: dict[str, PeriodoSeed] = {}
    for i, p in enumerate(filas):
        ini = p.inicio

        def evento(
            tipo: str,
            nombre: str,
            desde: date,
            hasta: date,
            unidad: int | None = None,
            periodo_id: int = p.id,
        ) -> EventoCalendario:
            return EventoCalendario(
                periodo_id=periodo_id,
                tipo=tipo,
                nombre=nombre,
                inicio=desde,
                fin=hasta,
                unidad_numero=unidad,
            )

        eventos += [
            evento("matricula", "Matrícula", ini - timedelta(14), ini - timedelta(3)),
            evento("clases", "Clases", ini, p.fin),
            evento(
                "evaluaciones",
                "Evaluaciones parciales",
                semana(ini, 8),
                semana(ini, 8, 5),
            ),
            evento(
                "evaluaciones",
                "Evaluaciones finales",
                semana(ini, 16),
                semana(ini, 16, 5),
            ),
        ]
        limites = {u: semana(ini, 4 * u, 4) for u in range(1, 5)}
        eventos += [
            evento("fin_unidad", f"Fin del registro de la Unidad {u}", d, d, u)
            for u, d in limites.items()
        ]
        periodos[p.codigo] = PeriodoSeed(p.id, p.codigo, i, ini, limites)
    session.add_all(eventos)
    await session.flush()
    return periodos
