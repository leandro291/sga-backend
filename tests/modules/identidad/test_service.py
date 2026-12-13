import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.estructura_academica.service import departamento_id
from app.modules.identidad.models import Usuario, UsuarioRol
from app.modules.identidad.service import (
    buscar_por_sub,
    crear_docente,
    enlazar_usuario,
    es_docente,
    nombre_completo,
    nombres_con_apellidos,
    nombres_de_docentes,
    persona_con_correo,
)
from app.seed.clerk import organizacion_raiz, personas_demo


@pytest.mark.anyio
async def test_enlazar_usuario_es_idempotente(sesion_demo: AsyncSession):
    alejandra = (await personas_demo(sesion_demo))["estudiante"]
    raiz = await organizacion_raiz(sesion_demo)
    for _ in range(2):
        await enlazar_usuario(sesion_demo, alejandra.id, "user_a", "estudiante", raiz)
    for tabla in (Usuario, UsuarioRol):
        filas = await sesion_demo.scalar(select(func.count()).select_from(tabla))
        assert filas == 1


@pytest.mark.anyio
async def test_nombres_de_docentes_con_grado(sesion_demo: AsyncSession):
    personas = await personas_demo(sesion_demo)
    docente, alumna = personas["docente"], personas["estudiante"]
    # Quien no es docente no sale.
    assert await nombres_de_docentes(sesion_demo, [docente.id, alumna.id]) == {
        docente.id: "Dr. Jorge Villanueva"
    }


@pytest.mark.anyio
async def test_nombres_con_apellidos(sesion_demo: AsyncSession):
    alumna = (await personas_demo(sesion_demo))["estudiante"]
    assert await nombres_con_apellidos(sesion_demo, [alumna.id]) == {
        alumna.id: "Quispe Huamán, Alejandra"
    }


@pytest.mark.anyio
async def test_crear_docente_y_buscar_por_sub(sesion_demo: AsyncSession):
    raiz = await organizacion_raiz(sesion_demo)
    depto = await departamento_id(sesion_demo)
    persona_id = await crear_docente(
        sesion_demo, "Ana", "Paz", "", "apaz@unac.edu.pe", "Lic.", depto
    )
    await enlazar_usuario(sesion_demo, persona_id, "user_nuevo", "docente", raiz)
    yo = await buscar_por_sub(sesion_demo, "user_nuevo")
    assert yo and yo.persona_id == persona_id and yo.roles == ["docente"]
    assert await buscar_por_sub(sesion_demo, "otro") is None
    assert await persona_con_correo(sesion_demo, "APAZ@unac.edu.pe") == persona_id
    assert await es_docente(sesion_demo, persona_id)
    await sesion_demo.rollback()


@pytest.mark.anyio
async def test_nombre_completo_sin_materno_no_deja_espacio(sesion_demo: AsyncSession):
    alumna = (await personas_demo(sesion_demo))["estudiante"]
    assert await nombre_completo(sesion_demo, alumna.id) == "Alejandra Quispe Huamán"
    alumna.apellido_materno = ""
    assert await nombre_completo(sesion_demo, alumna.id) == "Alejandra Quispe"
    await sesion_demo.rollback()
