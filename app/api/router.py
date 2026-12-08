from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import SesionBD, requiere_rol
from app.modules.constancias import service as constancias
from app.modules.constancias.schemas import Verificacion
from app.modules.identidad.schemas import Yo

api_router = APIRouter(prefix="/api/v1")


class Salud(BaseModel):
    api: Literal["ok"]
    base_datos: Literal["ok", "error"]


@api_router.get("/salud", response_model=Salud, responses={503: {"model": Salud}})
async def salud(session: SesionBD, response: Response) -> Salud:
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError):
        response.status_code = 503
        return Salud(api="ok", base_datos="error")
    return Salud(api="ok", base_datos="ok")


@api_router.get("/yo", response_model=Yo)
async def yo(
    usuario: Annotated[Yo, Depends(requiere_rol("estudiante", "docente"))],
) -> Yo:
    """La persona que inició sesión y sus roles (el front los usa para sus menús)."""
    return usuario


@api_router.get(
    "/verificar/{codigo}",
    response_model=Verificacion,
    responses={404: {"description": "No existe un documento con ese código."}},
)
async def verificar(codigo: str, session: SesionBD) -> Verificacion:
    """Público, sin sesión: de quién es el documento del QR y cuándo se emitió."""
    verificacion = await constancias.verificar(session, codigo)
    if verificacion is None:
        raise HTTPException(404, "No existe un documento con ese código.")
    return verificacion
