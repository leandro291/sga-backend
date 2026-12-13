"""Deudas y pagos del estudiante (RF-35)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import SesionBD, requiere_rol
from app.modules.identidad.schemas import Yo
from app.modules.pagos import service as pagos
from app.modules.pagos.schemas import DeudaEstudiante

router = APIRouter()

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
