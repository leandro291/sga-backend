"""Ensambla el material (del docente y del estudiante) y lo que el docente ve de sus
alumnos. Va aquí y no en `programacion`: esta no puede importar `evaluacion` (nombres
de unidad) y `evaluacion` sí importa `programacion`, `matricula`, `planes_estudio` e
`identidad`."""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import hoy
from app.modules.evaluacion.models import Calificacion, Evaluacion, Unidad
from app.modules.evaluacion.schemas import (
    AlumnoConNotas,
    MaterialDocente,
    MaterialEstudiante,
    MaterialSemana,
    NotasDeSeccion,
    PeriodoDocente,
    SeccionDocente,
    SeccionesDocente,
    SeccionEstudiante,
    SeccionMaterial,
    SemanaDocente,
    SilaboDocente,
    UnidadDocente,
    UnidadNota,
)
from app.modules.identidad import service as identidad
from app.modules.matricula import service as matricula
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion import service as programacion
from app.modules.programacion.schemas import SeccionDictada

_CENTESIMAS = Decimal("0.01")
_ENTERO = Decimal(1)
_DECIMA = Decimal("0.1")


async def material_del_docente(
    session: AsyncSession, persona_id: int
) -> MaterialDocente:
    """Sus secciones del periodo en curso, por código de curso y de sección, con sílabo,
    las 16 semanas (tema y material) y los nombres de las 4 unidades. Solo lee."""
    docente = (await identidad.nombres_de_docentes(session, [persona_id]))[persona_id]
    actual = await programacion.periodo_actual(session)
    if actual is None:
        return MaterialDocente(
            periodo=None, semana_actual=None, docente=docente, secciones=[]
        )
    (periodo,) = await programacion.periodos_por_id(session, [actual.id])
    secciones = await programacion.secciones_del_docente(
        session, persona_id, periodo.id
    )
    return MaterialDocente(
        periodo=PeriodoDocente(
            codigo=periodo.codigo, inicio=periodo.inicio, fin=periodo.fin
        ),
        semana_actual=_semana_actual(periodo.inicio),
        docente=docente,
        secciones=await _secciones_con_material(session, periodo.inicio, secciones),
    )


async def material_del_estudiante(
    session: AsyncSession, persona_id: int
) -> MaterialEstudiante:
    """Las secciones de su matrícula completada del periodo en curso, por código de
    curso, cada una con su docente, sílabo y 16 semanas. Solo lee."""
    actual = await programacion.periodo_actual(session)
    if actual is None:
        return MaterialEstudiante(periodo=None, semana_actual=None, secciones=[])
    (periodo,) = await programacion.periodos_por_id(session, [actual.id])
    secciones = await programacion.secciones_por_id(
        session,
        await matricula.secciones_matriculadas(session, persona_id, periodo.id),
    )
    docentes = await identidad.nombres_de_docentes(
        session, [s.docente_id for s in secciones]
    )
    de_seccion = {s.id: docentes[s.docente_id] for s in secciones}
    return MaterialEstudiante(
        periodo=PeriodoDocente(
            codigo=periodo.codigo, inicio=periodo.inicio, fin=periodo.fin
        ),
        semana_actual=_semana_actual(periodo.inicio),
        secciones=[
            SeccionEstudiante(docente=de_seccion[s.id], **s.model_dump())
            for s in await _secciones_con_material(session, periodo.inicio, secciones)
        ],
    )


def _semana_actual(inicio: date) -> int | None:
    """La semana de clases de hoy (1 a 16), o `None` fuera de ellas."""
    numero = (hoy() - inicio).days // 7 + 1
    return numero if 1 <= numero <= 16 else None


