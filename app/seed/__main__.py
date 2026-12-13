import asyncio

from app.core.config import settings
from app.core.db import engine, session_factory
from app.seed import sembrar


async def main() -> None:
    if settings.entorno == "produccion":
        raise SystemExit("ENTORNO=produccion: app.seed vacía la base y no corre aquí.")
    try:
        async with session_factory() as session:
            conteos = await sembrar(session)
    finally:
        await engine.dispose()
    for tabla, filas in conteos.items():
        print(f"{tabla}: {filas}")


asyncio.run(main())
