import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import date
from typing import Any, NamedTuple

import pytest
from fastapi import Request
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.core.fecha import ahora
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.evaluacion import avance
from app.modules.identidad.models import Persona, Usuario, UsuarioRol
from app.modules.identidad.service import enlazar_usuario
from app.modules.matricula import service
from app.modules.matricula.models import (
    DetalleMatricula,
    DetalleMatriculaGrupo,
    Estudiante,
    Matricula,
)
from app.modules.pagos.models import Deuda, Pago
from app.modules.planes_estudio.models import Curso, PlanEstudios, Prerrequisito
from app.modules.programacion.models import EventoCalendario, Grupo, Periodo, Seccion
from app.seed import datos
from app.seed.clerk import organizacion_raiz, personas_demo

pytestmark = pytest.mark.anyio

FijarDeuda = Callable[[str, bool], Awaitable[None]]


class Escena(NamedTuple):
    alejandra: dict[str, str]
    docente: dict[str, str]
    otro: dict[str, str]  # otro alumno de la cohorte 2024B, sin matrícula 2027A
    borrador: int  # la matrícula 2027A de Alejandra
    anterior: int  # su matrícula 2026B


async def _id_de(session: AsyncSession, numero: str) -> int:
    fila = select(Matricula.id).where(Matricula.numero == numero)
    return (await session.execute(fila)).scalar_one()


async def _detalles(session: AsyncSession, matricula_id: int) -> dict[int, set[int]]:
    """Sección → sus grupos, de cada detalle de la matrícula."""
    filas = await session.execute(
        select(DetalleMatricula.seccion_id, DetalleMatriculaGrupo.grupo_id)
        .outerjoin(
            DetalleMatriculaGrupo,
            DetalleMatriculaGrupo.detalle_id == DetalleMatricula.id,
        )
        .where(DetalleMatricula.matricula_id == matricula_id)
    )
    detalles: dict[int, set[int]] = {}
    for seccion_id, grupo_id in filas:
        detalles.setdefault(seccion_id, set())
        if grupo_id is not None:
            detalles[seccion_id].add(grupo_id)
    return detalles


async def _borrar_detalles(session: AsyncSession, matriculas: Any) -> None:
    """Borra los detalles (y sus grupos) de `matriculas`: ids o un SELECT de ids."""
    de_ellas = select(DetalleMatricula.id).where(
        DetalleMatricula.matricula_id.in_(matriculas)
    )
    await session.execute(
        delete(DetalleMatriculaGrupo).where(
            DetalleMatriculaGrupo.detalle_id.in_(de_ellas)
        )
    )
    await session.execute(
        delete(DetalleMatricula).where(DetalleMatricula.matricula_id.in_(matriculas))
    )


async def _valores(session: AsyncSession, clave: Any, valor: Any) -> dict[Any, Any]:
    return {k: v for k, v in await session.execute(select(clave, valor))}


async def _restaurar(
    session: AsyncSession, clave: Any, valor: Any, original: dict[Any, Any]
) -> None:
    """Devuelve `valor` a lo que tenía en `original` (por `clave`) donde cambió."""
    for k, v in (await _valores(session, clave, valor)).items():
        if original[k] != v:
            await session.execute(
                update(clave.class_).where(clave == k).values({valor.key: original[k]})
            )


