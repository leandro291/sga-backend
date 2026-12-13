"""Secciones, grupos, horarios, temas y material (tarea 5, decisiones 9 y 11)."""

import math
import random
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA, hoy
from app.modules.planes_estudio.models import Curso
from app.modules.programacion.models import (
    Grupo,
    Horario,
    Material,
    Seccion,
    TemaSemana,
)
from app.seed import datos
from app.seed.estructura import Estructura, PeriodoSeed
from app.seed.personas import Personas


@dataclass
class BloqueSeed:
    id: int
    tipo: str
    dia: int  # 0 = lunes
    franja: int
    largo: int
    inicio: time
    grupo_id: int | None
    asistencia: str  # cadena del lienzo (solo Alejandra)

    @property
    def celdas(self) -> set[tuple[int, int]]:
        return {(self.dia, self.franja + k) for k in range(self.largo)}


@dataclass
class SeccionSeed:
    id: int
    periodo: str
    curso: Curso
    codigo: str
    cohorte: str | None
    bloque: int  # bloque de alumnos de su cohorte (secciones que comparten alumnos)
    grupos: dict[str, int]  # código → id
    bloques: list[BloqueSeed]
    fija: datos.SeccionFija | None
    inscritos: int = 0
    cupo: int = datos.CUPO

    @property
    def celdas(self) -> set[tuple[int, int]]:
        return {c for b in self.bloques for c in b.celdas}


@dataclass
class Programacion:
    secciones: list[SeccionSeed]
    # (periodo, curso.id) → secciones
    por_curso: dict[tuple[str, int], list[SeccionSeed]]


@dataclass
class _Pieza:
    tipo: str
    largo: int
    dia: int = -1  # -1 = por asignar
    franja: int = -1
    aula: int | None = None
    grupo: str | None = None
    asistencia: str = ""


@dataclass
class _Plan:
    periodo: str
    curso: Curso
    codigo: str
    cohorte: str | None
    bloque: int
    docente: int | None
    piezas: list[_Pieza]
    fija: datos.SeccionFija | None = None
    enlace: str | None = None


@dataclass
class _Ocupacion:
    """Lo que ya está ocupado en un periodo: por docente, aula y bloque de alumnos."""

    docente: dict[int, set[tuple[int, int]]] = field(
        default_factory=lambda: defaultdict(set)
    )
    aula: dict[int, set[tuple[int, int]]] = field(
        default_factory=lambda: defaultdict(set)
    )
    bloque: dict[tuple[str, int], set[tuple[int, int]]] = field(
        default_factory=lambda: defaultdict(set)
    )


def _grupo(tipo: str) -> str | None:
    """El laboratorio va al grupo 90G; la teoría y la práctica, a la sección."""
    return datos.GRUPO_LABORATORIO if tipo == "L" else None


def _piezas_del_curso(curso: Curso) -> list[_Pieza]:
    piezas = []
    for tipo, horas in (
        ("T", curso.horas_teoria),
        ("P", curso.horas_practica),
        ("L", curso.horas_laboratorio),
    ):
        if horas:
            piezas.append(_Pieza(tipo, 2 if horas >= 3 else 1, grupo=_grupo(tipo)))
    return piezas


def _ofertas(est: Estructura, per: Personas) -> list[_Plan]:
    """Las secciones de cada periodo, en orden (decisión 11)."""
    alumnos = {
        c[0]: sum(a.cohorte == c[0] for a in per.alumnos) for c in datos.COHORTES
    }
    planes: list[_Plan] = []
    for periodo in est.periodos.values():
        if periodo.codigo == "2027A":
            por_codigo = {c.codigo: c for c in est.cursos[2023].values()}
            for curso, codigo, bloques in datos.SECCIONES_2027A:
                piezas = [
                    _Pieza(
                        tipo,
                        largo,
                        dia,
                        franja,
                        grupo=propio[0] if propio else _grupo(tipo),
                    )
                    for tipo, dia, franja, largo, *propio in bloques
                ]
                planes.append(
                    _Plan("2027A", por_codigo[curso], codigo, None, 0, None, piezas)
                )
            continue
        for cohorte, _, anio, _, _ in datos.COHORTES:
            ciclo = periodo.indice - est.periodos[cohorte].indice + 1
            if ciclo < 1:
                continue
            for curso in est.cursos[anio].values():
                if curso.ciclo != ciclo:
                    continue
                n = math.ceil(alumnos[cohorte] / datos.CUPO)
                codigos = datos.ORDEN_SECCIONES.get(
                    (periodo.codigo, curso.codigo),
                    tuple(f"{i:02d}S" for i in range(1, n + 1)),
                )
                assert len(codigos) == n, (periodo.codigo, curso.codigo)
                for bloque, codigo in enumerate(codigos):
                    plan = _Plan(
                        periodo.codigo,
                        curso,
                        codigo,
                        cohorte,
                        bloque,
                        None,
                        _piezas_del_curso(curso),
                    )
                    planes.append(plan)
    return planes


