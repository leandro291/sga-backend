"""Estudiantes reales: `uv run python -m app.seed.reales <archivo.csv>`.

El CSV (`correo,nombres,apellido_paterno,apellido_materno`) vive fuera de git. Por fila
crea la persona, el estudiante (código desde `2615210201`, mismo plan e ingreso que los
ficticios), su matrícula en las 7 secciones del periodo en curso y la deuda del derecho
de matrícula; después, su cuenta de Clerk sin contraseña (entra con código al correo).
Se puede repetir: lo que ya existe se salta. Si una fila no vale, no se toca nada.
Requiere el seed de producción (`app.seed.produccion`) ya corrido.
"""

import argparse
import asyncio
import csv
from datetime import timedelta
from pathlib import Path
from typing import NamedTuple

from clerk_backend_api.models import ClerkBaseError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import engine, session_factory
from app.core.fecha import ahora, hoy
from app.modules.identidad.models import Persona
from app.modules.matricula import service as matricula
from app.modules.matricula.models import Estudiante, Matricula
from app.modules.pagos.models import ConceptoPago, Deuda
from app.modules.programacion import service as programacion
from app.modules.programacion.models import Grupo, Seccion
from app.modules.programacion.schemas import PeriodoEnCurso
from app.seed import clerk, datos
from app.seed.produccion import (
    CODIGOS_FICTICIOS,
    PREFIJO_CODIGO,
    PRIMER_REAL,
    matricular,
)

COLUMNAS = ("correo", "nombres", "apellido_paterno", "apellido_materno")


class Fila(NamedTuple):
    correo: str
    nombres: str
    paterno: str
    materno: str


def leer(ruta: Path) -> list[Fila]:
    """Las filas del CSV, ya revisadas: todas con datos, correo `@unac.edu.pe` y sin
    correos repetidos."""
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if lector.fieldnames is None or set(COLUMNAS) - set(lector.fieldnames):
            raise SystemExit(f"El CSV debe traer las columnas {', '.join(COLUMNAS)}.")
        filas: list[Fila] = []
        for n, registro in enumerate(lector, 2):
            valores = [(registro.get(c) or "").strip() for c in COLUMNAS]
            if not all(valores):
                raise SystemExit(f"Fila {n}: falta algún dato. No se tocó nada.")
            correo = valores[0].lower()
            if (
                not correo.endswith(clerk.DOMINIO)
                or correo == clerk.DOMINIO
                or " " in correo
            ):
                raise SystemExit(
                    f"Fila {n}: el correo debe terminar en {clerk.DOMINIO}. "
                    "No se tocó nada."
                )
            filas.append(Fila(correo, *valores[1:]))
    if len({f.correo for f in filas}) != len(filas):
        raise SystemExit("Hay correos repetidos en el CSV. No se tocó nada.")
    return filas