@pytest.fixture
async def escena_real(
    sesion_demo: AsyncSession,
    fijar_deuda: FijarDeuda,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[Escena]:
    """Fija hoy en 2026-12-19 (venció la U4 de 2026B: se puede matricular 2027A),
    enlaza las cuentas, deja a Alejandra sin deuda y, al terminar, restaura el
    borrador 2027A de Alejandra, los estados y fechas de las matrículas, su deuda,
    los máximos de créditos, los cupos y los correquisitos, y borra las matrículas y la
    auditoría nuevas."""
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))
    personas = await personas_demo(sesion_demo)
    raiz = await organizacion_raiz(sesion_demo)
    alejandra, villanueva = personas["estudiante"], personas["docente"]
    otro = await sesion_demo.scalar(
        select(func.min(Estudiante.persona_id)).where(
            Estudiante.periodo_ingreso_id
            == select(Periodo.id).where(Periodo.codigo == "2024B").scalar_subquery(),
            Estudiante.persona_id != alejandra.id,
        )
    )
    assert otro is not None
    await enlazar_usuario(sesion_demo, alejandra.id, "user_a", "estudiante", raiz)
    await enlazar_usuario(sesion_demo, villanueva.id, "user_d", "docente", raiz)
    await enlazar_usuario(sesion_demo, otro, "user_o", "estudiante", raiz)
    await sesion_demo.commit()
    borrador = await _id_de(sesion_demo, datos.NUMEROS_ALEJANDRA["2027A"])
    anterior = await _id_de(sesion_demo, datos.NUMEROS_ALEJANDRA["2026B"])
    original = await _detalles(sesion_demo, borrador)
    alejandra_claims = {"sub": "user_a", "external_id": str(alejandra.id)}
    ultima_matricula = await sesion_demo.scalar(select(func.max(Matricula.id)))
    ultima_auditoria = await sesion_demo.scalar(select(func.max(Auditoria.id))) or 0
    columnas = (
        (Matricula.id, Matricula.estado),
        (Matricula.id, Matricula.completada_en),
        (Periodo.id, Periodo.max_creditos),
        (Seccion.id, Seccion.cupo),
        (Grupo.id, Grupo.cupo),
    )
    originales = [await _valores(sesion_demo, c, v) for c, v in columnas]
    await fijar_deuda(datos.ALEJANDRA, False)
    correquisitos = [
        tuple(fila)
        for fila in await sesion_demo.execute(
            select(Prerrequisito.curso_id, Prerrequisito.requisito_id).where(
                Prerrequisito.tipo == "correquisito"
            )
        )
    ]

    yield Escena(
        alejandra_claims,
        {"sub": "user_d", "external_id": str(villanueva.id)},
        {"sub": "user_o", "external_id": str(otro)},
        borrador,
        anterior,
    )

    await sesion_demo.rollback()  # lo que dejó un test a medias
    nuevas = select(Matricula.id).where(Matricula.id > ultima_matricula)
    await _borrar_detalles(sesion_demo, nuevas)
    await sesion_demo.execute(delete(Matricula).where(Matricula.id > ultima_matricula))
    for (clave, valor), previo in zip(columnas, originales, strict=True):
        await _restaurar(sesion_demo, clave, valor, previo)
    await sesion_demo.execute(
        delete(Prerrequisito).where(
            Prerrequisito.tipo == "correquisito",
            tuple_(Prerrequisito.curso_id, Prerrequisito.requisito_id).not_in(
                correquisitos
            ),
        )
    )
    if await _detalles(sesion_demo, borrador) != original:
        await _borrar_detalles(sesion_demo, [borrador])
        for seccion_id, grupos in original.items():
            detalle = DetalleMatricula(matricula_id=borrador, seccion_id=seccion_id)
            sesion_demo.add(detalle)
            await sesion_demo.flush()
            sesion_demo.add_all(
                DetalleMatriculaGrupo(detalle_id=detalle.id, grupo_id=g) for g in grupos
            )
    await sesion_demo.execute(delete(Auditoria).where(Auditoria.id > ultima_auditoria))
    await sesion_demo.commit()


@pytest.fixture
async def escena(escena_real: Escena, monkeypatch: pytest.MonkeyPatch) -> Escena:
    """`escena_real` sin la nota mínima: Alejandra desaprobó ISEE501, 502 y 504 en
    2026B y su borrador 2027A del seed incluye ISEE602 y 603 (piden 504), así que estas
    pruebas arman su matrícula como si hubiera aprobado todo. Las de `escena_real`
    usan la regla de 11 (regla 10)."""
    monkeypatch.setattr(avance, "NOTA_APROBATORIA", 0)
    return escena_real


Par = dict[str, int | None]  # {"seccion": id, "grupo": id | None}


async def _pedir(
    claims: dict[str, str] | None,
    secciones: list[Par] | None = None,
    *,
    completar: bool = False,
) -> Response:
    """GET o, con `secciones`, PUT /matricula (o POST /matricula/completar); el token
    se reemplaza por `claims`."""
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            if completar:
                return await ac.post("/api/v1/matricula/completar")
            if secciones is None:
                return await ac.get("/api/v1/matricula")
            return await ac.put("/api/v1/matricula", json={"secciones": secciones})
    finally:
        app.dependency_overrides.clear()


def _curso(matricula: dict[str, Any], codigo: str) -> dict[str, Any]:
    return next(c for c in matricula["cursos"] if c["codigo"] == codigo)


async def _estado(session: AsyncSession, matricula_id: int, estado: str) -> None:
    await session.execute(
        update(Matricula).where(Matricula.id == matricula_id).values(estado=estado)
    )
    await session.commit()


def _seccion(curso: dict[str, Any], codigo: str) -> dict[str, Any]:
    return next(s for s in curso["secciones"] if s["codigo"] == codigo)


def _grupo(seccion: dict[str, Any], codigo: str) -> int:
    return next(g["id"] for g in seccion["grupos"] if g["codigo"] == codigo)


def _elegidas(matricula: dict[str, Any]) -> list[Par]:
    return [c["elegida"] for c in matricula["cursos"] if c["elegida"]]


async def _auditorias(session: AsyncSession, matricula_id: int) -> list[Auditoria]:
    return list(
        await session.scalars(
            select(Auditoria).where(
                Auditoria.tabla == "matricula", Auditoria.registro_id == matricula_id
            )
        )
    )


def _pares(elegidas: list[Par]) -> list[list[int | None]]:
    return sorted([e["seccion"], e["grupo"]] for e in elegidas)