def _fijar(planes: list[_Plan], est: Estructura, per: Personas) -> None:
    """Pone el docente, las piezas y el enlace que el lienzo fija."""
    fijas = {(f.curso, f.codigo): f for f in datos.SECCIONES_2026B}
    for plan in planes:
        if plan.periodo == "2026A":
            fijo = datos.SECCIONES_2026A.get(plan.curso.codigo)
            if fijo and fijo[0] == plan.codigo:
                plan.docente = per.docentes[fijo[1]]
        elif plan.periodo == "2026B" and (plan.curso.codigo, plan.codigo) in fijas:
            f = plan.fija = fijas[(plan.curso.codigo, plan.codigo)]
            plan.docente = per.docentes[f.docente]
            plan.enlace = f.enlace_clase
            plan.piezas = [
                _Pieza(
                    p.tipo,
                    p.largo,
                    p.dia,
                    p.franja,
                    est.aulas[p.aula],
                    p.grupo,
                    p.asistencia,
                )  # fmt: skip
                for p in f.piezas
            ]


def _sitios(largo: int, rng: random.Random) -> list[tuple[int, int]]:
    """Posiciones posibles de un bloque, al azar y con la tarde al final."""
    sitios = [
        (dia, franja)
        for dia in range(6)
        for franja in range(len(datos.FRANJAS) - largo + 1)
        # Sin cruzar el receso del mediodía (entre la franja 2 y la 3).
        if not franja <= 2 < franja + largo - 1
    ]
    rng.shuffle(sitios)
    return sorted(sitios, key=lambda s: s[1] + largo > 6)


def _asignar(
    plan: _Plan,
    ocup: _Ocupacion,
    candidatos: list[int],
    est: Estructura,
    rng: random.Random,
) -> None:
    """Elige docente, días, franjas y aulas sin cruces de docente, aula ni bloque."""
    clave = (plan.cohorte, plan.bloque) if plan.cohorte else None
    for docente in [plan.docente] if plan.docente is not None else candidatos:
        puestas: list[tuple[set[tuple[int, int]], set[tuple[int, int]]]] = []
        piezas: list[_Pieza] = []
        for pieza in plan.piezas:
            sitios = (
                [(pieza.dia, pieza.franja)]
                if pieza.dia >= 0
                else _sitios(pieza.largo, rng)
            )
            for dia, franja in sitios:
                celdas = {(dia, franja + k) for k in range(pieza.largo)}
                ocupadas = [ocup.docente[docente]]
                if clave:
                    ocupadas.append(ocup.bloque[clave])
                if any(celdas & o for o in ocupadas):
                    continue
                aula = pieza.aula or _aula_libre(pieza.tipo, celdas, ocup, est, rng)
                if aula is None or celdas & ocup.aula[aula]:
                    continue
                for conjunto in (*ocupadas, ocup.aula[aula]):
                    conjunto |= celdas
                    puestas.append((conjunto, celdas))
                piezas.append(replace(pieza, dia=dia, franja=franja, aula=aula))
                break
            else:
                break
        if len(piezas) == len(plan.piezas):
            plan.docente, plan.piezas = docente, piezas
            return
        for conjunto, celdas in puestas:
            conjunto -= celdas
    raise RuntimeError(f"Sin horario para {plan.periodo} {plan.curso.codigo}")


def _aula_libre(
    tipo: str,
    celdas: set[tuple[int, int]],
    ocup: _Ocupacion,
    est: Estructura,
    rng: random.Random,
) -> int | None:
    nombres = datos.LABORATORIOS if tipo == "L" else datos.AULAS
    inicio = rng.randrange(len(nombres))
    for k in range(len(nombres)):
        aula = est.aulas[nombres[(inicio + k) % len(nombres)]]
        if not celdas & ocup.aula[aula]:
            return aula
    return None


async def cargar(
    session: AsyncSession, est: Estructura, per: Personas, rng: random.Random
) -> Programacion:
    planes = _ofertas(est, per)
    _fijar(planes, est, per)
    villanueva = per.docentes[datos.VILLANUEVA]
    pool = [d for d in per.docentes.values() if d != villanueva]
    ocupacion: dict[str, _Ocupacion] = defaultdict(_Ocupacion)
    turno = 0
    # Primero lo fijo del lienzo, para que lo generado lo esquive.
    for plan in sorted(planes, key=lambda p: p.fija is None):
        sin_docente = plan.docente is None
        giro = turno % len(pool) if sin_docente else 0
        _asignar(plan, ocupacion[plan.periodo], pool[giro:] + pool[:giro], est, rng)
        turno += sin_docente

    resultado = await insertar(session, est, planes, datos.PERIODO_ACTUAL)
    por_curso: dict[tuple[str, int], list[SeccionSeed]] = defaultdict(list)
    for s in resultado:
        por_curso[(s.periodo, s.curso.id)].append(s)
    return Programacion(resultado, dict(por_curso))