async def _secciones_con_material(
    session: AsyncSession, inicio: date, secciones: list[SeccionDictada]
) -> list[SeccionMaterial]:
    """Esas secciones, por código de curso y de sección, con sílabo, las 16 semanas
    contadas desde `inicio` y los nombres de las 4 unidades."""
    ids = [s.id for s in secciones]
    codigos = await planes_estudio.codigos_de_cursos(
        session, [s.curso_id for s in secciones]
    )
    nombres = await planes_estudio.nombres_de_cursos(
        session, [s.curso_id for s in secciones]
    )
    temas = await programacion.temas_de_secciones(session, ids)
    materiales = await programacion.material_de_secciones(session, ids)
    unidades: dict[int, dict[int, str]] = {}
    filas = await session.execute(
        select(Unidad.seccion_id, Unidad.numero, Unidad.nombre).where(
            Unidad.seccion_id.in_(ids)
        )
    )
    for seccion_id, numero, nombre in filas:
        unidades.setdefault(seccion_id, {})[numero] = nombre

    def semana(s_id: int, numero: int) -> SemanaDocente:
        desde = inicio + timedelta(weeks=numero - 1)
        return SemanaDocente(
            numero=numero,
            desde=desde,
            hasta=desde + timedelta(days=5),
            tema=temas.get(s_id, {}).get(numero),
            material=[
                MaterialSemana.model_validate(m.model_dump())
                for m in materiales
                if m.seccion_id == s_id and m.semana == numero
            ],
        )

    def silabo(s_id: int) -> SilaboDocente | None:
        propio = next(
            (m for m in materiales if m.seccion_id == s_id and m.tipo == "silabo"), None
        )
        return SilaboDocente.model_validate(propio.model_dump()) if propio else None

    return [
        SeccionMaterial(
            id=s.id,
            curso_codigo=codigos[s.curso_id],
            curso_nombre=nombres[s.curso_id],
            seccion=s.codigo,
            silabo=silabo(s.id),
            unidades=[
                UnidadDocente(
                    numero=n, nombre=unidades.get(s.id, {}).get(n, f"Unidad {n}")
                )
                for n in range(1, 5)
            ],
            semanas=[semana(s.id, n) for n in range(1, 17)],
        )
        for s in sorted(secciones, key=lambda s: (codigos[s.curso_id], s.codigo))
    ]


async def selector_de_secciones(
    session: AsyncSession, persona_id: int
) -> SeccionesDocente:
    """Sus secciones del periodo en curso, por código de curso y de sección, con los
    alumnos (matrícula `completado`) y los días de clase. Sin periodo en curso:
    vacío."""
    actual = await programacion.periodo_actual(session)
    if actual is None:
        return SeccionesDocente(periodo=None, secciones=[])
    (periodo,) = await programacion.periodos_por_id(session, [actual.id])
    secciones = await programacion.secciones_del_docente(
        session, persona_id, periodo.id
    )
    ids = [s.id for s in secciones]
    cursos = [s.curso_id for s in secciones]
    codigos = await planes_estudio.codigos_de_cursos(session, cursos)
    nombres = await planes_estudio.nombres_de_cursos(session, cursos)
    alumnos = await matricula.contar_alumnos(session, ids)
    dias = await programacion.dias_de_secciones(session, ids)
    return SeccionesDocente(
        periodo=PeriodoDocente(
            codigo=periodo.codigo, inicio=periodo.inicio, fin=periodo.fin
        ),
        secciones=[
            SeccionDocente(
                id=s.id,
                curso_codigo=codigos[s.curso_id],
                curso_nombre=nombres[s.curso_id],
                seccion=s.codigo,
                alumnos=alumnos[s.id],
                dias=dias[s.id],
            )
            for s in sorted(secciones, key=lambda s: (codigos[s.curso_id], s.codigo))
        ],
    )


def _nota_de_unidad(
    evaluaciones: list[tuple[int, int, bool]],
    notas: dict[int, Decimal],
    *,
    vencida: bool,
) -> Decimal | None:
    """`Σ(peso·nota) / Σ(peso)` de las evaluaciones de la unidad (`id`, peso y si está
    publicada), o `None` si no hay o falta alguna nota. En una unidad vencida, una
    evaluación sin publicar deja la unidad en blanco (reglas 10 y 11)."""
    if not evaluaciones or any(i not in notas for i, _, _ in evaluaciones):
        return None
    if vencida and not all(publicada for _, _, publicada in evaluaciones):
        return None
    pesos = sum(peso for _, peso, _ in evaluaciones)
    suma = sum((peso * notas[i] for i, peso, _ in evaluaciones), Decimal(0))
    return (suma / pesos).quantize(_CENTESIMAS, ROUND_HALF_UP)


def _valor(
    nota: Decimal | None, nota_unidad: Decimal | None, publicada: bool
) -> Decimal:
    """Lo que aporta una evaluación al promedio de una unidad que cuenta: su nota, o 0
    si la unidad quedó en blanco o la unidad está publicada y a ella le falta."""
    if nota is not None and (nota_unidad is not None or publicada):
        return nota
    return Decimal(0)


def _promedio(evaluaciones: list[tuple[int, Decimal]]) -> int | None:
    """`Σ(peso·nota) / Σ(peso)` de las evaluaciones (peso, nota) de las unidades que
    cuentan, entero, mitad hacia arriba (regla 10)."""
    if not evaluaciones:
        return None
    pesos = sum(peso for peso, _ in evaluaciones)
    suma = sum((peso * nota for peso, nota in evaluaciones), Decimal(0))
    return int((suma / pesos).quantize(_ENTERO, ROUND_HALF_UP))


def _parcial(promedios: list[int]) -> float | None:
    """Media de los promedios de quienes lo tienen, a 1 decimal, mitad hacia arriba."""
    if not promedios:
        return None
    media = Decimal(sum(promedios)) / len(promedios)
    return float(media.quantize(_DECIMA, ROUND_HALF_UP))


