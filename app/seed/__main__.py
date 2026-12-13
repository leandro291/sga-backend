import asyncio

from app.core.db import engine, session_factory
from app.seed import sembrar


async def main() -> None:
    try:
        async with session_factory() as session:
            conteos = await sembrar(session)
    finally:
        await engine.dispose()
    for tabla, filas in conteos.items():
        print(f"{tabla}: {filas}")


asyncio.run(main())
