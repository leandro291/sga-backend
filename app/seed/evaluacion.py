"""Unidades, evaluaciones, notas, actas y asistencia (tarea 7, decisiones 13 y 14)."""

import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from math import ceil, floor

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA, hoy
from app.modules.asistencia.models import Asistencia
from app.modules.evaluacion.models import Acta, Calificacion, Evaluacion, Unidad
from app.seed import datos
from app.seed.estructura import Estructura
from app.seed.matricula import Inscripcion
from app.seed.programacion import BloqueSeed, Programacion, SeccionSeed


def _nota(
    insc: Inscripcion,
    unidad: int,
    pasado: bool,
    vencida: bool,
    u4_en_curso: bool,
    nivel: int,
    rng: random.Random,
) -> int | None:
    """La nota de una evaluación, o None si todavía no la tiene."""
    s, a = insc.seccion, insc.alumno
    if a.codigo == datos.ALEJANDRA:
        if pasado:
            return datos.NOTAS_FINALES_ALEJANDRA[s.curso.codigo]
        if vencida and s.fija and s.fija.notas_alejandra and unidad <= 3:
            return s.fija.notas_alejandra[unidad - 1]
    elif a.fijo and (s.curso.codigo, s.codigo, s.periodo) == (
        "ISEE504",
        "02S",
        "2026B",
    ):
        u123, u4 = a.fijo
        if vencida and unidad <= 3:
            return u123[unidad - 1]
        if unidad == 4 and u4_en_curso and u4 is not None:  # sin publicar
            return u4
    if not vencida:
        return None
    ruido = rng.randint(-2, 2)
    return max(11, min(20, nivel + ruido)) if pasado else max(5, min(20, nivel + ruido))


def _empieza(inicio: date, b: BloqueSeed, semana: int) -> datetime:
    """Comienzo de la clase de un bloque en una semana (`inicio`: el del periodo)."""
    fecha = inicio + timedelta(weeks=semana - 1, days=b.dia)
    return datetime.combine(fecha, b.inicio, LIMA)


def _ultima_empezada(
    s: SeccionSeed, inicio: date, ahora: datetime
) -> tuple[int, int] | None:
    """`(horario, semana)` de la última sesión que ya empezó de las secciones del
    docente de la demo: queda sin marcas para que tenga una `pendiente` (7.1)."""
    if s.fija is None or s.fija.docente != datos.VILLANUEVA:
        return None
    empezadas = [
        (empieza, b.id, semana)
        for b in s.bloques
        for semana in range(1, 17)
        if (empieza := _empieza(inicio, b, semana)) <= ahora
    ]
    return max(empezadas)[1:] if empezadas else None


def _notas_del_podio(inscripciones: list[Inscripcion]) -> dict[tuple[str, str], int]:
    """`(código, periodo)` → la nota final de todos los cursos de los demás alumnos de
    la cohorte de Alejandra, para que ella quede en su puesto (`PUESTOS_ALEJANDRA`). Los
    que van delante sacan un entero mayor que el promedio ponderado de ella y el resto,
    uno menor (aprobatorio): nadie empata con ella."""
    otros = sorted(
        {
            i.alumno.codigo
            for i in inscripciones
            if i.alumno.cohorte == "2024B" and i.alumno.codigo != datos.ALEJANDRA
        }
    )
    fijas: dict[tuple[str, str], int] = {}
    for periodo, puesto in datos.PUESTOS_ALEJANDRA.items():
        suyas = [
            i
            for i in inscripciones
            if i.alumno.codigo == datos.ALEJANDRA and i.seccion.periodo == periodo
        ]
        creditos = sum(i.seccion.curso.creditos for i in suyas)
        suma = sum(
            datos.NOTAS_FINALES_ALEJANDRA[i.seccion.curso.codigo]
            * i.seccion.curso.creditos
            for i in suyas
        )
        propio = (Decimal(suma) / creditos).quantize(Decimal("0.01"), ROUND_HALF_UP)
        delante = list(range(floor(propio) + 1, 21))  # mayores que su promedio
        detras = list(range(11, ceil(propio)))  # menores que su promedio
        for n, codigo in enumerate(otros):
            lista = delante if n < puesto - 1 else detras
            fijas[codigo, periodo] = lista[n % len(lista)]
    return fijas