async def test_lista_de_alejandra(escena: Escena):
    r = await _pedir(escena.alejandra)

    assert r.status_code == 200
    m = r.json()
    cabecera = {k: v for k, v in m.items() if k not in ("cursos", "validacion")}
    assert cabecera == {
        "periodo": "2027A",
        "plazo_inicio": "2027-03-15",
        "plazo_fin": "2027-03-26",
        "plan": "Plan de estudios 2023",
        "sede": "Callao",
        "deuda_pendiente": False,
        "max_creditos": 22,
        "numero": "52-1068204",
        "estado": "borrador",
        "habilita_desde": None,
    }
    # Sin ISEE304 ni 406 (sin sección), ni 706 (de 7.º) ni 8E2 (sin sección).
    assert [c["codigo"] for c in m["cursos"]] == [
        "ISEE601",
        "ISEE602",
        "ISEE603",
        "ISEE604",
        "ISEE605",
        "ISEE6E1",
        "ISEE8E1",
    ]
    elegidos = {c["codigo"] for c in m["cursos"] if c["elegida"] is not None}
    assert elegidos == {"ISEE601", "ISEE602", "ISEE603", "ISEE604"}


def _par(m: dict[str, Any], codigo: str, seccion: str, grupo: str | None) -> Par:
    """El `{seccion, grupo}` de esa sección (y grupo) del curso, con sus ids."""
    s = _seccion(_curso(m, codigo), seccion)
    return {"seccion": s["id"], "grupo": _grupo(s, grupo) if grupo else None}


async def test_validacion_de_alejandra(escena: Escena):
    m = (await _pedir(escena.alejandra)).json()

    assert m["validacion"] == {
        "creditos": 16,
        "cruces": [],
        "sin_cupo": [],
        "correquisitos": [],
    }


async def test_cruce_de_teoria(escena: Escena):
    m = (await _pedir(escena.alejandra)).json()

    r = await _pedir(
        escena.alejandra,
        [_par(m, "ISEE602", "01S", "90G"), _par(m, "ISEE603", "01S", "90G")],
    )

    assert r.status_code == 200
    assert r.json()["validacion"]["cruces"] == [
        {"cursos": ["ISEE602", "ISEE603"], "dia": 4, "inicio": "08:00:00"}
    ]


async def test_cruce_solo_del_grupo_elegido(escena: Escena):
    m = (await _pedir(escena.alejandra)).json()
    elegidas = [_par(m, "ISEE602", "01S", "90G"), _par(m, "ISEE8E1", "01S", "90G")]

    r = await _pedir(escena.alejandra, elegidas)
    assert r.status_code == 200
    assert [(c["dia"], c["inicio"]) for c in r.json()["validacion"]["cruces"]] == [
        (4, "09:40:00")
    ]

    elegidas[0] = _par(m, "ISEE602", "01S", "91G")
    r = await _pedir(escena.alejandra, elegidas)
    assert [(c["dia"], c["inicio"]) for c in r.json()["validacion"]["cruces"]] == [
        (4, "11:20:00")
    ]


async def test_libres_y_cupo_de_secciones_y_grupos(escena: Escena):
    m = (await _pedir(escena.alejandra)).json()

    isee601 = _curso(m, "ISEE601")
    s01 = _seccion(isee601, "01S")
    assert (s01["libres"], s01["cupo"]) == (21, 22)
    assert s01["bloques"] == [
        {"tipo": "T", "dia": 1, "inicio": "08:00:00", "fin": "09:40:00"}
    ]
    assert [(g["codigo"], g["libres"], g["cupo"]) for g in s01["grupos"]] == [
        ("90G", 10, 11),
        ("91G", 11, 11),
    ]
    assert isee601["elegida"] == {"seccion": s01["id"], "grupo": _grupo(s01, "90G")}

    # Práctica: en ISEE602 01S va en sus grupos; en 02S, en la sección.
    isee602 = _curso(m, "ISEE602")
    p01, p02 = _seccion(isee602, "01S"), _seccion(isee602, "02S")
    assert [b["tipo"] for b in p01["bloques"]] == ["T"]
    assert [
        (g["codigo"], g["libres"], g["cupo"], [b["tipo"] for b in g["bloques"]])
        for g in p01["grupos"]
    ] == [("90G", 11, 11, ["P"]), ("91G", 11, 11, ["P"])]
    assert (p02["grupos"], [b["tipo"] for b in p02["bloques"]]) == ([], ["T", "P"])
    assert isee602["elegida"] == {"seccion": p02["id"], "grupo": None}


async def test_no_lista_obligatorios_de_ciclos_siguientes(
    sesion_demo: AsyncSession, escena: Escena
):
    # ISEE706 (7.º) tiene su prerrequisito aprobado; con sección, igual no sale.
    seccion = Seccion(
        periodo_id=select(Periodo.id)
        .where(Periodo.codigo == "2027A")
        .scalar_subquery(),
        curso_id=select(Curso.id)
        .join(PlanEstudios, PlanEstudios.id == Curso.plan_id)
        .where(
            Curso.codigo == "ISEE706", PlanEstudios.nombre == "Plan de estudios 2023"
        )
        .scalar_subquery(),
        codigo="01S",
        docente_id=select(func.min(Seccion.docente_id)).scalar_subquery(),
        cupo=22,
        enlace_clase=None,
    )
    sesion_demo.add(seccion)
    await sesion_demo.commit()
    try:
        m = (await _pedir(escena.alejandra)).json()
    finally:
        await sesion_demo.delete(seccion)
        await sesion_demo.commit()

    assert "ISEE706" not in {c["codigo"] for c in m["cursos"]}


