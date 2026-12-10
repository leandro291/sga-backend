"""Ensambla lo que ve el docente. Va aquí y no en `programacion`: esta no puede importar
`evaluacion` (nombres de unidad) y `evaluacion` sí importa `programacion`,
`planes_estudio` e `identidad`."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import hoy
from app.modules.evaluacion.models import Unidad
from app.modules.evaluacion.schemas import (
    MaterialDocente,
    MaterialSemana,
    PeriodoDocente,
    SeccionMaterial,
    SemanaDocente,
    SilaboDocente,
    UnidadDocente,
)
from app.modules.identidad import service as identidad
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion import service as programacion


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

    semana_actual = (hoy() - periodo.inicio).days // 7 + 1

    def semana(s_id: int, numero: int) -> SemanaDocente:
        desde = periodo.inicio + timedelta(weeks=numero - 1)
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

    return MaterialDocente(
        periodo=PeriodoDocente(
            codigo=periodo.codigo, inicio=periodo.inicio, fin=periodo.fin
        ),
        semana_actual=semana_actual if 1 <= semana_actual <= 16 else None,
        docente=docente,
        secciones=[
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
        ],
    )