async def insertar(
    session: AsyncSession, est: Estructura, planes: list[_Plan], actual: str
) -> list[SeccionSeed]:
    """Inserta las secciones, grupos y horarios de planes ya asignados, y los temas y el
    material del periodo `actual`. Devuelve las secciones en el orden de `planes`."""
    secciones = [
        Seccion(
            periodo_id=est.periodos[p.periodo].id,
            curso_id=p.curso.id,
            codigo=p.codigo,
            docente_id=p.docente,
            cupo=datos.CUPO,
            enlace_clase=p.enlace,
        )
        for p in planes
    ]
    session.add_all(secciones)
    await session.flush()

    grupos: list[tuple[int, str, int]] = []  # (índice del plan, código, cupo)
    for i, p in enumerate(planes):
        codigos = dict.fromkeys(z.grupo for z in p.piezas if z.grupo)
        grupos += [(i, c, math.ceil(datos.CUPO / len(codigos))) for c in codigos]
    filas_grupo = [
        Grupo(seccion_id=secciones[i].id, codigo=c, cupo=cupo) for i, c, cupo in grupos
    ]
    session.add_all(filas_grupo)
    await session.flush()
    id_grupo = {(i, c): g.id for (i, c, _), g in zip(grupos, filas_grupo, strict=True)}
    grupos_de: dict[int, dict[str, int]] = defaultdict(dict)
    for (i, c), g in id_grupo.items():
        grupos_de[i][c] = g

    horarios: list[tuple[int, _Pieza, Horario]] = []
    for i, p in enumerate(planes):
        for z in p.piezas:
            grupo = id_grupo[(i, z.grupo)] if z.grupo else None
            ini, fin = (
                datos.FRANJAS[z.franja][0],
                datos.FRANJAS[z.franja + z.largo - 1][1],
            )
            horarios.append(
                (
                    i,
                    z,
                    Horario(
                        seccion_id=None if grupo else secciones[i].id,
                        grupo_id=grupo,
                        tipo=z.tipo,
                        dia=z.dia + 1,
                        hora_inicio=ini,
                        hora_fin=fin,
                        aula_id=z.aula,
                    ),
                )
            )
    session.add_all(h for _, _, h in horarios)
    await session.flush()

    resultado = [
        SeccionSeed(
            s.id,
            p.periodo,
            p.curso,
            p.codigo,
            p.cohorte,
            p.bloque,
            grupos_de[i],
            [],
            p.fija,
        )
        for i, (s, p) in enumerate(zip(secciones, planes, strict=True))
    ]
    for i, z, h in horarios:
        resultado[i].bloques.append(
            BloqueSeed(
                h.id,
                z.tipo,
                z.dia,
                z.franja,
                z.largo,
                h.hora_inicio,
                h.grupo_id,
                z.asistencia,
            )  # fmt: skip
        )
    await _temas_y_material(session, est.periodos[actual], resultado)
    return resultado


def _instante(fecha: date, hora: time) -> datetime:
    return datetime.combine(fecha, hora, LIMA)


async def _temas_y_material(
    session: AsyncSession, actual: PeriodoSeed, secciones: list[SeccionSeed]
) -> None:
    """Temas del periodo en curso y, en las secciones del lienzo, enlaces y grabaciones."""
    hoy_ = hoy()
    temas, material = [], []
    for s in (s for s in secciones if s.periodo == actual.codigo):
        propios = datos.TEMAS.get(s.curso.codigo)
        for semana in range(1, 17):
            tema = (
                propios[semana - 1] if propios else f"Contenidos de la semana {semana}"
            )
            if semana % 4 and tema:  # las semanas 4, 8, 12 y 16 no llevan tema
                temas.append({"seccion_id": s.id, "semana": semana, "tema": tema})
        if s.fija is None:
            continue
        dia = next(b.dia for b in s.bloques if b.tipo == "T")
        semana_actual = (hoy_ - actual.inicio).days // 7 + 1
        for semana in range(1, 17):
            fecha = actual.inicio + timedelta(weeks=semana - 1, days=dia)
            # Una grabación por cada clase impar ya dictada, y la de la semana en curso.
            if fecha < hoy_ and (semana % 2 or semana == semana_actual):
                mes = datos.MESES[fecha.month - 1]
                titulo = f"Grabación de la clase del {fecha.day} {mes}"
                material.append(
                    {
                        "seccion_id": s.id,
                        "semana": semana,
                        "tipo": "grabacion",
                        "titulo": titulo,
                        "url": f"https://example.com/grabaciones/{s.id}/{semana}",
                        "publicado_en": _instante(fecha, time(18, 0)),
                    }
                )
        enlace = datos.ENLACES.get(s.curso.codigo)
        if enlace:
            material.append(
                {
                    "seccion_id": s.id,
                    "semana": enlace[0],
                    "tipo": "enlace",
                    "titulo": enlace[1],
                    "url": f"https://example.com/material/{s.curso.codigo.lower()}",
                    "publicado_en": _instante(actual.inicio, time(8, 0)),
                }
            )
    await session.execute(insert(TemaSemana), temas)
    if material:  # sin secciones del lienzo no hay grabaciones ni enlaces
        await session.execute(insert(Material), material)
