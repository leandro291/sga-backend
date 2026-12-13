"""Primer ingreso: `GET /yo` crea la persona, su subtipo y su cuenta (RF-01, RF-02).

El rol sale solo del claim `rol` (la metadata pública de Clerk, que solo escribe el
backend de Clerk). Es el único punto con escritura en código de seguridad:
`usuario_actual` nunca escribe.
"""

import re
from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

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
from app.modules.matricula.exceptions import SinCodigoLibre
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion import service as programacion

_CORREO = re.compile(r"[a-z0-9._%+-]{1,64}@unac\.edu\.pe")
# Serializa las altas: dos ingresos a la vez del mismo `sub` y el código secuencial.
_CANDADO_DE_ALTAS = 0x53474101
_GRADO_DEL_DOCENTE = "Lic."


def _texto(valor: Any) -> str | None:
    """El texto sin espacios; `None` si no es texto, va vacío o es un shortcode de
    Clerk sin resolver (`{{user.first_name}}`)."""
    if not isinstance(valor, str):
        return None
    valor = valor.strip()
    return None if not valor or "{{" in valor else valor


def _correo(claims: dict[str, Any]) -> str:
    """El correo en minúsculas; 403 si no está verificado o no es de la UNAC."""
    verificado = claims.get("email_verified")
    if not (verificado is True or _texto(verificado) == "true"):
        raise prohibido()
    correo = (_texto(claims.get("email")) or "").lower()
    if not _CORREO.fullmatch(correo):
        raise prohibido()
    return correo


def _nombres(claims: dict[str, Any], correo: str) -> tuple[str, str, str]:
    """Nombres (o la parte local del correo), apellido paterno (la 1ª palabra) y materno
    (el resto, puede ir vacío)."""
    nombres = _texto(claims.get("nombres")) or correo.split("@")[0]
    paterno, _, materno = (_texto(claims.get("apellidos")) or "").partition(" ")
    return nombres, paterno, materno.strip()


async def _dar_de_alta(session: SesionBD, claims: dict[str, Any], rol: str) -> Yo:
    sub = claims["sub"]
    correo = _correo(claims)
    nombres, paterno, materno = _nombres(claims, correo)
    await session.execute(select(func.pg_advisory_xact_lock(_CANDADO_DE_ALTAS)))
    # Otro ingreso pudo crearla mientras esperábamos el candado.
    yo = await identidad.buscar_por_sub(session, sub)
    if yo is None:
        if await identidad.persona_con_correo(session, correo) is not None:
            raise prohibido()  # no se vincula ni se duplica una persona existente
        periodo = await programacion.periodo_actual(session)
        if periodo is None:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "No hay un periodo en curso. Inténtalo más tarde.",
            )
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
                persona_id = await matricula.crear_estudiante(
                    session,
                    nombres,
                    paterno,
                    materno,
                    correo,
                    await planes_estudio.plan_vigente_reciente(session),
                    await estructura_academica.sede_id(session),
                    periodo.id,
                    periodo.codigo[2:4],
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
