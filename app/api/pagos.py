"""Deudas y pagos del estudiante (RF-35)."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Request, Response

from app.api.deps import SesionBD, requiere_rol
from app.core.pasarela import AvisoInvalido, FalloPasarela
from app.modules.identidad.schemas import Yo
from app.modules.pagos import service as pagos
from app.modules.pagos.exceptions import (
    DeudaNoEncontrada,
    DeudaPagada,
    PagoEnConfirmacion,
    PagosNoConfigurados,
)
from app.modules.pagos.schemas import DeudaEstudiante, EnlaceDePago

router = APIRouter()
_log = logging.getLogger(__name__)

DeudaId = Annotated[int, Path(ge=1, le=2**63 - 1)]
_NO_EXISTE = "Esa deuda no existe."
_PAGADA = "Esta deuda ya está pagada."
_CONFIRMANDO = "Tu pago se está confirmando."
_SIN_CLAVES = "Los pagos en línea no están configurados."
_FALLO_STRIPE = "No se pudo conectar con Stripe. Inténtalo de nuevo."

_SOLO_ESTUDIANTE: dict[int | str, dict[str, str]] = {
    401: {"description": "Inicia sesión para continuar."},
    403: {"description": "No es estudiante."},
}


@router.get(
    "/estudiante/deuda", response_model=DeudaEstudiante, responses=_SOLO_ESTUDIANTE
)
async def deuda_estudiante(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> DeudaEstudiante:
    """«Deudas y pagos»: lo que debe y lo que pagó."""
    return await pagos.estado_de_cuenta(session, estudiante.persona_id)


@router.post(
    "/estudiante/deudas/{deuda_id}/pagar",
    response_model=EnlaceDePago,
    responses={
        **_SOLO_ESTUDIANTE,
        404: {"description": _NO_EXISTE},
        409: {"description": f"{_PAGADA} O: {_CONFIRMANDO}"},
        502: {"description": _FALLO_STRIPE},
        503: {"description": _SIN_CLAVES},
    },
)
async def pagar(
    deuda_id: DeudaId,
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> EnlaceDePago:
    """La página de Stripe donde paga una deuda suya. Sin cuerpo: el monto lo pone
    el servidor."""
    try:
        url = await pagos.iniciar_pago(session, estudiante.persona_id, deuda_id)
    except PagosNoConfigurados as e:
        raise HTTPException(503, _SIN_CLAVES) from e
    except DeudaNoEncontrada as e:
        raise HTTPException(404, _NO_EXISTE) from e
    except DeudaPagada as e:
        raise HTTPException(409, _PAGADA) from e
    except PagoEnConfirmacion as e:
        raise HTTPException(409, _CONFIRMANDO) from e
    except FalloPasarela as e:
        _log.exception("Stripe no abrió la página de pago.")
        raise HTTPException(502, _FALLO_STRIPE) from e
    return EnlaceDePago(url=url)


@router.post(
    "/pagos/webhook",
    response_class=Response,
    responses={
        400: {"description": "Firma o cuerpo inválidos."},
        503: {"description": _SIN_CLAVES},
    },
)
async def aviso_de_stripe(
    request: Request,
    session: SesionBD,
    stripe_signature: Annotated[str | None, Header()] = None,
) -> Response:
    """Lo llama Stripe, sin sesión: la firma sobre el cuerpo crudo es la credencial."""
    try:
        await pagos.registrar_aviso(session, await request.body(), stripe_signature)
    except PagosNoConfigurados as e:
        raise HTTPException(503, _SIN_CLAVES) from e
    except AvisoInvalido as e:
        raise HTTPException(400, "Aviso inválido.") from e
    return Response(status_code=200)