async def test_sin_prerrequisito_aprobado_no_se_lista(
    sesion_demo: AsyncSession, escena: Escena
):
    await _estado(sesion_demo, escena.anterior, "borrador")

    m = (await _pedir(escena.alejandra)).json()

    assert [c["codigo"] for c in m["cursos"]] == ["ISEE6E1"]


async def test_put_reemplaza_la_seccion_con_su_grupo_y_audita(
    sesion_demo: AsyncSession, escena: Escena
):
    antes = (await _pedir(escena.alejandra)).json()
    s02 = _seccion(_curso(antes, "ISEE601"), "02S")
    elegidas = _elegidas(antes)
    nuevo: Par = {"seccion": s02["id"], "grupo": _grupo(s02, "90G")}
    nuevas = [
        nuevo if e == _curso(antes, "ISEE601")["elegida"] else e for e in elegidas
    ]

    r = await _pedir(escena.alejandra, nuevas)

    assert r.status_code == 200
    assert _curso(r.json(), "ISEE601")["elegida"] == nuevo
    detalles = await _detalles(sesion_demo, escena.borrador)
    assert detalles == {e["seccion"]: {e["grupo"]} - {None} for e in nuevas}
    auditorias = await _auditorias(sesion_demo, escena.borrador)
    assert len(auditorias) == 1
    usuario = select(Usuario.id).where(
        Usuario.persona_id == int(escena.alejandra["external_id"])
    )
    assert auditorias[0].usuario_id == await sesion_demo.scalar(usuario)
    assert auditorias[0].accion == "actualizar"
    assert auditorias[0].cambios == {
        "secciones": {"antes": _pares(elegidas), "despues": _pares(nuevas)}
    }

    # Sin cambios no se audita otra vez.
    assert (await _pedir(escena.alejandra, nuevas)).status_code == 200
    assert len(await _auditorias(sesion_demo, escena.borrador)) == 1


async def test_put_cambia_solo_el_grupo(sesion_demo: AsyncSession, escena: Escena):
    antes = (await _pedir(escena.alejandra)).json()
    s01 = _seccion(_curso(antes, "ISEE601"), "01S")
    elegidas = _elegidas(antes)
    nuevo: Par = {"seccion": s01["id"], "grupo": _grupo(s01, "91G")}
    nuevas = [nuevo if e["seccion"] == s01["id"] else e for e in elegidas]

    r = await _pedir(escena.alejandra, nuevas)

    assert r.status_code == 200
    despues = _seccion(_curso(r.json(), "ISEE601"), "01S")
    assert [(g["codigo"], g["libres"]) for g in despues["grupos"]] == [
        ("90G", 11),
        ("91G", 10),
    ]
    assert (await _detalles(sesion_demo, escena.borrador))[s01["id"]] == {
        nuevo["grupo"]
    }
    auditorias = await _auditorias(sesion_demo, escena.borrador)
    assert [a.cambios for a in auditorias] == [
        {"secciones": {"antes": _pares(elegidas), "despues": _pares(nuevas)}}
    ]


async def test_put_valida_el_grupo(escena: Escena):
    m = (await _pedir(escena.alejandra)).json()
    s01 = _seccion(_curso(m, "ISEE601"), "01S")
    s02 = _seccion(_curso(m, "ISEE601"), "02S")
    isee605 = _seccion(_curso(m, "ISEE605"), "01S")
    isee602 = _seccion(_curso(m, "ISEE602"), "02S")
    falta = {"detail": "Elige un grupo de laboratorio o práctica."}

    r = await _pedir(
        escena.alejandra, [{"seccion": s01["id"], "grupo": _grupo(s02, "90G")}]
    )
    assert (r.status_code, r.json()) == (
        422,
        {"detail": "Ese grupo no es de esa sección."},
    )
    for seccion in (s01, isee605):
        r = await _pedir(escena.alejandra, [{"seccion": seccion["id"], "grupo": None}])
        assert (r.status_code, r.json()) == (422, falta)
    r = await _pedir(escena.alejandra, [{"seccion": isee602["id"], "grupo": None}])
    assert r.status_code == 200


async def test_put_invalido(sesion_demo: AsyncSession, escena: Escena):
    m = (await _pedir(escena.alejandra)).json()
    s01 = _seccion(_curso(m, "ISEE601"), "01S")
    s02 = _seccion(_curso(m, "ISEE601"), "02S")
    par01: Par = {"seccion": s01["id"], "grupo": _grupo(s01, "90G")}
    par02: Par = {"seccion": s02["id"], "grupo": _grupo(s02, "90G")}
    de_2026b = await sesion_demo.scalar(
        select(func.min(Seccion.id)).where(
            Seccion.periodo_id
            == select(Periodo.id).where(Periodo.codigo == "2026B").scalar_subquery()
        )
    )
    assert de_2026b is not None
    no_disponible = {"detail": "Esa sección no está disponible para ti."}

    r = await _pedir(escena.alejandra, [{"seccion": de_2026b, "grupo": None}])
    assert (r.status_code, r.json()) == (422, no_disponible)
    r = await _pedir(escena.alejandra, [par01, par02])
    assert (r.status_code, r.json()) == (
        422,
        {"detail": "Elige una sola sección por curso."},
    )

    await _estado(sesion_demo, escena.anterior, "borrador")  # ISEE601 sin habilitar
    r = await _pedir(escena.alejandra, [par01])
    assert (r.status_code, r.json()) == (422, no_disponible)

    await _estado(sesion_demo, escena.borrador, "completado")
    r = await _pedir(escena.alejandra, [par01])
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "La matrícula ya está completada."},
    )