async def registrar(
    session: AsyncSession, filas: list[Fila], periodo: PeriodoEnCurso
) -> list[tuple[Persona, str]]:
    """Deja a cada fila con persona, estudiante, matrícula y deuda (sin commit).

    Devuelve cada persona con su código. Se detiene si una fila es un ficticio o no es
    estudiante, o si una sección ya llegó a su cupo.
    """
    base = await session.scalar(
        select(Estudiante).where(Estudiante.codigo == CODIGOS_FICTICIOS[0])
    )
    concepto = await session.scalar(
        select(ConceptoPago).where(ConceptoPago.nombre == datos.MATRICULA)
    )
    if base is None or concepto is None:
        raise SystemExit("Falta el seed de producción (app.seed.produccion).")
    oferta = (
        await session.execute(
            select(Seccion.id, Seccion.cupo).where(Seccion.periodo_id == periodo.id)
        )
    ).all()
    grupos: dict[int, list[int]] = {s: [] for s, _ in oferta}
    for seccion_id, grupo_id in await session.execute(
        select(Grupo.seccion_id, Grupo.id).where(Grupo.seccion_id.in_(grupos))
    ):
        grupos[seccion_id].append(grupo_id)
    ocupados = await matricula.contar_alumnos(session, list(grupos))
    ultimo = await session.scalar(
        select(func.max(Estudiante.codigo)).where(
            Estudiante.codigo >= f"{PREFIJO_CODIGO}{PRIMER_REAL}"
        )
    )
    siguiente = int(ultimo[-3:]) + 1 if ultimo else PRIMER_REAL

    alumnos: list[tuple[Persona, str]] = []
    for f in filas:
        persona = await session.scalar(
            select(Persona).where(Persona.correo == f.correo)
        )
        if persona is None:
            persona = Persona(
                nombres=f.nombres,
                apellido_paterno=f.paterno,
                apellido_materno=f.materno,
                correo=f.correo,
            )
            session.add(persona)
            await session.flush()
            codigo = f"{PREFIJO_CODIGO}{siguiente}"
            siguiente += 1
            session.add(
                Estudiante(
                    persona_id=persona.id,
                    codigo=codigo,
                    plan_id=base.plan_id,
                    sede_id=base.sede_id,
                    periodo_ingreso_id=base.periodo_ingreso_id,
                )
            )
        else:
            existente = await session.get(Estudiante, persona.id)
            if existente is None:
                raise SystemExit(f"{f.correo} ya es de alguien que no es estudiante.")
            if existente.codigo in CODIGOS_FICTICIOS:
                raise SystemExit(
                    f"{f.correo} es el correo de un estudiante ficticio "
                    f"({existente.codigo}). No se tocó nada."
                )
            codigo = existente.codigo
        tiene_matricula = await session.scalar(
            select(Matricula.id).where(
                Matricula.estudiante_id == persona.id,
                Matricula.periodo_id == periodo.id,
            )
        )
        if tiene_matricula is None:
            # Cada grupo tiene el mismo cupo que su sección: basta mirar la sección.
            if any(ocupados[s] >= cupo for s, cupo in oferta):
                raise SystemExit(
                    "Una sección ya llegó a su cupo (22): caben 12 reales. "
                    "No se tocó nada."
                )
            await matricular(
                session,
                [(persona.id, codigo, grupos)],
                periodo.id,
                ahora(),
            )
            for s in ocupados:
                ocupados[s] += 1
        codigo_pago = f"{codigo}-{periodo.codigo[2:]}-0001"
        if (
            await session.scalar(
                select(Deuda.id).where(Deuda.codigo_pago == codigo_pago)
            )
            is None
        ):
            session.add(
                Deuda(
                    persona_id=persona.id,
                    concepto_id=concepto.id,
                    periodo_id=periodo.id,
                    codigo_pago=codigo_pago,
                    monto_centimos=concepto.monto_centimos,
                    moneda=concepto.moneda,
                    emitida_el=hoy(),
                    vence_el=hoy() + timedelta(days=30),
                )
            )
        alumnos.append((persona, codigo))
    await session.flush()
    return alumnos


async def main(ruta: Path) -> None:
    filas = leer(ruta)
    if not settings.clerk_secret_key:
        raise SystemExit("Falta CLERK_SECRET_KEY en el .env: no se tocó nada.")
    try:
        async with (
            clerk.Clerk(bearer_auth=settings.clerk_secret_key) as cliente,
            session_factory() as session,
        ):
            periodo = await programacion.periodo_actual(session)
            if periodo is None:
                raise SystemExit("Hoy no hay un periodo en curso: no se tocó nada.")
            alumnos = await registrar(session, filas, periodo)
            await session.commit()
            raiz = await clerk.organizacion_raiz(session)
            for persona, codigo in alumnos:
                try:
                    usuario, estado = await clerk.asegurar_cuenta(
                        cliente, session, persona, "estudiante", raiz, persona.correo
                    )
                except clerk.CuentaAjena:
                    raise SystemExit(
                        f"Clerk ya tiene la cuenta del estudiante {codigo} con "
                        f"external_id {persona.id} y otro correo: no se tocó. "
                        "Bórrala en Clerk o revisa el orden del CSV."
                    ) from None
                await session.commit()
                print(f"{codigo} · {usuario.id} · {estado}")
    except ClerkBaseError as e:
        raise SystemExit(f"Clerk rechazó la petición ({e.status_code}): {e}") from e
    finally:
        await engine.dispose()
    print(f"{len(alumnos)} estudiantes reales.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    asyncio.run(main(parser.parse_args().csv))
