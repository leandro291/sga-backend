from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import date
from pathlib import Path
from typing import IO, Any

import cloudinary.uploader
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings

# pytest nunca usa la base de desarrollo: `sga` pasa a `sga_test`. Esto va antes de que
# se importe `app.core.db`, que crea el engine con la URL de `settings`.
_url = make_url(settings.database_url)
if not (_url.database or "").endswith("_test"):
    settings.database_url = _url.set(database=f"{_url.database}_test").render_as_string(
        hide_password=False
    )
settings.fecha_demo = date(2026, 12, 3)
# `sembrar` se niega con ENTORNO=produccion: pytest siempre corre como desarrollo.
settings.entorno = "desarrollo"
# Las claves de Stripe del .env no entran a pytest: ver la fixture `claves_falsas`.
settings.stripe_secret_key = settings.stripe_webhook_secret = None
settings.pagos_url_retorno = "http://localhost:5173/deudas"


@pytest.fixture(scope="session", autouse=True)
def base_de_pruebas() -> None:
    """Se niega a correr si el engine no apunta a una base `_test`; si sí, la migra."""
    from app.core.db import engine

    nombre = engine.url.database or ""
    if not nombre.endswith("_test"):
        pytest.exit(
            f"pytest exige una base _test y el engine apunta a «{nombre}»: "
            "algo importó app.core.db antes que el conftest.",
            returncode=2,
        )
    raiz = Path(__file__).parent.parent
    command.upgrade(Config(str(raiz / "alembic.ini")), "head")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def claves_falsas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_falsa")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_falso")


@pytest.fixture
async def sesion_demo() -> AsyncIterator[AsyncSession]:
    """Sesión sobre el seed cargado (lo carga si falta), sin ningún `usuario`."""
    from app.core.db import engine, session_factory
    from app.modules.identidad.models import Usuario, UsuarioRol
    from app.modules.matricula.models import Estudiante
    from app.modules.pagos.models import ConceptoPago
    from app.seed import datos, sembrar

    # Otros tests pueden dejar conexiones de un bucle ya cerrado: se descartan.
    await engine.dispose(close=False)
    async with session_factory() as session:
        alejandra = select(Estudiante).where(Estudiante.codigo == datos.ALEJANDRA)
        # Sin conceptos de pago, el seed es anterior a las deudas: se vuelve a cargar.
        if (
            await session.scalar(alejandra) is None
            or await session.scalar(select(ConceptoPago.id).limit(1)) is None
        ):
            await sembrar(session)
        await session.execute(delete(UsuarioRol))
        await session.execute(delete(Usuario))
        await session.commit()
        yield session
    await engine.dispose()  # el siguiente test corre en otro bucle de eventos


@pytest.fixture
async def matricula_2026b_alejandra(sesion_demo: AsyncSession) -> int:
    """El `id` de la matrícula 2026B (completada) de Alejandra, en el seed."""
    from app.modules.matricula.models import Matricula
    from app.seed import datos

    numero = datos.NUMEROS_ALEJANDRA["2026B"]
    return (
        await sesion_demo.execute(
            select(Matricula.id).where(Matricula.numero == numero)
        )
    ).scalar_one()


@pytest.fixture
async def en_borrador(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
) -> AsyncIterator[None]:
    """La matrícula 2026B de Alejandra en borrador; al terminar, la devuelve."""
    from app.modules.matricula.models import Matricula

    original = await sesion_demo.scalar(
        select(Matricula.estado).where(Matricula.id == matricula_2026b_alejandra)
    )
    antes = update(Matricula).where(Matricula.id == matricula_2026b_alejandra)
    await sesion_demo.execute(antes.values(estado="borrador"))
    await sesion_demo.commit()
    yield
    await sesion_demo.execute(antes.values(estado=original))
    await sesion_demo.commit()


@pytest.fixture
async def completada_2027a_alejandra(sesion_demo: AsyncSession) -> AsyncIterator[int]:
    """La matrícula 2027A de Alejandra (borrador en el seed) completada; al terminar, la
    devuelve a borrador. Da su `id`."""
    from app.modules.matricula.models import Matricula
    from app.seed import datos

    fila = update(Matricula).where(Matricula.numero == datos.NUMEROS_ALEJANDRA["2027A"])
    await sesion_demo.execute(fila.values(estado="completado"))
    await sesion_demo.commit()
    yield (
        await sesion_demo.execute(
            select(Matricula.id).where(
                Matricula.numero == datos.NUMEROS_ALEJANDRA["2027A"]
            )
        )
    ).scalar_one()
    await sesion_demo.execute(fila.values(estado="borrador"))
    await sesion_demo.commit()