async def test_estudiante_sin_matricula_la_crea_al_guardar(
    sesion_demo: AsyncSession, escena: Escena
):
    r = await _pedir(escena.otro)
    assert r.status_code == 200
    assert (r.json()["numero"], r.json()["estado"]) == (None, None)
    mayor = await sesion_demo.scalar(select(func.max(Matricula.numero)))
    assert mayor is not None

    r = await _pedir(escena.otro, [])

    assert r.status_code == 200
    numero = f"52-{int(mayor.removeprefix('52-')) + 1:07d}"
    assert (r.json()["numero"], r.json()["estado"]) == (numero, "borrador")
    creada = (
        await sesion_demo.execute(
            select(Matricula.id, Matricula.ciclo).where(Matricula.numero == numero)
        )
    ).one()
    assert creada.ciclo == 6  # ingresó en 2024B
    cambios = await sesion_demo.scalar(
        select(Auditoria.cambios).where(
            Auditoria.tabla == "matricula",
            Auditoria.registro_id == creada.id,
            Auditoria.accion == "crear",
        )
    )
    assert cambios == {"secciones": {"antes": None, "despues": []}}


def _claims_de_la_cabecera(request: Request) -> dict[str, str]:
    """Para dos alumnos a la vez: cada petición dice quién es en `x-claims`."""
    return json.loads(request.headers["x-claims"])


async def _cupo(session: AsyncSession, tabla: Any, id_: Any, cupo: int) -> None:
    await session.execute(update(tabla).where(tabla.id == id_).values(cupo=cupo))
    await session.commit()


async def _ocupados(session: AsyncSession, seccion_id: Any) -> int:
    return (
        await session.scalar(
            select(func.count()).where(DetalleMatricula.seccion_id == seccion_id)
        )
    ) or 0


async def test_put_sin_cupo_de_seccion(sesion_demo: AsyncSession, escena: Escena):
    m = (await _pedir(escena.alejandra)).json()
    isee605 = _par(m, "ISEE605", "01S", "90G")
    assert (await _pedir(escena.otro, [isee605])).status_code == 200
    await _cupo(sesion_demo, Seccion, isee605["seccion"], 1)
    elegidas = [*_elegidas(m), isee605]

    r = await _pedir(escena.alejandra, elegidas)

    assert (r.status_code, r.json()) == (
        409,
        {"detail": "Esa sección ya no tiene cupo."},
    )
    despues = (await _pedir(escena.alejandra)).json()
    assert _pares(_elegidas(despues)) == _pares(_elegidas(m))


async def test_put_sin_cupo_de_grupo(sesion_demo: AsyncSession, escena: Escena):
    m = (await _pedir(escena.alejandra)).json()
    resto = [e for e in _elegidas(m) if e != _curso(m, "ISEE601")["elegida"]]
    g91 = _par(m, "ISEE601", "01S", "91G")
    assert (await _pedir(escena.otro, [g91])).status_code == 200
    await _cupo(sesion_demo, Grupo, g91["grupo"], 1)

    r = await _pedir(escena.alejandra, [*resto, g91])
    assert (r.status_code, r.json()) == (409, {"detail": "Ese grupo ya no tiene cupo."})

    # Con su grupo actual (90G) lleno, cambiarse a otro con lugar sí se puede.
    g90 = _curso(m, "ISEE601")["elegida"]["grupo"]
    await _cupo(sesion_demo, Grupo, g90, 1)
    await _cupo(sesion_demo, Grupo, g91["grupo"], 2)
    assert (await _pedir(escena.alejandra, [*resto, g91])).status_code == 200


async def test_put_cambia_de_grupo_con_su_seccion_llena(
    sesion_demo: AsyncSession, escena: Escena
):
    m = (await _pedir(escena.alejandra)).json()
    resto = [e for e in _elegidas(m) if e != _curso(m, "ISEE601")["elegida"]]
    g91 = _par(m, "ISEE601", "01S", "91G")
    # Alejandra ocupa el último cupo de la sección: igual puede cambiar de grupo.
    await _cupo(
        sesion_demo,
        Seccion,
        g91["seccion"],
        await _ocupados(sesion_demo, g91["seccion"]),
    )

    assert (await _pedir(escena.alejandra, [*resto, g91])).status_code == 200


async def test_dos_put_a_la_vez_no_pasan_el_cupo(
    sesion_demo: AsyncSession, escena: Escena
):
    m = (await _pedir(escena.alejandra)).json()
    isee605 = _par(m, "ISEE605", "01S", "90G")
    await _cupo(sesion_demo, Seccion, isee605["seccion"], 1)

    app.dependency_overrides[claims_del_token] = _claims_de_la_cabecera
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            respuestas = await asyncio.gather(
                *(
                    ac.put(
                        "/api/v1/matricula",
                        json={"secciones": [isee605]},
                        headers={"x-claims": json.dumps(quien)},
                    )
                    for quien in (escena.alejandra, escena.otro)
                )
            )
    finally:
        app.dependency_overrides.clear()

    assert sorted(r.status_code for r in respuestas) == [200, 409]
    assert await _ocupados(sesion_demo, isee605["seccion"]) == 1


