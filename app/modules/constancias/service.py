import secrets

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA, ahora, hoy
from app.modules.auditoria import service as auditoria
from app.modules.constancias.exceptions import SinReconocimiento
from app.modules.constancias.models import Documento
from app.modules.constancias.pdf import generar_pdf, qr_svg
from app.modules.constancias.schemas import Verificacion
from app.modules.evaluacion import merito
from app.modules.identidad.service import nombre_completo, usuario_id_de
from app.modules.matricula.service import codigo_de, datos_constancia, estudiante_de
from app.modules.programacion import service as programacion
from app.modules.programacion.schemas import Bloque


async def emitir_documento(
    session: AsyncSession, matricula_id: int, *, usuario_id: int | None
) -> Documento:
    """El documento de la matrícula; lo crea (y lo audita) solo la primera vez.

    Se puede repetir: cada descarga reutiliza el código. No hace `commit`.
    """
    # ponytail: si el código al azar choca (1 en 2⁶⁴), el UNIQUE da IntegrityError (500)
    # y basta con volver a pedirlo; reintentar aquí solo si alguna vez pasa.
    nuevo = await session.scalar(
        insert(Documento)
        .values(
            matricula_id=matricula_id,
            codigo_verificacion=secrets.token_hex(8),
            emitido_en=ahora(),
        )
        .on_conflict_do_nothing(index_elements=["matricula_id"])
        .returning(Documento)
    )
    if nuevo is not None:
        await auditoria.registrar(
            session,
            usuario_id=usuario_id,
            accion="crear",
            tabla=Documento.__tablename__,
            registro_id=matricula_id,
            cambios={
                "codigo_verificacion": {
                    "antes": None,
                    "despues": nuevo.codigo_verificacion,
                }
            },
        )
        return nuevo
    # Ya existía: `scalar_one` falla claro si no.
    return (
        await session.execute(
            select(Documento).where(Documento.matricula_id == matricula_id)
        )
    ).scalar_one()


async def verificar(session: AsyncSession, codigo: str) -> Verificacion | None:
    """De quién es el documento y cuándo se emitió, o `None` si el código no existe."""
    if "\x00" in codigo:  # Postgres rechaza el NUL: 500 en vez de 404
        return None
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


_DIAS = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")


def _linea(b: Bloque) -> str:
    """«Lun 08:00–09:40 (T)»."""
    return f"{_DIAS[b.dia - 1]} {b.inicio:%H:%M}–{b.fin:%H:%M} ({b.tipo})"


async def constancia_pdf(
    session: AsyncSession, persona_id: int, periodo: str
) -> tuple[bytes, str]:
    """El PDF de la constancia de matrícula de ese periodo y su archivo.

    Crea el `documento` la primera vez (y lo audita) y hace el `commit`. Lanza
    `SinMatriculaCompletada` si el periodo no existe o no hay matrícula completada.
    """
    datos = await datos_constancia(session, persona_id, periodo)
    documento = await emitir_documento(
        session, datos.matricula_id, usuario_id=await usuario_id_de(session, persona_id)
    )
    pdf = await generar_pdf(
        "constancia.html",
        datos=datos,
        titular=await nombre_completo(session, persona_id),
        emitido=documento.emitido_en.astimezone(LIMA).strftime("%d/%m/%Y %H:%M"),
        cursos=[(c, [_linea(b) for b in c.bloques]) for c in datos.cursos],
        codigo=documento.codigo_verificacion,
        qr=qr_svg(documento.codigo_verificacion),
    )
    await session.commit()
    return pdf, f"Constancia_Matricula_{datos.periodo}_{datos.numero}.pdf"


_MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "octubre", "noviembre", "diciembre",
)  # fmt: skip


async def reconocimiento_pdf(
    session: AsyncSession, persona_id: int, codigo_periodo: str
) -> tuple[bytes, str]:
    """El PDF del reconocimiento al mérito de ese periodo (código) y su archivo.

    Solo el podio (puesto <= 3; con empate puede haber más de tres). Se genera al
    pedirlo: no crea `documento`, no audita ni hace `commit`. Lanza `SinReconocimiento`
    si el periodo no existe, no está publicado o el alumno queda fuera del podio.
    """
    periodo = await programacion.periodo_por_codigo(session, codigo_periodo)
    if periodo is None:
        raise SinReconocimiento
    podio = await merito.merito_de(session, persona_id, periodo.id)
    if podio is None or podio.puesto > 3:
        raise SinReconocimiento
    codigo = await codigo_de(session, persona_id)
    hoy_ = hoy()
    pdf = await generar_pdf(
        "reconocimiento.html",
        nombre=await nombre_completo(session, persona_id),
        codigo=codigo,
        merito=podio,
        periodo=periodo.codigo,
        fecha=f"{hoy_.day} de {_MESES[hoy_.month - 1]} de {hoy_.year}",
        registro=f"OM-{periodo.codigo}-{podio.puesto:03d}-{codigo}",
    )
    return pdf, f"Reconocimiento_{periodo.codigo}.pdf"
