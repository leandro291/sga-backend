"""La fórmula del promedio final de una sección (RF-21): qué evaluaciones del catálogo
tiene y cuánto pesa cada una. Una unidad **cerrada** (vencida o con alguna evaluación
publicada) no cambia."""

from typing import NamedTuple

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import hoy
from app.modules.auditoria import service as auditoria
from app.modules.evaluacion.models import Calificacion, Evaluacion, Unidad
from app.modules.identidad import service as identidad
from app.modules.programacion import service as programacion


class _Tipo(NamedTuple):
    nombre: str
    unidad: int
    obligatoria: bool = False


# El orden es el de la tabla del docente.
CATALOGO: dict[str, _Tipo] = {
    **{
        f"P1U{u}": _Tipo(f"Práctica calificada 1 · Unidad {u}", u, True)
        for u in range(1, 5)
    },
    "EP": _Tipo("Examen parcial", 2),
    "EF": _Tipo("Examen final", 4),
    "IF": _Tipo("Investigación formativa", 4),
    "RS": _Tipo("Responsabilidad social", 4),
}
_ORDEN = list(CATALOGO)


class EvaluacionDeFormula(BaseModel):
    codigo: str
    nombre: str
    unidad: int
    peso: int
    obligatoria: bool
    bloqueada: bool


class EvaluacionDisponible(BaseModel):
    codigo: str
    nombre: str
    unidad: int


class Formula(BaseModel):
    bloqueada: bool
    evaluaciones: list[EvaluacionDeFormula]
    disponibles: list[EvaluacionDisponible]


class PesoNuevo(BaseModel):
    codigo: str
    # El rango (1 a 100) se valida en `guardar_formula`, para responder con un texto.
    peso: int


class FormulaNueva(BaseModel):
    evaluaciones: list[PesoNuevo]


class FormulaInvalida(Exception):
    """La lista no es una fórmula: suma, pesos o códigos."""


class FormulaBloqueada(Exception):
    """El cambio toca una unidad cerrada o quita una evaluación con notas."""


async def evaluaciones_de(session: AsyncSession, seccion_id: int) -> list[Evaluacion]:
    """Las de la sección, en el orden del catálogo."""
    filas = await session.scalars(
        select(Evaluacion).where(Evaluacion.seccion_id == seccion_id)
    )
    return sorted(filas, key=lambda e: _ORDEN.index(e.codigo))


async def unidades_cerradas(
    session: AsyncSession, periodo_id: int, evaluaciones: list[Evaluacion]
) -> set[int]:
    limites = await programacion.fechas_limite(session, periodo_id)
    vencidas = {n for n, limite in limites.items() if limite < hoy()}
    return vencidas | {e.unidad_numero for e in evaluaciones if e.publicada_en}


def unidad_vigente(evaluaciones: list[Evaluacion], cerradas: set[int]) -> int | None:
    """La menor unidad con evaluaciones que no está cerrada (regla 11: una sola se edita
    y se publica); `None` si no queda ninguna."""
    return min(
        (e.unidad_numero for e in evaluaciones if e.unidad_numero not in cerradas),
        default=None,
    )


def _formula(evaluaciones: list[Evaluacion], cerradas: set[int]) -> Formula:
    """Sin evaluaciones (periodo futuro) o sin unidades abiertas, sale bloqueada."""
    bloqueada = not evaluaciones or cerradas >= {1, 2, 3, 4}
    usadas = {e.codigo for e in evaluaciones}
    return Formula(
        bloqueada=bloqueada,
        evaluaciones=[
            EvaluacionDeFormula(
                codigo=e.codigo,
                nombre=e.nombre,
                unidad=e.unidad_numero,
                peso=e.peso,
                obligatoria=CATALOGO[e.codigo].obligatoria,
                bloqueada=e.unidad_numero in cerradas,
            )
            for e in evaluaciones
        ],
        disponibles=[
            EvaluacionDisponible(codigo=codigo, nombre=t.nombre, unidad=t.unidad)
            for codigo, t in CATALOGO.items()
            if not bloqueada and codigo not in usadas and t.unidad not in cerradas
        ],
    )


