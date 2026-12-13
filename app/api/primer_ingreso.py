"""Primer ingreso: `GET /yo` crea la persona, su subtipo y su cuenta (RF-01, RF-02); el
estudiante nace con la deuda del derecho de matrícula (RF-16, RF-35).

El rol sale solo del claim `rol` (la metadata pública de Clerk, que solo escribe el
backend de Clerk). Es el único punto con escritura en código de seguridad:
`usuario_actual` nunca escribe.
"""

import logging
import re
from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    SesionBD,
    claims_del_token,
    con_roles_validos,
    identificar,
    prohibido,
    rol_del_token,
)
from app.modules.estructura_academica import service as estructura_academica
from app.modules.identidad import service as identidad
from app.modules.identidad.schemas import Yo
from app.modules.matricula import service as matricula
from app.modules.matricula.exceptions import SinCodigoLibre, SinPeriodo
from app.modules.pagos.exceptions import SinConceptoDeMatricula
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion import service as programacion

_log = logging.getLogger(__name__)
_CORREO = re.compile(r"[a-z0-9._%+-]{1,64}@unac\.edu\.pe")
# Serializa las altas: dos ingresos a la vez del mismo `sub` y el código secuencial.
_CANDADO_DE_ALTAS = 0x53474101
_GRADO_DEL_DOCENTE = "Lic."
# Los nombres vienen de un claim que la persona edita: se recortan.
_LARGO_MAXIMO = 100
# Caracteres de control (`\x00` lo rechaza PostgreSQL) y sustitutos sueltos (asyncpg no
# los codifica): ambos darían un 500 al insertar.
_CON_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]")


def _texto(valor: Any) -> str | None:
    """El texto sin espacios; `None` si no es texto, va vacío o es un shortcode de
    Clerk sin resolver (`{{user.first_name}}`). 403 si trae caracteres de control."""
    if not isinstance(valor, str):
        return None
    valor = valor.strip()
    if _CON_CONTROL.search(valor):
        raise prohibido()
    return None if not valor or "{{" in valor else valor


def _correo(claims: dict[str, Any]) -> str:
    """El correo en minúsculas; 403 si no está verificado o no es de la UNAC."""
    verificado = claims.get("email_verified")
    if not (verificado is True or _texto(verificado) == "true"):
        raise prohibido()
    correo = _texto(claims.get("email")) or ""
    # `isascii` antes de `lower`: «K» (signo Kelvin) pasa a «k» y daría otro correo.
    if not correo.isascii() or not _CORREO.fullmatch(correo.lower()):
        raise prohibido()
    return correo.lower()


def _nombres(claims: dict[str, Any], correo: str) -> tuple[str, str, str]:
    """Nombres (o la parte local del correo), apellido paterno (la 1ª palabra) y materno
    (el resto, puede ir vacío)."""
    nombres = _texto(claims.get("nombres")) or correo.split("@")[0]
    apellidos = (_texto(claims.get("apellidos")) or "").split(maxsplit=1)
    paterno, materno = (apellidos + ["", ""])[:2]
    return (
        nombres[:_LARGO_MAXIMO].strip(),
        paterno[:_LARGO_MAXIMO],
        materno[:_LARGO_MAXIMO].strip(),
    )


async def _dar_de_alta(session: AsyncSession, claims: dict[str, Any], rol: str) -> Yo:
    sub = claims["sub"]
    correo = _correo(claims)
    nombres, paterno, materno = _nombres(claims, correo)
    await session.execute(select(func.pg_advisory_xact_lock(_CANDADO_DE_ALTAS)))
    # Otro ingreso pudo crearla mientras esperábamos el candado.
    yo = await identidad.buscar_por_sub(session, sub)
    if yo is None:
        if await identidad.persona_con_correo(session, correo) is not None:
            raise prohibido()  # no se vincula ni se duplica una persona existente
        try:
            if rol == "docente":
                persona_id = await identidad.crear_docente(
                    session,
                    nombres,
                    paterno,
                    materno,
                    correo,
                    _GRADO_DEL_DOCENTE,
                    await estructura_academica.departamento_id(session),
                )
            else:
                # Solo el estudiante usa el periodo (ingreso, código, deuda).
                periodo = await programacion.periodo_de_matricula(session)
                if periodo is None:
                    raise SinPeriodo
                persona_id = await matricula.crear_estudiante(
                    session,
                    nombres,
                    paterno,
                    materno,
                    correo,
                    await planes_estudio.plan_vigente_reciente(session),
                    await estructura_academica.sede_id(session),
                    periodo,
                )
            await identidad.enlazar_usuario(
                session,
                persona_id,
                sub,
                rol,
                await estructura_academica.organizacion_raiz(session),
            )
            await session.commit()
        except IntegrityError as e:
            await session.rollback()
            raise prohibido() from e
        except (SinPeriodo, SinConceptoDeMatricula) as e:
            await session.rollback()
            if isinstance(e, SinConceptoDeMatricula):
                # El usuario ve lo mismo que sin periodo: solo el log los distingue.
                _log.warning("Alta de estudiante sin el concepto de matrícula.")
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "No hay una matrícula abierta. Inténtalo más tarde.",
            ) from e
        except SinCodigoLibre as e:
            await session.rollback()
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "No quedan códigos de estudiante libres este año.",
            ) from e
        yo = await identidad.buscar_por_sub(session, sub)
    if yo is None:
        raise prohibido()
    return await con_roles_validos(session, yo, rol)


async def usuario_que_se_crea(
    session: SesionBD, claims: Annotated[dict[str, Any], Depends(claims_del_token)]
) -> Yo:
    """La persona del token; la crea en su primer ingreso. Exige algún rol."""
    yo = await identificar(session, claims)
    if yo is None:
        rol = rol_del_token(claims)  # sin cuenta, `identificar` ya exigió el rol
        if rol is None:
            raise prohibido()
        yo = await _dar_de_alta(session, claims, rol)
    if not yo.roles:
        raise prohibido()
    return yo