async def _notas_de_detalles(
    session: AsyncSession, periodo_id: int, seccion_de_detalle: dict[int, int]
) -> dict[int, tuple[dict[int, Decimal | None], int | None]]:
    """Por `detalle_id`, la nota de cada unidad (1 a 4) y el promedio entero de su curso
    (`None` si no tiene evaluaciones), con consultas por lote. Una unidad no vencida
    cuenta su nota si existe, publicada o no; una vencida sin publicar queda en blanco
    y cuenta 0; una publicada con notas faltantes las cuenta 0 (reglas 10 y 11)."""
    limites = await programacion.fechas_limite(session, periodo_id)
    vencida = {n: n in limites and limites[n] < hoy() for n in range(1, 5)}

    evaluaciones: dict[int, dict[int, list[tuple[int, int, bool]]]] = {}
    filas = await session.execute(
        select(
            Evaluacion.seccion_id,
            Evaluacion.id,
            Evaluacion.unidad_numero,
            Evaluacion.peso,
            Evaluacion.publicada_en.is_not(None),
        ).where(Evaluacion.seccion_id.in_(set(seccion_de_detalle.values())))
    )
    for seccion_id, evaluacion_id, unidad, peso, publicada in filas:
        evaluaciones.setdefault(seccion_id, {}).setdefault(unidad, []).append(
            (evaluacion_id, peso, publicada)
        )
    notas: dict[int, dict[int, Decimal]] = {}
    filas = await session.execute(
        select(
            Calificacion.detalle_id, Calificacion.evaluacion_id, Calificacion.nota
        ).where(Calificacion.detalle_id.in_(seccion_de_detalle))
    )
    for detalle_id, evaluacion_id, nota in filas:
        notas.setdefault(detalle_id, {})[evaluacion_id] = nota

    resultado: dict[int, tuple[dict[int, Decimal | None], int | None]] = {}
    for detalle_id, seccion_id in seccion_de_detalle.items():
        de_seccion = evaluaciones.get(seccion_id, {})
        propias = notas.get(detalle_id, {})
        publicada = {
            n: any(p for _, _, p in de_seccion.get(n, [])) for n in range(1, 5)
        }
        por_unidad = {
            n: _nota_de_unidad(de_seccion.get(n, []), propias, vencida=vencida[n])
            for n in range(1, 5)
        }
        # Cuentan las unidades con nota, las vencidas y las publicadas; en blanco vale 0
        # (en una publicada, solo la nota que falta).
        cuentan = [
            (peso, _valor(propias.get(i), nota, publicada[n]))
            for n, nota in por_unidad.items()
            if nota is not None or vencida[n] or publicada[n]
            for i, peso, _ in de_seccion.get(n, [])
        ]
        resultado[detalle_id] = (por_unidad, _promedio(cuentan))
    return resultado


async def promedios_finales(
    session: AsyncSession, periodo_id: int, seccion_de_detalle: dict[int, int]
) -> dict[int, int | None]:
    """El promedio final entero de cada `detalle_id` en su sección (regla 10), el mismo
    de `alumnos_con_notas`; `None` si el curso no tiene evaluaciones. Solo lee."""
    notas = await _notas_de_detalles(session, periodo_id, seccion_de_detalle)
    return {detalle_id: promedio for detalle_id, (_, promedio) in notas.items()}


async def alumnos_con_notas(
    session: AsyncSession, persona_id: int, seccion_id: int
) -> NotasDeSeccion:
    """Los alumnos de una sección del docente con la nota de cada unidad (U1 a U4), su
    promedio y la media de los promedios. Solo lee. Una unidad no vencida muestra y
    cuenta su nota si existe, publicada o no; una vencida sin publicar queda en blanco
    y cuenta 0; una publicada con notas faltantes las cuenta 0. `SinPermiso` si la
    sección no existe o es ajena."""
    seccion = await programacion.seccion_del_docente(session, persona_id, seccion_id)
    alumnos = await matricula.alumnos_de_seccion(session, seccion_id)
    notas = await _notas_de_detalles(
        session, seccion.periodo_id, {a.detalle_id: seccion_id for a in alumnos}
    )
    resultado = [
        AlumnoConNotas(
            detalle_id=a.detalle_id,
            grupo_id=a.grupo_id,
            codigo=a.codigo,
            nombre=a.nombre,
            unidades=[
                UnidadNota(numero=n, nota=None if nota is None else float(nota))
                for n, nota in notas[a.detalle_id][0].items()
            ],
            promedio=notas[a.detalle_id][1],
        )
        for a in alumnos
    ]
    promedios = [a.promedio for a in resultado if a.promedio is not None]
    return NotasDeSeccion(
        promedio_parcial=_parcial(promedios),
        alumnos=resultado,
    )
