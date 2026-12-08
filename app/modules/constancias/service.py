import secrets

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA, ahora
from app.modules.constancias.models import Documento
from app.modules.constancias.schemas import Verificacion
from app.modules.identidad.service import nombre_completo
from app.modules.matricula.service import estudiante_de


async def emitir_documento(session: AsyncSession, matricula_id: int) -> str:
    """El código de verificación del documento de la matrícula; lo crea si falta.

    Se puede repetir: cada descarga reutiliza el código. No hace `commit`.
    """
    # ponytail: si el código al azar choca (1 en 2⁶⁴), el UNIQUE da IntegrityError (500)
    # y basta con volver a pedirlo; reintentar aquí solo si alguna vez pasa.
    await session.execute(
        insert(Documento)
        .values(
            matricula_id=matricula_id,
            codigo_verificacion=secrets.token_hex(8),
            emitido_en=ahora(),
        )
        .on_conflict_do_nothing(index_elements=["matricula_id"])
    )
    # Se acaba de insertar o ya existía: `scalar_one` falla claro si no.
    return (
        await session.execute(
            select(Documento.codigo_verificacion).where(
                Documento.matricula_id == matricula_id
            )
        )
    ).scalar_one()


async def verificar(session: AsyncSession, codigo: str) -> Verificacion | None:
    """De quién es el documento y cuándo se emitió, o `None` si el código no existe."""
    documento = await session.scalar(
        select(Documento).where(Documento.codigo_verificacion == codigo)
    )
    if documento is None:
        return None
    persona_id = await estudiante_de(session, documento.matricula_id)
    assert persona_id is not None  # la FK de `documento` exige la matrícula
    return Verificacion(
        titular=await nombre_completo(session, persona_id),
        emitido_en=documento.emitido_en.astimezone(LIMA),
    )
