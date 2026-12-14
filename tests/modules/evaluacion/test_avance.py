from datetime import date
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.evaluacion import avance
from app.modules.evaluacion.avance import (
    Historial,
    ciclos_del,
    estados,
    historial_de,
    plan_academico,
    resumen_de,
)
from app.modules.evaluacion.merito import orden_de_merito
from app.modules.evaluacion.models import Calificacion, Evaluacion
from app.modules.matricula.models import DetalleMatricula, Estudiante, Matricula
from app.modules.planes_estudio.models import Curso, PlanEstudios
from app.modules.planes_estudio.service import CursoDelPlan, Requisito, cursos_del_plan
from app.modules.programacion.models import Periodo, Seccion
from app.seed import datos

pytestmark = pytest.mark.anyio


def _curso(
    i: int,
    ciclo: int,
    pre: tuple[int, ...] = (),
    co: tuple[int, ...] = (),
    condicion: str = "obligatorio",
) -> CursoDelPlan:
    def req(ids: tuple[int, ...]) -> list[Requisito]:
        return [Requisito(r, f"C{r}") for r in ids]

    return CursoDelPlan(
        i, f"C{i}", f"Curso {i}", 3, condicion, ciclo, req(pre), req(co), 2, 2, 0
    )


def test_estados_habilitado_pendiente_y_correquisito_que_no_bloquea():
    plan = [
        _curso(1, 1),
        _curso(2, 1),
        _curso(3, 2, pre=(1,)),  # su prerrequisito está aprobado
        _curso(4, 2, pre=(2,)),  # el suyo está cursando: no lo habilita
        _curso(5, 3, pre=(4,)),  # el suyo está pendiente
        _curso(6, 3, co=(4,)),  # un correquisito sin aprobar no bloquea
    ]
    historial = Historial(aprobados={1: (15, "2024B")}, cursando={2: "2026B"})
    assert {c.codigo: c.estado for c in estados(plan, historial)} == {
        "C1": "aprobado",
        "C2": "cursando",
        "C3": "habilitado",
        "C4": "pendiente",
        "C5": "pendiente",
        "C6": "habilitado",
    }


def test_resumen_y_ciclos_separan_los_electivos():
    plan = [
        _curso(1, 1),
        _curso(2, 1),
        _curso(3, 1, condicion="electivo"),
        _curso(4, 2),
    ]
    historial = Historial(
        aprobados={1: (14, "2024B"), 3: (12, "2024B")}, cursando={2: "2026B"}
    )
    cursos = estados(plan, historial)
    assert resumen_de(cursos, 9, 14.0).model_dump() == {
        "cursos_total": 3,
        "cursos_aprobados": 1,
        "creditos_total": 9,
        "creditos_aprobados": 3,
        "creditos_electivos_requeridos": 9,
        "creditos_electivos_aprobados": 3,
        "promedio_ponderado": 14.0,
    }
    assert [c.model_dump() for c in ciclos_del(cursos)] == [
        {
            "ciclo": 1,
            "cursos": 3,
            "creditos": 9,
            "aprobados": 2,
            "cursando": 1,
            "por_llevar": 0,
        },
        {
            "ciclo": 2,
            "cursos": 1,
            "creditos": 3,
            "aprobados": 0,
            "cursando": 0,
            "por_llevar": 1,
        },
    ]


async def _alejandra(session: AsyncSession) -> int:
    persona = await session.scalar(
        select(Estudiante.persona_id).where(Estudiante.codigo == datos.ALEJANDRA)
    )
    assert persona is not None
    return persona


async def _creditos(session: AsyncSession, persona: int) -> dict[int, int]:
    plan = (await session.get_one(Estudiante, persona)).plan_id
    return {c.id: c.creditos for c in await cursos_del_plan(session, plan)}


def _con_nota(monkeypatch: pytest.MonkeyPatch, nota: int) -> None:
    """Todos los cursos de un periodo cerrado salen con esa nota final."""
    real = avance.promedios_finales

    async def fija(session: AsyncSession, periodo_id: int, d: Any):
        return {k: nota for k in await real(session, periodo_id, d)}

    monkeypatch.setattr(avance, "promedios_finales", fija)