async def formula_de_seccion(
    session: AsyncSession, persona_id: int, seccion_id: int
) -> Formula:
    """La fórmula de una sección del docente. `SinPermiso` si no existe o es ajena."""
    seccion = await programacion.seccion_del_docente(session, persona_id, seccion_id)
    evaluaciones = await evaluaciones_de(session, seccion_id)
    cerradas = await unidades_cerradas(session, seccion.periodo_id, evaluaciones)
    return _formula(evaluaciones, cerradas)


def _validar(nueva: FormulaNueva) -> dict[str, int]:
    """`{código: peso}`, o `FormulaInvalida`."""
    pesos = {e.codigo: e.peso for e in nueva.evaluaciones}
    if not pesos.keys() <= CATALOGO.keys():
        raise FormulaInvalida("Hay una evaluación que no existe.")
    if len(pesos) != len(nueva.evaluaciones):
        raise FormulaInvalida("Hay una evaluación repetida.")
    faltan = [t.nombre for c, t in CATALOGO.items() if t.obligatoria and c not in pesos]
    if faltan:
        raise FormulaInvalida(f"No se puede quitar: {', '.join(faltan)}.")
    if not all(1 <= peso <= 100 for peso in pesos.values()):
        raise FormulaInvalida("Cada peso debe estar entre 1 y 100.")
    suma = sum(pesos.values())
    if suma != 100:
        raise FormulaInvalida(f"Los pesos suman {suma} %; deben sumar 100 %.")
    return pesos


async def guardar_formula(
    session: AsyncSession, persona_id: int, seccion_id: int, nueva: FormulaNueva
) -> Formula:
    """Reemplaza la fórmula en una transacción, con una entrada de auditoría. Errores:
    `SinPermiso`, `FormulaInvalida` y `FormulaBloqueada`; con cualquiera, nada
    cambia."""
    seccion = await programacion.seccion_del_docente(session, persona_id, seccion_id)
    pesos = _validar(nueva)
    # Dos guardados a la vez: el segundo espera y lee lo que dejó el primero.
    await session.execute(
        select(Unidad.numero)
        .where(Unidad.seccion_id == seccion_id)
        .order_by(Unidad.numero)
        .with_for_update()
    )
    actuales = {e.codigo: e for e in await evaluaciones_de(session, seccion_id)}
    cerradas = await unidades_cerradas(
        session, seccion.periodo_id, list(actuales.values())
    )
    if _formula(list(actuales.values()), cerradas).bloqueada:
        raise FormulaBloqueada("La fórmula de esta sección está bloqueada.")
    antes = {c: e.peso for c, e in actuales.items()}
    cambiadas = {c for c in antes.keys() | pesos.keys() if antes.get(c) != pesos.get(c)}
    if any(
        (actuales[c].unidad_numero if c in actuales else CATALOGO[c].unidad) in cerradas
        for c in cambiadas
    ):
        raise FormulaBloqueada(
            "Las unidades publicadas o vencidas no se pueden cambiar."
        )
    quitadas = [e for c, e in actuales.items() if c not in pesos]
    con_notas = await session.scalar(
        select(Calificacion.evaluacion_id)
        .where(Calificacion.evaluacion_id.in_([e.id for e in quitadas]))
        .limit(1)
    )
    if con_notas is not None:
        nombre = next(e.nombre for e in quitadas if e.id == con_notas)
        raise FormulaBloqueada(f"No se puede quitar {nombre}: ya tiene notas.")

    for codigo, peso in pesos.items():
        if codigo in actuales:
            actuales[codigo].peso = peso
        else:
            tipo = CATALOGO[codigo]
            session.add(
                Evaluacion(
                    seccion_id=seccion_id,
                    codigo=codigo,
                    nombre=tipo.nombre,
                    peso=peso,
                    unidad_numero=tipo.unidad,
                )
            )
    await session.execute(
        delete(Evaluacion).where(Evaluacion.id.in_([e.id for e in quitadas]))
    )
    await auditoria.registrar(
        session,
        usuario_id=await identidad.usuario_id_de(session, persona_id),
        accion="actualizar",
        tabla="seccion",
        registro_id=seccion_id,
        cambios={
            "formula": {
                "antes": _para_auditar(antes),
                "despues": _para_auditar(pesos),
            }
        },
    )
    await session.commit()
    return _formula(await evaluaciones_de(session, seccion_id), cerradas)


def _para_auditar(pesos: dict[str, int]) -> list[dict[str, str | int]]:
    return [{"codigo": c, "peso": pesos[c]} for c in _ORDEN if c in pesos]
