from typing import Any, TypedDict

from sqlalchemy import func, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auditoria.models import Auditoria


class Cambio(TypedDict):
    antes: Any
    despues: Any


async def registrar(
    session: AsyncSession,
    *,
    usuario_id: int | None,
    accion: str,
    tabla: str,
    registro_id: int,
    cambios: dict[str, Cambio],
) -> None:
    """Agrega una entrada de auditoría en la transacción del llamador; no hace commit.

    Los valores de `cambios` deben ser JSON: `Decimal` y fechas se pasan como texto.
    """
    await session.execute(
        insert(Auditoria).values(
            usuario_id=usuario_id,
            accion=accion,
            tabla=tabla,
            registro_id=registro_id,
            cambios=cambios,
            ocurrido_en=func.now(),
        )
    )