async def test_put_con_numero_repetido_responde_409(
    sesion_demo: AsyncSession, escena: Escena, monkeypatch: pytest.MonkeyPatch
):
    async def crear_repetido(
        session: AsyncSession, estudiante: Estudiante, periodo_id: int
    ):
        matricula = Matricula(
            numero=datos.NUMEROS_ALEJANDRA["2027A"],
            estudiante_id=estudiante.persona_id,
            periodo_id=periodo_id,
            estado="borrador",
            ciclo=6,
            completada_en=None,
        )
        session.add(matricula)
        await session.flush()
        return matricula

    monkeypatch.setattr(service, "_crear", crear_repetido)

    r = await _pedir(escena.otro, [])

    assert (r.status_code, r.json()) == (
        409,
        {"detail": "Otra matrícula se guardó a la vez; inténtalo de nuevo."},
    )
    borradores = select(func.count()).where(
        Matricula.estudiante_id == int(escena.otro["external_id"]),
        Matricula.estado == "borrador",
    )
    assert await sesion_demo.scalar(borradores) == 0


async def _rechazo(r: Response, motivos: str, estado: int = 422) -> None:
    assert (r.status_code, r.json()) == (
        estado,
        {"detail": f"No puedes matricularte: {motivos}"},
    )


async def test_matricular_con_deuda_se_rechaza(escena: Escena, fijar_deuda: FijarDeuda):
    await fijar_deuda(datos.ALEJANDRA, True)
    r = await _pedir(escena.alejandra, completar=True)

    await _rechazo(r, "tienes una deuda pendiente")


async def test_matricular_audita_y_bloquea(sesion_demo: AsyncSession, escena: Escena):
    antes = await _detalles(sesion_demo, escena.borrador)

    r = await _pedir(escena.alejandra, completar=True)

    assert r.status_code == 200
    assert (r.json()["numero"], r.json()["estado"]) == (
        datos.NUMEROS_ALEJANDRA["2027A"],
        "completado",
    )
    completada_en = await sesion_demo.scalar(
        select(Matricula.completada_en).where(Matricula.id == escena.borrador)
    )
    assert completada_en is not None
    auditorias = await _auditorias(sesion_demo, escena.borrador)
    assert [(a.accion, a.cambios) for a in auditorias] == [
        ("actualizar", {"estado": {"antes": "borrador", "despues": "completado"}})
    ]

    # Bloqueada: ni otro POST ni un PUT la cambian.
    completada = {"detail": "La matrícula ya está completada."}
    r = await _pedir(escena.alejandra, completar=True)
    assert (r.status_code, r.json()) == (409, completada)
    r = await _pedir(escena.alejandra, [])
    assert (r.status_code, r.json()) == (409, completada)
    assert await _detalles(sesion_demo, escena.borrador) == antes
    assert len(await _auditorias(sesion_demo, escena.borrador)) == 1


async def test_matricular_pasa_el_maximo_de_creditos(
    sesion_demo: AsyncSession, escena: Escena, fijar_deuda: FijarDeuda
):
    otro = await service.codigo_de(sesion_demo, int(escena.otro["external_id"]))
    await fijar_deuda(otro, False)
    await sesion_demo.execute(update(Periodo).values(max_creditos=12))
    await sesion_demo.commit()

    r = await _pedir(escena.alejandra, completar=True)
    await _rechazo(r, "pasas de 12 créditos (llevas 16)")

    # Sin matrícula cuenta como 0 créditos.
    r = await _pedir(escena.otro, completar=True)
    await _rechazo(r, "elige al menos un curso")


async def test_matricular_con_cruce(sesion_demo: AsyncSession, escena: Escena):
    m = (await _pedir(escena.alejandra)).json()
    cruzados = [_par(m, "ISEE602", "01S", "90G"), _par(m, "ISEE603", "01S", "90G")]
    assert (await _pedir(escena.alejandra, cruzados)).status_code == 200

    r = await _pedir(escena.alejandra, completar=True)

    await _rechazo(r, "ISEE602 y ISEE603 se cruzan")


async def test_matricular_sin_cupo(sesion_demo: AsyncSession, escena: Escena):
    m = (await _pedir(escena.alejandra)).json()
    isee604 = _par(m, "ISEE604", "01S", "90G")
    assert (await _pedir(escena.otro, [isee604])).status_code == 200
    await _cupo(sesion_demo, Grupo, isee604["grupo"], 1)  # dos ocupan un cupo

    r = await _pedir(escena.alejandra, completar=True)

    await _rechazo(r, "ISEE604 no tiene cupo")


