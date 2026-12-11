import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import settings
from app.core.db import engine, session_factory
from app.modules.evaluacion import actas

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Sin planificador, las actas vencidas se cierran al arrancar (y al leer notas).
    try:
        async with session_factory() as session:
            await actas.cerrar_actas_vencidas(session)
    except Exception:  # la API debe arrancar aunque la BD no responda: /salud dará 503
        log.exception("No se pudieron cerrar las actas vencidas.")
    yield
    await engine.dispose()


app = FastAPI(title="SGA", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router)