async def test_aprobado_con_11_y_no_con_10(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    persona = await _alejandra(sesion_demo)
    creditos = await _creditos(sesion_demo, persona)
    _con_nota(monkeypatch, 11)
    con_11 = await historial_de(sesion_demo, persona, creditos)
    assert len(con_11.aprobados) == 26
    assert {nota for nota, _ in con_11.aprobados.values()} == {11}
    _con_nota(monkeypatch, 10)
    con_10 = await historial_de(sesion_demo, persona, creditos)
    assert con_10.aprobados == {}  # desaprobado: no cuenta como cursado...
    assert len(con_10.con_promedio) == 26  # ...pero su promedio sí cuenta al acumulado


async def test_curso_de_otro_plan_no_rompe_el_historial(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    """Un curso matriculado que no está en `creditos` (de otro plan) se ignora en el
    promedio en vez de lanzar `KeyError`."""
    persona = await _alejandra(sesion_demo)
    creditos = await _creditos(sesion_demo, persona)
    _con_nota(monkeypatch, 11)
    completo = await historial_de(sesion_demo, persona, creditos)
    ajeno = next(iter(completo.aprobados))
    sin_uno = {c: n for c, n in creditos.items() if c != ajeno}
    h = await historial_de(sesion_demo, persona, sin_uno)
    assert len(h.con_promedio) == len(completo.con_promedio) - 1


async def test_una_nota_de_un_periodo_sin_cerrar_nunca_aprueba(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    """2026B (U4 sin vencer) está cursando aunque su nota sea 20; el borrador de 2027A,
    sin empezar, no cuenta; una matrícula completada de periodo futuro tampoco."""
    persona = await _alejandra(sesion_demo)
    _con_nota(monkeypatch, 20)
    h = await historial_de(sesion_demo, persona, await _creditos(sesion_demo, persona))
    assert set(h.cursando.values()) == {"2026B"} and len(h.cursando) == 5
    assert "2026B" not in {p for _, p in h.aprobados.values()}
    assert set(h.cursando) & set(h.aprobados) == set()

    monkeypatch.setattr(settings, "fecha_demo", date(2026, 8, 1))  # 2026B no empezó
    h = await historial_de(sesion_demo, persona, await _creditos(sesion_demo, persona))
    assert h.cursando == {}


async def test_unidad_vencida_sin_nota_cuenta_0(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    """Pasada la U4 de 2026B, que Alejandra no tiene calificada, esa unidad vale 0:
    ISEE505 queda en 11 (aprueba) y ISEE501, ISEE502 y ISEE504 bajan de 11 (no
    aprueban ni cursan)."""
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 20))
    r = await plan_academico(sesion_demo, await _alejandra(sesion_demo))
    cursos = {c.codigo: c for c in r.cursos}
    assert (cursos["ISEE505"].estado, cursos["ISEE505"].nota) == ("aprobado", 11)
    assert cursos["ISEE503"].nota == 13
    for codigo in ("ISEE501", "ISEE502", "ISEE504"):
        assert cursos[codigo].estado in ("habilitado", "pendiente")
        assert cursos[codigo].nota is None


async def test_unidad_vencida_con_nota_la_cuenta(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    """Con un 20 guardado en la U4 de ISEE501, al vencer esa nota cuenta y aprueba."""
    persona = await _alejandra(sesion_demo)
    filas = await sesion_demo.execute(
        select(Evaluacion.id, DetalleMatricula.id)
        .join(Seccion, Seccion.id == Evaluacion.seccion_id)
        .join(Curso, Curso.id == Seccion.curso_id)
        .join(Periodo, Periodo.id == Seccion.periodo_id)
        .join(DetalleMatricula, DetalleMatricula.seccion_id == Seccion.id)
        .join(Matricula, Matricula.id == DetalleMatricula.matricula_id)
        .where(
            Curso.codigo == "ISEE501",
            Periodo.codigo == "2026B",
            Matricula.estudiante_id == persona,
            Evaluacion.unidad_numero == 4,
        )
    )
    sesion_demo.add_all(
        Calificacion(evaluacion_id=e, detalle_id=d, nota=20) for e, d in filas
    )
    await sesion_demo.flush()
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 20))
    try:
        r = await plan_academico(sesion_demo, persona)
    finally:
        await sesion_demo.rollback()
    curso = next(c for c in r.cursos if c.codigo == "ISEE501")
    assert curso.estado == "aprobado"


async def test_promedio_ponderado_es_el_acumulado_del_merito(
    sesion_demo: AsyncSession,
):
    persona = await _alejandra(sesion_demo)
    plan = await plan_academico(sesion_demo, persona)
    orden = await orden_de_merito(sesion_demo, persona)
    assert plan.resumen.promedio_ponderado == orden.promedio_acumulado is not None
    assert plan.estudiante.ciclo_actual == 5


async def test_plan_sin_equivalencias_las_deja_en_none(sesion_demo: AsyncSession):
    plan_2026 = await sesion_demo.scalar(
        select(PlanEstudios.id).where(PlanEstudios.nombre == "Plan de estudios 2026")
    )
    assert plan_2026 is not None
    cursos = await cursos_del_plan(sesion_demo, plan_2026)
    assert await avance._equivalencias(sesion_demo, plan_2026, cursos) is None  # pyright: ignore[reportPrivateUsage]
