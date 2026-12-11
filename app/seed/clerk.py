"""Cuentas de demo en Clerk: `uv run python -m app.seed.clerk`.

Crea (si faltan) los usuarios de Clerk de Alejandra Quispe y del Dr. Villanueva, les
pone su código como username y la contraseña de `DEMO_PASSWORD`, y los enlaza con su
persona. Se puede repetir: busca cada cuenta por `external_id` y la actualiza.
"""

import asyncio

from clerk_backend_api import Clerk
from clerk_backend_api.models import ClerkBaseError, UserCursorPage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import engine, session_factory
from app.modules.estructura_academica.models import Organizacion
from app.modules.identidad import service as identidad
from app.modules.identidad.models import Docente, Persona
from app.modules.matricula.models import Estudiante
from app.seed import datos

DOMINIO = "@unac.edu.pe"
# Con su código (el username de Clerk) y la contraseña entra cada cuenta de demo.
# El del docente solo vive en Clerk: la base no tiene esa columna.
CODIGOS = {"estudiante": datos.ALEJANDRA, "docente": "100001"}


async def personas_demo(session: AsyncSession) -> dict[str, Persona]:
    """Rol → persona de su cuenta de demo."""
    _, nombres, paterno, materno = datos.DOCENTES[0]
    alejandra = await session.execute(
        select(Persona)
        .join(Estudiante, Estudiante.persona_id == Persona.id)
        .where(Estudiante.codigo == datos.ALEJANDRA)
    )
    villanueva = await session.execute(
        select(Persona)
        .join(Docente, Docente.persona_id == Persona.id)
        .where(
            Persona.nombres == nombres,
            Persona.apellido_paterno == paterno,
            Persona.apellido_materno == materno,
        )
    )
    return {
        "estudiante": alejandra.scalar_one(),
        "docente": villanueva.scalar_one(),
    }


async def organizacion_raiz(session: AsyncSession) -> int:
    """La UNAC: un rol global apunta a la raíz (MODELO-DATOS §4)."""
    raiz = await session.execute(
        select(Organizacion.id).where(Organizacion.padre_id.is_(None))
    )
    return raiz.scalar_one()


async def main() -> None:
    correos = {
        "estudiante": settings.demo_correo_estudiante or "",
        "docente": settings.demo_correo_docente or "",
    }
    if not settings.clerk_secret_key:
        raise SystemExit("Falta CLERK_SECRET_KEY en el .env: no se tocó nada.")
    for rol, correo in correos.items():
        if not correo:
            raise SystemExit(f"Falta DEMO_CORREO_{rol.upper()} en el .env: no se tocó.")
        if not correo.endswith(DOMINIO):
            raise SystemExit(
                f"DEMO_CORREO_{rol.upper()} debe terminar en {DOMINIO}: no se tocó."
            )
    if correos["estudiante"] == correos["docente"]:
        raise SystemExit("Los dos DEMO_CORREO_* deben ser distintos: no se tocó nada.")
    if not settings.demo_password:
        raise SystemExit("Falta DEMO_PASSWORD en el .env: no se tocó nada.")

    try:
        async with (
            Clerk(bearer_auth=settings.clerk_secret_key) as clerk,
            session_factory() as session,
        ):
            raiz = await organizacion_raiz(session)
            for rol, persona in (await personas_demo(session)).items():
                encontrados = await clerk.users.list_async(
                    request={"external_id": [str(persona.id)]}
                )
                if isinstance(encontrados, UserCursorPage):
                    encontrados = encontrados.data
                if encontrados:
                    usuario = await clerk.users.update_async(
                        user_id=encontrados[0].id,
                        username=CODIGOS[rol],
                        password=settings.demo_password,
                    )
                    estado = "ya existía"
                else:
                    usuario = await clerk.users.create_async(
                        external_id=str(persona.id),
                        email_address=[correos[rol]],
                        username=CODIGOS[rol],
                        password=settings.demo_password,
                    )
                    estado = "creada"
                await identidad.enlazar_usuario(
                    session, persona.id, usuario.id, rol, raiz
                )
                await session.commit()
                correo = ", ".join(e.email_address for e in usuario.email_addresses)
                print(
                    f"{rol}: {persona.nombres} {persona.apellido_paterno} "
                    f"(persona {persona.id}) · {correo} · {usuario.id} · {estado}"
                )
    except ClerkBaseError as e:
        raise SystemExit(f"Clerk rechazó la petición ({e.status_code}): {e}") from e
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
