from collections.abc import Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identidad.models import Docente, Persona, Rol, Usuario, UsuarioRol
from app.modules.identidad.schemas import Yo


async def buscar_usuario(
    session: AsyncSession, persona_id: int, clerk_user_id: str
) -> Yo | None:
    """La persona con todos sus roles, si su cuenta está enlazada a ese `sub` de Clerk.

    Los roles no se filtran por la regla 9: eso lo hace quien llama.
    """
    persona = await session.scalar(
        select(Persona)
        .join(Usuario, Usuario.persona_id == Persona.id)
        .where(Persona.id == persona_id, Usuario.clerk_user_id == clerk_user_id)
    )
    if persona is None:
        return None
    roles = await session.scalars(
        select(Rol.nombre)
        .join(UsuarioRol, UsuarioRol.rol_id == Rol.id)
        .join(Usuario, Usuario.id == UsuarioRol.usuario_id)
        .where(Usuario.persona_id == persona_id)
        .distinct()
        .order_by(Rol.nombre)
    )
    return Yo(
        persona_id=persona.id,
        nombres=persona.nombres,
        apellido_paterno=persona.apellido_paterno,
        apellido_materno=persona.apellido_materno,
        correo=persona.correo,
        roles=list(roles),
    )


async def nombre_completo(session: AsyncSession, persona_id: int) -> str:
    """«Alejandra Quispe Huamán»: nombres, apellido paterno y materno."""
    persona = await session.get_one(Persona, persona_id)
    return f"{persona.nombres} {persona.apellido_paterno} {persona.apellido_materno}"


async def cliente_de_pagos(
    session: AsyncSession,
    persona_id: int,
    crear: Callable[[str, str], Awaitable[str]],
) -> str:
    """Su `stripe_customer_id`. Si falta, lo pide a `crear(correo, nombre)` y lo
    guarda en la transacción del llamador; no hace commit."""
    persona = await session.get_one(Persona, persona_id)
    if persona.stripe_customer_id is None:
        nombre = await nombre_completo(session, persona_id)
        persona.stripe_customer_id = await crear(persona.correo, nombre)
    return persona.stripe_customer_id


async def nombres_de_docentes(session: AsyncSession, ids: list[int]) -> dict[int, str]:
    """«Ing. Carmen Rojas» (grado, nombres y apellido paterno) por `persona_id`."""
    filas = await session.execute(
        select(Persona.id, Docente.grado, Persona.nombres, Persona.apellido_paterno)
        .join(Docente, Docente.persona_id == Persona.id)
        .where(Persona.id.in_(ids))
    )
    return {i: f"{grado} {nombres} {apellido}" for i, grado, nombres, apellido in filas}


async def nombres_con_apellidos(
    session: AsyncSession, ids: list[int]
) -> dict[int, str]:
    """«Quispe Huamán, Alejandra» (apellidos y nombres) por `persona_id`."""
    filas = await session.execute(
        select(
            Persona.id,
            Persona.apellido_paterno,
            Persona.apellido_materno,
            Persona.nombres,
        ).where(Persona.id.in_(ids))
    )
    return {
        i: f"{paterno} {materno}, {nombres}" for i, paterno, materno, nombres in filas
    }


async def usuario_id_de(session: AsyncSession, persona_id: int) -> int:
    """El `usuario.id` de la persona (para la auditoría); la cuenta debe existir."""
    return (
        await session.execute(
            select(Usuario.id).where(Usuario.persona_id == persona_id)
        )
    ).scalar_one()


async def es_docente(session: AsyncSession, persona_id: int) -> bool:
    return await session.get(Docente, persona_id) is not None


async def enlazar_usuario(
    session: AsyncSession,
    persona_id: int,
    clerk_user_id: str,
    rol: str,
    organizacion_id: int,
) -> None:
    """Crea o actualiza el `usuario` de la persona y le da el rol. Se puede repetir."""
    usuario = await session.scalar(
        select(Usuario).where(Usuario.persona_id == persona_id)
    )
    if usuario is None:
        usuario = Usuario(persona_id=persona_id, clerk_user_id=clerk_user_id)
        session.add(usuario)
        await session.flush()
    else:
        usuario.clerk_user_id = clerk_user_id
    rol_id = (
        await session.execute(select(Rol.id).where(Rol.nombre == rol))
    ).scalar_one()
    await session.merge(
        UsuarioRol(
            usuario_id=usuario.id, rol_id=rol_id, organizacion_id=organizacion_id
        )
    )
    await session.flush()
