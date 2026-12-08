import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


# Sin filas padre: PostgreSQL comprueba el CHECK al insertar y la FK al final.
@pytest.mark.anyio
@pytest.mark.parametrize(
    ("insert", "check"),
    [
        (
            "INSERT INTO calificacion (evaluacion_id, detalle_id, nota) "
            "VALUES (1, 1, 21)",
            "ck_calificacion_nota_rango",
        ),
        (
            "INSERT INTO unidad (seccion_id, numero, nombre) VALUES (1, 5, 'Unidad 5')",
            "ck_unidad_numero_rango",
        ),
        (
            "INSERT INTO evento_calendario (periodo_id, tipo, nombre, inicio, fin) "
            "VALUES (1, 'fin_unidad', 'Fin de la U1', '2026-04-11', '2026-04-11')",
            "ck_evento_calendario_unidad_numero_solo_fin_unidad",
        ),
        (
            "INSERT INTO material (seccion_id, semana, tipo, titulo, "
            "cloudinary_asset_id, cloudinary_public_id, cloudinary_resource_type, "
            "cloudinary_version, formato, bytes) VALUES (1, 1, 'archivo', 'Grande', "
            "'a', 'p', 'raw', 1, 'pdf', 10485761)",
            "ck_material_bytes_max_10_mb",
        ),
    ],
)
async def test_check_rechaza_fila_invalida(insert: str, check: str):
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:  # nunca hace commit
            with pytest.raises(IntegrityError, match=check):
                await conn.execute(text(insert))
    finally:
        await engine.dispose()