async def test_matricular_con_correquisito_faltante(
    sesion_demo: AsyncSession, escena: Escena
):
    plan = select(PlanEstudios.id).where(PlanEstudios.nombre == "Plan de estudios 2023")
    codigos = await sesion_demo.execute(
        select(Curso.codigo, Curso.id).where(
            Curso.plan_id == plan.scalar_subquery(),
            Curso.codigo.in_(["ISEE604", "ISEE605"]),
        )
    )
    ids = {codigo: id_ for codigo, id_ in codigos}
    sesion_demo.add(
        Prerrequisito(
            curso_id=ids["ISEE604"], requisito_id=ids["ISEE605"], tipo="correquisito"
        )
    )
    await sesion_demo.commit()

    r = await _pedir(escena.alejandra, completar=True)

    await _rechazo(r, "ISEE604 se lleva con ISEE605")


async def test_matricular_revisa_la_forma(sesion_demo: AsyncSession, escena: Escena):
    await _estado(sesion_demo, escena.anterior, "borrador")  # ISEE601 sin habilitar

    r = await _pedir(escena.alejandra, completar=True)

    assert (r.status_code, r.json()) == (
        422,
        {"detail": "Esa sección no está disponible para ti."},
    )


async def test_permisos(escena: Escena):
    for secciones, completar in ((None, False), ([], False), (None, True)):
        r = await _pedir(escena.docente, secciones, completar=completar)
        assert r.status_code == 403
        r = await _pedir(None, secciones, completar=completar)
        assert r.status_code == 401


_CONGELADA = (
    "Aún no puedes matricularte en el siguiente periodo: tu matrícula 2026B sigue en "
    "curso. Se habilita el 19/12/2026, cuando se cierren las actas."
)


