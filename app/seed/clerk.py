"""Cuentas de demo en Clerk: `uv run python -m app.seed.clerk`.

Crea (si faltan) los usuarios de Clerk de Alejandra Quispe y del Dr. Villanueva, les
pone su código como username y la contraseña de `DEMO_PASSWORD`, y los enlaza con su
persona. Se puede repetir: busca cada cuenta por `external_id` y la actualiza.

Con `--docentes` hace lo mismo con todos los docentes de la base (en vez de las dos
cuentas de demo): su usuario es `100001`, `100002`... por orden de `persona.id`.

Nunca toca una cuenta que ya exista con ese `external_id` pero con otro correo (es de
otra persona: el demo y producción comparten Clerk y sus `persona.id` coinciden): la
salta con un AVISO y, al final, dice cuántas saltó.
"""

import argparse
import asyncio

from clerk_backend_api import Clerk
from clerk_backend_api.models import ClerkBaseError, User, UserCursorPage
from clerk_backend_api.types import UNSET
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


async def codigos_de_docentes(session: AsyncSession) -> list[tuple[Persona, str]]:
    """Cada docente con su usuario de Clerk: `100001`... por orden de `persona.id`."""
    docentes = await session.scalars(
        select(Persona)
        .join(Docente, Docente.persona_id == Persona.id)
        .order_by(Persona.id)
    )
    return [(d, str(100_000 + n)) for n, d in enumerate(docentes, 1)]


class CuentaAjena(Exception):
    """Clerk ya tiene una cuenta con ese `external_id` pero con otro correo."""


async def asegurar_cuenta(
    clerk: Clerk,
    session: AsyncSession,
    persona: Persona,
    rol: str,
    raiz: int,
    correo: str,
    username: str | None = None,
    password: str | None = None,
) -> tuple[User, str]:
    """La cuenta de Clerk de la persona (se busca por `external_id`), creada o
    actualizada, y enlazada a su `usuario`. Sin `password` entra con código al correo.
    No hace commit; devuelve la cuenta y `creada` o `ya existía`. Si la que existe no
    tiene `correo`, lanza `CuentaAjena` antes de actualizar o enlazar nada."""
    encontrados = await clerk.users.list_async(
        request={"external_id": [str(persona.id)]}
    )
    if isinstance(encontrados, UserCursorPage):
        encontrados = encontrados.data
    if encontrados:
        usuario = encontrados[0]
        if correo.lower() not in {
            e.email_address.lower() for e in usuario.email_addresses
        }:
            raise CuentaAjena
        if username or password:
            usuario = await clerk.users.update_async(
                user_id=usuario.id,
                username=username or UNSET,
                password=password or UNSET,
            )
        estado = "ya existía"
    else:
        usuario = await clerk.users.create_async(
            external_id=str(persona.id),
            email_address=[correo],
            username=username or UNSET,
            password=password or UNSET,
            skip_password_requirement=True if password is None else UNSET,
        )
        estado = "creada"
    await identidad.enlazar_usuario(session, persona.id, usuario.id, rol, raiz)
    return usuario, estado


def exigir_configuracion(docentes: bool = False) -> None:
    """Se detiene sin tocar nada si el `.env` no trae lo que hace falta."""
    if not settings.clerk_secret_key:
        raise SystemExit("Falta CLERK_SECRET_KEY en el .env: no se tocó nada.")
    if not docentes:
        correos = {
            "estudiante": settings.demo_correo_estudiante or "",
            "docente": settings.demo_correo_docente or "",
        }
        for rol, correo in correos.items():
            if not correo:
                raise SystemExit(
                    f"Falta DEMO_CORREO_{rol.upper()} en el .env: no se tocó."
                )
            if not correo.endswith(DOMINIO):
                raise SystemExit(
                    f"DEMO_CORREO_{rol.upper()} debe terminar en {DOMINIO}: no se tocó."
                )
        if correos["estudiante"] == correos["docente"]:
            raise SystemExit(
                "Los dos DEMO_CORREO_* deben ser distintos: no se tocó nada."
            )
    if not settings.demo_password:
        raise SystemExit("Falta DEMO_PASSWORD en el .env: no se tocó nada.")


async def main(docentes: bool = False) -> None:
    exigir_configuracion(docentes)
    try:
        async with (
            Clerk(bearer_auth=settings.clerk_secret_key) as clerk,
            session_factory() as session,
        ):
            raiz = await organizacion_raiz(session)
            if docentes:
                cuentas = [
                    ("docente", d, codigo, d.correo)
                    for d, codigo in await codigos_de_docentes(session)
                ]
            else:
                correos = {
                    "estudiante": settings.demo_correo_estudiante or "",
                    "docente": settings.demo_correo_docente or "",
                }
                cuentas = [
                    (rol, persona, CODIGOS[rol], correos[rol])
                    for rol, persona in (await personas_demo(session)).items()
                ]
            saltadas = 0
            for rol, persona, codigo, correo in cuentas:
                try:
                    usuario, estado = await asegurar_cuenta(
                        clerk,
                        session,
                        persona,
                        rol,
                        raiz,
                        correo,
                        codigo,
                        settings.demo_password,
                    )
                except CuentaAjena:
                    saltadas += 1
                    print(
                        f"AVISO {rol} {codigo} (persona {persona.id}): Clerk ya tiene "
                        "una cuenta con ese external_id y otro correo; se saltó."
                    )
                    continue
                await session.commit()
                correos_clerk = ", ".join(
                    e.email_address for e in usuario.email_addresses
                )
                print(
                    f"{rol}: {persona.nombres} {persona.apellido_paterno} "
                    f"(persona {persona.id}) · {correos_clerk} · {usuario.id} · "
                    f"usuario {codigo} · {estado}"
                )
            if saltadas:
                print(f"{saltadas} cuenta(s) saltada(s): no se tocaron (ver AVISO).")
    except ClerkBaseError as e:
        raise SystemExit(f"Clerk rechazó la petición ({e.status_code}): {e}") from e
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--docentes", action="store_true", help="cuentas de todos los docentes"
    )
    asyncio.run(main(parser.parse_args().docentes))