async def cargar(
    session: AsyncSession,
    est: Estructura,
    prog: Programacion,
    inscripciones: list[Inscripcion],
    rng: random.Random,
) -> None:
    hoy_ = hoy()
    # Instante de referencia: lo que empezó antes ya pasó (decisión 5).
    ahora = datetime.combine(hoy_, datos.HORA_REFERENCIA, LIMA)
    iniciadas = [s for s in prog.secciones if est.periodos[s.periodo].inicio <= hoy_]

    ids_iniciadas = {s.id for s in iniciadas}
    unidades = [
        Unidad(
            seccion_id=s.id,
            numero=u,
            nombre=datos.UNIDADES_ISEE504[u - 1]
            if s.curso.codigo == "ISEE504"
            else f"Unidad {u}",
        )
        for s in iniciadas
        for u in range(1, 5)
    ]
    session.add_all(unidades)
    await session.flush()

    def vencida(s: SeccionSeed, unidad: int) -> bool:
        return est.periodos[s.periodo].fin_unidad[unidad] < hoy_

    evaluaciones: list[tuple[SeccionSeed, int, Evaluacion]] = []
    for s in iniciadas:
        formula = datos.FORMULA_LIENZO if s.fija else datos.FORMULA_GENERAL
        for codigo, nombre, peso, unidad in formula:
            limite = est.periodos[s.periodo].fin_unidad[unidad]
            publicada = datetime.combine(limite, time(18, 0), LIMA)
            evaluaciones.append(
                (
                    s,
                    unidad,
                    Evaluacion(
                        seccion_id=s.id,
                        codigo=codigo,
                        nombre=nombre,
                        peso=peso,
                        unidad_numero=unidad,
                        publicada_en=publicada if vencida(s, unidad) else None,
                    ),
                )
            )
    session.add_all(e for _, _, e in evaluaciones)
    await session.flush()
    por_seccion: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for s, unidad, e in evaluaciones:
        por_seccion[s.id].append((unidad, e.id))

    del_podio = _notas_del_podio(inscripciones)
    notas, asistencias = [], []
    for insc in (i for i in inscripciones if i.seccion.id in ids_iniciadas):
        s = insc.seccion
        pasado = vencida(s, 4)
        nivel = rng.randint(12, 17) if pasado else rng.randint(8, 17)
        semana_actual = (hoy_ - est.periodos[s.periodo].inicio).days // 7 + 1
        u4_en_curso = 13 <= semana_actual <= 16 and not pasado
        for unidad, evaluacion_id in por_seccion[s.id]:
            vigente = vencida(s, unidad)
            nota = _nota(insc, unidad, pasado, vigente, u4_en_curso, nivel, rng)
            if (fija := del_podio.get((insc.alumno.codigo, s.periodo))) is not None:
                nota = fija if nota is not None else None
            if nota is not None:
                notas.append(
                    {
                        "evaluacion_id": evaluacion_id,
                        "detalle_id": insc.detalle_id,
                        "nota": Decimal(nota),
                    }
                )
        inicio = est.periodos[s.periodo].inicio
        pendiente = _ultima_empezada(s, inicio, ahora)
        for bloque in s.bloques:
            for semana in range(1, 17):
                empieza = _empieza(inicio, bloque, semana)
                if empieza >= ahora:
                    break
                if insc.alumno.codigo == datos.ALEJANDRA and bloque.asistencia:
                    marcas = bloque.asistencia
                    estado = marcas[semana - 1] if semana <= len(marcas) else "A"
                    estado = estado.replace("*", "A")
                else:
                    sorteo = rng.random()
                    estado = (
                        "A" if sorteo < 0.90 else "T" if sorteo < 0.94
                        else "F" if sorteo < 0.98 else "J"
                    )  # fmt: skip
                # Se salta después del sorteo: así no corre la secuencia del `rng`.
                if (bloque.id, semana) == pendiente:
                    continue
                asistencias.append(
                    {
                        "horario_id": bloque.id,
                        "semana": semana,
                        "detalle_id": insc.detalle_id,
                        "estado": estado,
                        "registrada_en": empieza,
                    }
                )
    await session.execute(insert(Calificacion), notas)
    await session.execute(insert(Asistencia), asistencias)

    session.add_all(
        Acta(
            seccion_id=s.id,
            cerrada_en=datetime.combine(
                est.periodos[s.periodo].fin_unidad[4], time(23, 59), LIMA
            ),
            cerrada_por=None,
        )
        for s in iniciadas
        if vencida(s, 4)
    )