@pytest.fixture
def congelada(escena_real: Escena, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hoy 2026-12-03: 2026B sigue en curso (su U4 vence el 18). Depende de
    `escena_real`, que fija otro día, para ir después."""
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 3))


@pytest.mark.usefixtures("congelada")
async def test_congelada_muestra_la_matricula_en_curso(escena_real: Escena):
    r = await _pedir(escena_real.alejandra)

    assert r.status_code == 200
    m = r.json()
    assert {k: v for k, v in m.items() if k not in ("cursos", "validacion")} == {
        "periodo": "2026B",
        "plazo_inicio": "2026-08-17",
        "plazo_fin": "2026-08-28",
        "plan": "Plan de estudios 2023",
        "sede": "Callao",
        "deuda_pendiente": False,
        "max_creditos": m["max_creditos"],
        "numero": "52-1041877",
        "estado": "completado",
        "habilita_desde": "2026-12-19",
    }
    # Solo los matriculados, cada uno con su sección y su grupo (y nada más).
    assert [c["codigo"] for c in m["cursos"]] == [f"ISEE50{i}" for i in range(1, 6)]
    for c in m["cursos"]:
        [seccion] = c["secciones"]
        assert c["elegida"]["seccion"] == seccion["id"]
        assert [g["id"] for g in seccion["grupos"]] == (
            [c["elegida"]["grupo"]] if c["elegida"]["grupo"] else []
        )
    assert m["validacion"]["creditos"] == sum(c["creditos"] for c in m["cursos"])
    assert m["validacion"]["creditos"] <= m["max_creditos"]


@pytest.mark.usefixtures("congelada")
async def test_congelada_rechaza_put_y_completar_con_409(
    sesion_demo: AsyncSession, escena_real: Escena
):
    antes = await _detalles(sesion_demo, escena_real.borrador)
    auditoria = await sesion_demo.scalar(select(func.max(Auditoria.id))) or 0
    pares = [{"seccion": s, "grupo": None} for s in antes]

    for r in (
        await _pedir(escena_real.alejandra, pares),
        await _pedir(escena_real.alejandra, [], completar=True),
    ):
        assert (r.status_code, r.json()) == (409, {"detail": _CONGELADA})

    sesion_demo.expire_all()
    assert await _detalles(sesion_demo, escena_real.borrador) == antes
    assert (await sesion_demo.scalar(select(func.max(Auditoria.id))) or 0) == auditoria


@pytest.mark.usefixtures("congelada")
async def test_congelada_sin_periodo_siguiente_responde_200(
    sesion_demo: AsyncSession, escena_real: Escena
):
    plazo = select(EventoCalendario).where(
        EventoCalendario.tipo == "matricula",
        EventoCalendario.periodo_id
        == select(Periodo.id).where(Periodo.codigo == "2027A").scalar_subquery(),
    )
    evento = (await sesion_demo.execute(plazo)).scalar_one()
    evento.tipo = "clases"  # sin plazo de matrícula, 2027A deja de ser el siguiente
    await sesion_demo.commit()
    try:
        r = await _pedir(escena_real.alejandra)
    finally:
        evento.tipo = "matricula"
        await sesion_demo.commit()

    assert r.status_code == 200
    assert r.json()["habilita_desde"] == "2026-12-19"


async def test_sin_congelar_el_borrador_del_seed_ya_no_se_completa(
    escena_real: Escena,
):
    """Desde el 19/12 el aprobado mira la nota: ISEE602 y 603 piden ISEE504 (8), así que
    salen de la lista y el borrador del seed no se puede matricular."""
    m = (await _pedir(escena_real.alejandra)).json()

    assert m["habilita_desde"] is None
    assert [c["codigo"] for c in m["cursos"]] == [
        "ISEE601",
        "ISEE604",
        "ISEE6E1",
        "ISEE8E1",
    ]
    r = await _pedir(escena_real.alejandra, completar=True)
    assert (r.status_code, r.json()) == (
        422,
        {"detail": "Esa sección no está disponible para ti."},
    )


async def test_desaprobado_se_ofrece_y_no_habilita_a_su_dependiente(
    sesion_demo: AsyncSession, escena_real: Escena
):
    seccion = Seccion(
        periodo_id=select(Periodo.id)
        .where(Periodo.codigo == "2027A")
        .scalar_subquery(),
        curso_id=select(Curso.id)
        .join(PlanEstudios, PlanEstudios.id == Curso.plan_id)
        .where(
            Curso.codigo == "ISEE504", PlanEstudios.nombre == "Plan de estudios 2023"
        )
        .scalar_subquery(),
        codigo="01S",
        docente_id=select(func.min(Seccion.docente_id)).scalar_subquery(),
        cupo=22,
        enlace_clase=None,
    )
    sesion_demo.add(seccion)
    await sesion_demo.commit()
    try:
        m = (await _pedir(escena_real.alejandra)).json()
    finally:
        await sesion_demo.delete(seccion)
        await sesion_demo.commit()

    codigos = [c["codigo"] for c in m["cursos"]]
    assert "ISEE504" in codigos  # nota 8: se vuelve a ofrecer
    assert not {"ISEE602", "ISEE603"} & set(codigos)  # y no habilita a los suyos


# --- El estudiante nuevo entra en el periodo en curso ---

NUEVO = {
    "sub": "user_nuevo",
    "external_id": None,
    "rol": "estudiante",
    "email": "ana.paz@unac.edu.pe",
    "email_verified": True,
    "nombres": "Ana",
    "apellidos": "Paz",
}


async def _leer(ruta: str) -> Response:
    app.dependency_overrides[claims_del_token] = lambda: NUEVO
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get(f"/api/v1{ruta}")
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
async def alta(sesion_demo: AsyncSession) -> AsyncIterator[int]:
    """El `persona_id` de un estudiante recién creado por `GET /yo`; al terminar borra
    todo lo suyo."""
    ultima_auditoria = await sesion_demo.scalar(select(func.max(Auditoria.id))) or 0
    r = await _leer("/yo")
    assert r.status_code == 200
    persona_id: int = r.json()["persona_id"]
    yield persona_id
    await sesion_demo.rollback()
    suyas = select(Matricula.id).where(Matricula.estudiante_id == persona_id)
    await _borrar_detalles(sesion_demo, suyas)
    deudas = select(Deuda.id).where(Deuda.persona_id == persona_id)
    for borrado in (
        delete(Matricula).where(Matricula.estudiante_id == persona_id),
        delete(Pago).where(Pago.deuda_id.in_(deudas)),
        delete(Deuda).where(Deuda.persona_id == persona_id),
        delete(Auditoria).where(Auditoria.id > ultima_auditoria),
        delete(UsuarioRol),
        delete(Usuario),
        delete(Estudiante).where(Estudiante.persona_id == persona_id),
        delete(Persona).where(Persona.id == persona_id),
    ):
        await sesion_demo.execute(borrado)
    await sesion_demo.commit()


async def test_nuevo_en_curso(sesion_demo: AsyncSession, alta: int):
    """Hoy 2026-12-03, con 2026B en curso."""
    inicio = (await _leer("/estudiante/inicio")).json()
    assert (inicio["periodo"], inicio["siguiente"]["periodo"]) == ("2026B", "2026B")

    m = (await _pedir(NUEVO)).json()
    assert (m["periodo"], len(m["cursos"]), m["habilita_desde"]) == ("2026B", 7, None)
    pares: list[Par] = [
        {"seccion": s["id"], "grupo": s["grupos"][0]["id"] if s["grupos"] else None}
        for s in (c["secciones"][0] for c in m["cursos"])
    ]
    r = await _pedir(NUEVO, pares)
    # Un borrador no lo vuelve antiguo.
    assert (r.status_code, r.json()["periodo"]) == (200, "2026B")
    assert (await _pedir(NUEVO)).json()["estado"] == "borrador"

    deuda = await sesion_demo.scalar(select(Deuda).where(Deuda.persona_id == alta))
    assert deuda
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

    r = await _pedir(NUEVO, completar=True)
    assert r.status_code == 200, r.text
    assert (r.json()["periodo"], r.json()["estado"]) == ("2026B", "completado")

    m = (await _pedir(NUEVO)).json()
    assert (m["periodo"], m["estado"], m["habilita_desde"]) == (
        "2026B",
        "completado",
        "2026-12-19",
    )
    inicio = (await _leer("/estudiante/inicio")).json()
    assert inicio["matricula"]["cursos"] == 7
    assert inicio["siguiente"]["periodo"] == "2027A"
    (periodo,) = (await _leer("/estudiante/cursos")).json()["periodos"]
    assert (periodo["codigo"], len(periodo["cursos"])) == ("2026B", 7)
    material = (await _leer("/estudiante/material")).json()
    assert len(material["secciones"]) == 7
    assert (await _leer("/estudiante/horario/excel")).status_code == 200