@pytest.fixture
async def fijar_deuda(
    sesion_demo: AsyncSession,
) -> AsyncIterator[Callable[[str, bool], Awaitable[None]]]:
    """`await fijar_deuda(codigo, valor)` quita (deuda) o pone (sin deuda) el pago del
    derecho 2027A de un estudiante; al terminar, deja los pagos que tenía."""
    from app.core.fecha import ahora
    from app.modules.pagos.models import Deuda, Pago

    columnas = [c for c in Pago.__table__.c if c.name != "id"]
    originales: dict[int, list[dict[str, Any]]] = {}

    async def fijar(codigo: str, valor: bool) -> None:
        deuda = (
            await sesion_demo.execute(
                select(Deuda).where(Deuda.codigo_pago == f"{codigo}-27A-0001")
            )
        ).scalar_one()
        suyos = Pago.deuda_id == deuda.id
        if deuda.id not in originales:
            filas = await sesion_demo.execute(select(*columnas).where(suyos))
            originales[deuda.id] = [dict(f) for f in filas.mappings()]
        await sesion_demo.execute(delete(Pago).where(suyos))
        if not valor:
            sesion_demo.add(
                Pago(
                    deuda_id=deuda.id,
                    estado="succeeded",
                    monto_centimos=deuda.monto_centimos,
                    moneda=deuda.moneda,
                    recibo=f"PRUEBA-{deuda.id}",
                    pagado_en=ahora(),
                )
            )
        await sesion_demo.commit()

    yield fijar
    for deuda_id, filas in originales.items():
        await sesion_demo.execute(delete(Pago).where(Pago.deuda_id == deuda_id))
        sesion_demo.add_all(Pago(**f) for f in filas)
    await sesion_demo.commit()


@pytest.fixture
async def cuentas(sesion_demo: AsyncSession) -> tuple[dict[str, str], dict[str, str]]:
    """Enlaza a Alejandra y al docente; devuelve sus claims."""
    from app.modules.identidad.service import enlazar_usuario
    from app.seed.clerk import organizacion_raiz, personas_demo

    personas = await personas_demo(sesion_demo)
    raiz = await organizacion_raiz(sesion_demo)
    alejandra, villanueva = personas["estudiante"], personas["docente"]
    await enlazar_usuario(sesion_demo, alejandra.id, "user_a", "estudiante", raiz)
    await enlazar_usuario(sesion_demo, villanueva.id, "user_d", "docente", raiz)
    await sesion_demo.commit()
    return (
        {"sub": "user_a", "external_id": str(alejandra.id)},
        {"sub": "user_d", "external_id": str(villanueva.id)},
    )


@pytest.fixture
async def documentos_limpios(sesion_demo: AsyncSession) -> AsyncIterator[None]:
    """Al terminar, borra los `documento` y su auditoría que dejó el test."""
    from app.modules.auditoria.models import Auditoria
    from app.modules.constancias.models import Documento

    yield
    await sesion_demo.execute(delete(Documento))
    await sesion_demo.execute(delete(Auditoria).where(Auditoria.tabla == "documento"))
    await sesion_demo.commit()


class CloudinaryFalso:
    """Reemplaza `upload` y `destroy`: anota sus argumentos y no usa la red."""

    RESULTADO = {
        "asset_id": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4",
        "resource_type": "raw",
        "version": 1765000000,
        "bytes": 1234,
    }

    def __init__(self) -> None:
        self.subidas: list[dict[str, Any]] = []
        self.borrados: list[tuple[str, dict[str, Any]]] = []
        self.error: Exception | None = None

    def upload(self, archivo: IO[bytes], **opciones: Any) -> dict[str, Any]:
        if self.error:
            raise self.error
        self.subidas.append(opciones)
        return {**self.RESULTADO, "public_id": opciones["public_id"]}

    def destroy(self, public_id: str, **opciones: Any) -> dict[str, str]:
        self.borrados.append((public_id, opciones))
        return {"result": "ok"}


@pytest.fixture
def falso(monkeypatch: pytest.MonkeyPatch) -> CloudinaryFalso:
    falso = CloudinaryFalso()
    monkeypatch.setattr(settings, "cloudinary_cloud_name", "demo")
    monkeypatch.setattr(settings, "cloudinary_api_key", "123")
    monkeypatch.setattr(settings, "cloudinary_api_secret", "secreto")
    monkeypatch.setattr(cloudinary.uploader, "upload", falso.upload)
    monkeypatch.setattr(cloudinary.uploader, "destroy", falso.destroy)
    return falso


@pytest.fixture
async def villanueva(sesion_demo: AsyncSession) -> int:
    """El `persona_id` del Dr. Villanueva, el docente de demo."""
    from app.seed.clerk import personas_demo

    return (await personas_demo(sesion_demo))["docente"].id


@pytest.fixture
async def secciones_2026b(
    sesion_demo: AsyncSession, villanueva: int
) -> dict[tuple[str, str], int]:
    """(curso, sección) → `id`, de las secciones 2026B de Villanueva."""
    from app.modules.planes_estudio.models import Curso
    from app.modules.programacion.models import Periodo, Seccion

    filas = await sesion_demo.execute(
        select(Curso.codigo, Seccion.codigo, Seccion.id)
        .join(Seccion, Seccion.curso_id == Curso.id)
        .join(Periodo, Periodo.id == Seccion.periodo_id)
        .where(Periodo.codigo == "2026B", Seccion.docente_id == villanueva)
    )
    return {(curso, seccion): i for curso, seccion, i in filas}
