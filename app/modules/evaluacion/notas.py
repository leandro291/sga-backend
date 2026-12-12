"""Las notas de una sección (RF-22 y RF-47): lo que el docente registra por evaluación y
alumno, y su Excel. Solo se edita la unidad **vigente** por calendario (regla 11), y
mientras no esté publicada."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.excel import generar_xlsx
from app.core.fecha import hoy
from app.modules.auditoria import service as auditoria
from app.modules.evaluacion import actas, formula
from app.modules.evaluacion import service as evaluacion
from app.modules.evaluacion.models import Calificacion, Evaluacion, Unidad
from app.modules.identidad import service as identidad
from app.modules.matricula import service as matricula
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion import service as programacion

_CENTESIMAS = Decimal("0.01")
_ID = 2**63 - 1


class EvaluacionDeNotas(BaseModel):
    codigo: str
    nombre: str
    unidad: int
    peso: int
    editable: bool


class UnidadDeNotas(BaseModel):
    numero: int
    limite: date | None
    publicada: bool
    publicada_en: datetime | None
    vencida: bool
    # Celdas (alumno por evaluación) sin nota: el front avisa antes de publicar.
    notas_faltantes: int


class AlumnoDeNotas(BaseModel):
    detalle_id: int
    codigo: str
    nombre: str
    # Por código de evaluación; `None` = sin nota.
    notas: dict[str, float | None]
    prom_final: int | None


class ResumenDeNotas(BaseModel):
    alumnos: int
    # Las notas de las evaluaciones editables que ya están y las que se esperan.
    registradas: int
    esperadas: int


class RegistroDeNotas(BaseModel):
    evaluaciones: list[EvaluacionDeNotas]
    # Vencida la U4 (regla 6) nada se edita ni se publica.
    acta_cerrada: bool
    unidades: list[UnidadDeNotas]
    resumen: ResumenDeNotas
    alumnos: list[AlumnoDeNotas]


class NotaNueva(BaseModel):
    detalle_id: int = Field(ge=1, le=_ID)
    codigo: str
    # Rango y decimales se validan en `guardar_notas`, para responder con un texto.
    nota: Decimal | None


class NotasNuevas(BaseModel):
    notas: list[NotaNueva] = Field(max_length=5000)


class NotaInvalida(Exception):
    """Una celda no es una nota: valor, evaluación o alumno."""


class NotaBloqueada(Exception):
    """La celda no es de la unidad vigente, o esa unidad ya está publicada."""


async def registro_de_notas(
    session: AsyncSession, persona_id: int, seccion_id: int
) -> RegistroDeNotas:
    """Las notas de una sección del docente. `SinPermiso` si no existe o es ajena."""
    seccion = await programacion.seccion_del_docente(session, persona_id, seccion_id)
    await actas.cerrar_actas_vencidas(session, seccion_id)
    evaluaciones = await formula.evaluaciones_de(session, seccion_id)
    limites = await programacion.fechas_limite(session, seccion.periodo_id)
    publicadas = _publicadas(evaluaciones)
    abierta = _unidad_abierta(publicadas, limites)
    hoy_ = hoy()
    con_promedio = await evaluacion.alumnos_con_notas(session, persona_id, seccion_id)
    filas = await session.execute(
        select(
            Calificacion.detalle_id, Calificacion.evaluacion_id, Calificacion.nota
        ).where(Calificacion.evaluacion_id.in_([e.id for e in evaluaciones]))
    )
    notas = {(detalle, i): nota for detalle, i, nota in filas}
    editables = [e for e in evaluaciones if e.unidad_numero == abierta]
    alumnos = [
        AlumnoDeNotas(
            detalle_id=a.detalle_id,
            codigo=a.codigo,
            nombre=a.nombre,
            notas={
                e.codigo: _a_float(notas.get((a.detalle_id, e.id)))
                for e in evaluaciones
            },
            prom_final=a.promedio,
        )
        for a in con_promedio.alumnos
    ]
    return RegistroDeNotas(
        acta_cerrada=await actas.acta_cerrada(session, seccion_id),
        evaluaciones=[
            EvaluacionDeNotas(
                codigo=e.codigo,
                nombre=e.nombre,
                unidad=e.unidad_numero,
                peso=e.peso,
                editable=e.unidad_numero == abierta,
            )
            for e in evaluaciones
        ],
        unidades=[
            UnidadDeNotas(
                numero=n,
                limite=limites.get(n),
                publicada=bool(publicadas.get(n)),
                publicada_en=publicadas.get(n),
                vencida=n in limites and limites[n] < hoy_,
                notas_faltantes=sum(
                    a.notas[e.codigo] is None
                    for a in alumnos
                    for e in evaluaciones
                    if e.unidad_numero == n
                ),
            )
            for n in range(1, 5)
        ],
        resumen=ResumenDeNotas(
            alumnos=len(alumnos),
            registradas=sum(
                a.notas[e.codigo] is not None for a in alumnos for e in editables
            ),
            esperadas=len(alumnos) * len(editables),
        ),
        alumnos=alumnos,
    )


def _unidad_abierta(
    publicadas: dict[int, datetime | None], limites: dict[int, date]
) -> int | None:
    """La única unidad que se edita: la vigente, si no tiene evaluaciones publicadas."""
    vigente = formula.unidad_vigente(limites)
    if vigente is None or publicadas[vigente]:
        return None
    return vigente


def _publicadas(evaluaciones: list[Evaluacion]) -> dict[int, datetime | None]:
    """Por unidad, cuándo se publicó (la última evaluación publicada) o `None`."""
    return {
        n: max(
            (
                e.publicada_en
                for e in evaluaciones
                if e.unidad_numero == n and e.publicada_en
            ),
            default=None,
        )
        for n in range(1, 5)
    }


def _a_float(nota: Decimal | None) -> float | None:
    return None if nota is None else float(nota)


def _es_nota(nota: Decimal) -> bool:
    """De 0 a 20 con hasta 2 decimales."""
    try:
        return (
            nota.is_finite() and 0 <= nota <= 20 and nota == nota.quantize(_CENTESIMAS)
        )
    except InvalidOperation:  # más de 28 dígitos
        return False


def _validar(nuevas: NotasNuevas) -> dict[tuple[int, str], Decimal | None]:
    """`{(detalle_id, código): nota}` en el orden recibido, o `NotaInvalida`."""
    celdas: dict[tuple[int, str], Decimal | None] = {}
    for n in nuevas.notas:
        if n.nota is not None and not _es_nota(n.nota):
            raise NotaInvalida("La nota debe ser de 0 a 20, con hasta 2 decimales.")
        if (n.detalle_id, n.codigo) in celdas:
            raise NotaInvalida("Hay una nota repetida.")
        celdas[n.detalle_id, n.codigo] = (
            None if n.nota is None else n.nota.quantize(_CENTESIMAS)
        )
    return celdas


async def guardar_notas(
    session: AsyncSession, persona_id: int, seccion_id: int, nuevas: NotasNuevas
) -> RegistroDeNotas:
    """Aplica las celdas en una transacción, con una entrada de auditoría si algo
    cambió. Errores: `SinPermiso`, `NotaInvalida` y `NotaBloqueada`; con cualquiera,
    nada cambia."""
    seccion = await programacion.seccion_del_docente(session, persona_id, seccion_id)
    celdas = _validar(nuevas)
    # Dos guardados (o una publicación, 6.3) a la vez: el segundo espera y relee.
    await session.execute(
        select(Unidad.numero)
        .where(Unidad.seccion_id == seccion_id)
        .order_by(Unidad.numero)
        .with_for_update()
    )
    evaluaciones = await formula.evaluaciones_de(session, seccion_id)
    por_codigo = {e.codigo: e for e in evaluaciones}
    if not {c for _, c in celdas} <= por_codigo.keys():
        raise NotaInvalida("Hay una evaluación que no existe.")
    alumnos = {
        a.detalle_id for a in await matricula.alumnos_de_seccion(session, seccion_id)
    }
    if not {d for d, _ in celdas} <= alumnos:
        raise NotaInvalida("Hay un alumno que no es de esta sección.")
    limites = await programacion.fechas_limite(session, seccion.periodo_id)
    abierta = _unidad_abierta(_publicadas(evaluaciones), limites)
    if any(por_codigo[c].unidad_numero != abierta for _, c in celdas):
        raise NotaBloqueada(
            "Solo se editan las notas de la unidad vigente si no está publicada."
        )

    actuales = {
        (f.detalle_id, f.evaluacion_id): f
        for f in await session.scalars(
            select(Calificacion).where(
                Calificacion.evaluacion_id.in_([por_codigo[c].id for _, c in celdas]),
                Calificacion.detalle_id.in_([d for d, _ in celdas]),
            )
        )
    }
    antes: list[dict[str, int | str | None]] = []
    despues: list[dict[str, int | str | None]] = []
    for (detalle, codigo), nota in celdas.items():
        evaluacion_id = por_codigo[codigo].id
        fila = actuales.get((detalle, evaluacion_id))
        previa = None if fila is None else fila.nota
        if previa == nota:
            continue
        if nota is None:
            if fila is not None:
                await session.delete(fila)
        elif fila is None:
            session.add(
                Calificacion(evaluacion_id=evaluacion_id, detalle_id=detalle, nota=nota)
            )
        else:
            fila.nota = nota
        antes.append(_para_auditar(detalle, codigo, previa))
        despues.append(_para_auditar(detalle, codigo, nota))
    if antes:
        await auditoria.registrar(
            session,
            usuario_id=await identidad.usuario_id_de(session, persona_id),
            accion="actualizar",
            tabla="seccion",
            registro_id=seccion_id,
            cambios={"notas": {"antes": antes, "despues": despues}},
        )
        await session.commit()
    return await registro_de_notas(session, persona_id, seccion_id)


def _para_auditar(
    detalle: int, codigo: str, nota: Decimal | None
) -> dict[str, int | str | None]:
    """La nota como texto: `Decimal` no es JSON."""
    return {
        "detalle_id": detalle,
        "codigo": codigo,
        "nota": None if nota is None else str(nota.quantize(_CENTESIMAS)),
    }


async def notas_xlsx(
    session: AsyncSession, persona_id: int, seccion_id: int
) -> tuple[bytes, str]:
    """El Excel de las notas de una sección y su nombre de archivo. `SinPermiso` si no
    existe o es ajena."""
    registro = await registro_de_notas(session, persona_id, seccion_id)
    seccion = await programacion.seccion_del_docente(session, persona_id, seccion_id)
    curso = (await planes_estudio.codigos_de_cursos(session, [seccion.curso_id]))[
        seccion.curso_id
    ]
    columnas = [
        "N.º",
        "Código",
        "Apellidos y nombres",
        *(f"{e.codigo} ({e.peso} %)" for e in registro.evaluaciones),
        "PROM FINAL",
    ]
    filas = [
        [i, a.codigo, a.nombre, *a.notas.values(), a.prom_final]
        for i, a in enumerate(registro.alumnos, start=1)
    ]
    return generar_xlsx(
        "Notas", columnas, filas
    ), f"Notas_{curso}_{seccion.codigo}.xlsx"
