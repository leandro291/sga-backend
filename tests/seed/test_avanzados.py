"""`app.seed.avanzados`: convierte a estudiantes de ciclo 1 en alumnos de ciclo 5.

Todo ficticio: los correos son de un CSV temporal y las personas las crea
`reales.registrar` sobre el seed de producción."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.evaluacion import avance, merito
from app.modules.identidad.models import Docente, Persona, Usuario
from app.modules.matricula.models import Estudiante
from app.modules.pagos import service as pagos
from app.modules.pagos.models import Deuda, Pago
from app.modules.planes_estudio.models import Curso
from app.modules.programacion import service as programacion
from app.seed import avanzados, reales
from app.seed.reales import Fila
from tests.seed.test_produccion import CORREO, _csv, _uno
from tests.seed.test_produccion import sesion as _sesion
from tests.seed.test_seed import VIOLACIONES

pytestmark = pytest.mark.anyio

sesion = _sesion  # la base de producción sembrada (fixture de `test_produccion`)

CONTEOS = {
    t: f"SELECT count(*) FROM {t}"
    for t in (
        "periodo",
        "evento_calendario",
        "seccion",
        "horario",
        "evaluacion",
        "matricula",
        "detalle_matricula",
        "calificacion",
        "asistencia",
        "deuda",
        "pago",
        "estudiante",
        "persona",
    )
}
DE_ELLOS = "(SELECT id FROM persona WHERE correo = ANY(:correos))"


async def _conteos(sesion: AsyncSession) -> dict[str, int]:
    return {t: await _uno(sesion, sql) for t, sql in CONTEOS.items()}


async def _alumnos(sesion: AsyncSession, n: int = 4) -> list[str]:
    """`n` estudiantes de ciclo 1 (vía `reales.registrar`) con su `usuario` ficticio y
    los 4 docentes con el suyo; devuelve sus correos."""
    correos = [CORREO.format(f"avanzado{i}") for i in range(n)]
    periodo = await programacion.periodo_actual(sesion)
    assert periodo is not None
    personas = await reales.registrar(
        sesion, [Fila(c, "Nombre", "Paterno", "Materno") for c in correos], periodo
    )
    docentes = (await sesion.scalars(select(Docente.persona_id))).all()
    quienes = [*docentes, *(p.id for p, _ in personas)]
    sesion.add_all(
        Usuario(persona_id=p, clerk_user_id=f"user_falso_{p}") for p in quienes
    )
    await sesion.commit()
    return correos


async def _convertir(sesion: AsyncSession, correos: list[str]) -> tuple[int, int, int]:
    resultado = await avanzados.convertir(sesion, correos)
    await sesion.commit()
    return resultado


async def _n(sesion: AsyncSession, sql: str, correos: list[str]) -> int:
    """Una consulta con `:correos` (la lista de correos) que da un número."""
    return (await sesion.execute(text(sql), {"correos": correos})).scalar_one()


async def test_avanzados_convierte_a_ciclo_5(sesion: AsyncSession):
    correos = await _alumnos(sesion)
    antes = await _conteos(sesion)
    assert await _convertir(sesion, correos) == (4, 0, 31)
    despues = await _conteos(sesion)
    assert despues["seccion"] == antes["seccion"] + 31
    assert despues["periodo"] == antes["periodo"] + 4
    assert despues["evento_calendario"] == antes["evento_calendario"] + 4 * 8
    assert await _uno(sesion, "SELECT count(*) FROM calificacion") == 624
    assert (
        await _n(
            sesion,
            f"""SELECT count(*) FROM estudiante e
            JOIN plan_estudios p ON p.id = e.plan_id
            JOIN periodo i ON i.id = e.periodo_ingreso_id
            WHERE e.persona_id IN {DE_ELLOS}
              AND p.vigente_desde = '2023A' AND i.codigo = '2024B'""",
            correos,
        )
        == 4
    )
    # 5 matrículas por alumno, de ciclo 1 a 5 en 2024B a 2026B.
    ciclos = await sesion.execute(
        text(
            f"""SELECT p.codigo, m.ciclo, count(*) FROM matricula m
                JOIN periodo p ON p.id = m.periodo_id
                WHERE m.estudiante_id IN {DE_ELLOS} GROUP BY 1, 2 ORDER BY 1"""
        ),
        {"correos": correos},
    )
    assert ciclos.all() == [
        ("2024B", 1, 4),
        ("2025A", 2, 4),
        ("2025B", 3, 4),
        ("2026A", 4, 4),
        ("2026B", 5, 4),
    ]
    for nombre, sql in VIOLACIONES.items():
        assert await _uno(sesion, sql) == 0, nombre
    # Los 4 periodos traen sus 8 eventos y 2026B sus 5 cursos de ciclo 5.
    assert (
        await _uno(
            sesion,
            """SELECT count(*) FROM seccion s JOIN periodo p ON p.id = s.periodo_id
           JOIN curso c ON c.id = s.curso_id
           WHERE p.codigo = '2026B' AND c.ciclo = 5""",
        )
        == 5
    )


async def test_avanzados_historial_y_merito(sesion: AsyncSession):
    correos = await _alumnos(sesion)
    await _convertir(sesion, correos)
    creditos = dict((await sesion.execute(select(Curso.id, Curso.creditos))).all())
    ids = (
        await sesion.scalars(
            select(Persona.id).where(Persona.correo.in_(correos)).order_by(Persona.id)
        )
    ).all()
    puestos = set()
    for persona in ids:
        historial = await avance.historial_de(sesion, persona, creditos)
        assert len(historial.aprobados) == 26
        assert len(historial.cursando) == 5
        promedio = merito.ponderado(historial.con_promedio)
        assert promedio is not None and Decimal(11) <= promedio <= Decimal(20)
        assert not await pagos.tiene_deuda(sesion, persona)
        orden = await merito.orden_de_merito(sesion, persona)
        pasado = next(p for p in orden.periodos if p.periodo == "2024B")
        assert pasado.merito is not None and pasado.merito.total == 4
        puestos.add(pasado.merito.puesto)
    assert puestos == {1, 2, 3, 4}  # niveles distintos, puestos distintos


CICLO_1 = """
    SELECT count(*) FROM detalle_matricula d JOIN seccion s ON s.id = d.seccion_id
    JOIN curso c ON c.id = s.curso_id WHERE c.ciclo = 1 AND c.plan_id =
    (SELECT id FROM plan_estudios WHERE vigente_desde = '2026A')
"""


async def test_avanzados_reemplaza_lo_viejo(sesion: AsyncSession):
    correos = await _alumnos(sesion, 1)
    vieja = await _n(
        sesion, f"SELECT id FROM matricula WHERE estudiante_id IN {DE_ELLOS}", correos
    )
    detalle = await _uno(
        sesion, f"SELECT min(id) FROM detalle_matricula WHERE matricula_id = {vieja}"
    )
    await sesion.execute(  # una nota suelta (U1) de una sección que deja de ser suya
        text(
            "INSERT INTO calificacion (evaluacion_id, detalle_id, nota) VALUES ("
            "(SELECT e.id FROM evaluacion e JOIN detalle_matricula d ON "
            f"d.seccion_id = e.seccion_id WHERE d.id = {detalle} LIMIT 1), "
            f"{detalle}, 14)"
        )
    )
    deuda = await sesion.scalar(
        select(Deuda)
        .join(Persona, Persona.id == Deuda.persona_id)
        .where(Persona.correo == correos[0])
    )
    assert deuda is not None
    sesion.add(
        Pago(
            deuda_id=deuda.id,
            stripe_payment_intent_id="pi_falso",
            estado="succeeded",
            monto_centimos=deuda.monto_centimos,
            moneda=deuda.moneda,
            recibo="R-falso",
        )
    )
    await sesion.commit()
    plazas = await _uno(sesion, CICLO_1)

    await _convertir(sesion, correos)

    assert await _uno(sesion, f"SELECT count(*) FROM matricula WHERE id = {vieja}") == 0
    assert (
        await _uno(
            sesion, f"SELECT count(*) FROM calificacion WHERE detalle_id = {detalle}"
        )
        == 0
    )
    pago = "SELECT count(*) FROM pago WHERE stripe_payment_intent_id = 'pi_falso'"
    assert await _uno(sesion, pago) == 1  # el pago de Stripe de 2026B se conserva
    assert (
        await _uno(sesion, CICLO_1) == plazas - 7
    )  # sus 7 cupos de ciclo 1 se liberan


async def test_avanzados_repetir_y_sumar(sesion: AsyncSession):
    correos = await _alumnos(sesion)
    assert await _convertir(sesion, correos[:3]) == (3, 0, 31)
    antes = await _conteos(sesion)
    assert await _convertir(sesion, correos[:3]) == (0, 3, 0)
    assert await _conteos(sesion) == antes
    # Un 4.º lote reutiliza los periodos y sus secciones.
    assert await _convertir(sesion, correos) == (1, 3, 0)
    despues = await _conteos(sesion)
    assert despues["seccion"] == antes["seccion"]
    assert despues["periodo"] == antes["periodo"]
    assert despues["matricula"] == antes["matricula"] + 5 - 1


async def test_avanzados_se_niega_sin_escribir(
    sesion: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    correos = await _alumnos(sesion)
    antes = await _conteos(sesion)
    ficticio = await sesion.scalar(
        select(Persona.correo)
        .join(Estudiante, Estudiante.persona_id == Persona.id)
        .where(Estudiante.codigo == "2615210101")
    )
    assert ficticio is not None

    async def niega(lista: list[str]) -> None:
        with pytest.raises(SystemExit):
            await avanzados.convertir(sesion, lista)
        assert await _conteos(sesion) == antes
        await sesion.rollback()

    await niega([CORREO.format("no-existe")])  # correo inexistente
    await niega([correos[0], ficticio])  # ficticio: sin usuario
    # persona real sin usuario
    await sesion.execute(
        text(
            "DELETE FROM usuario WHERE persona_id = "
            "(SELECT id FROM persona WHERE correo = :c)"
        ),
        {"c": correos[1]},
    )
    antes_usuario = await _conteos(sesion)
    with pytest.raises(SystemExit):
        await avanzados.convertir(sesion, correos)
    assert await _conteos(sesion) == antes_usuario
    await sesion.rollback()
    # alumno con estado raro: plan 2023 sin ser avanzado
    await sesion.execute(
        text(
            "UPDATE estudiante SET plan_id = (SELECT id FROM plan_estudios "
            "WHERE vigente_desde = '2023A') WHERE persona_id = "
            "(SELECT id FROM persona WHERE correo = :c)"
        ),
        {"c": correos[2]},
    )
    await niega(correos)
    # más de 4 filas
    cinco = [CORREO.format(f"x{i}") for i in range(5)]
    with pytest.raises(SystemExit):
        avanzados.leer(_csv(tmp_path / "cinco.csv", cinco))
    # el periodo en curso no es 2026B
    monkeypatch.setattr(programacion, "hoy", lambda: date(2027, 6, 1))
    await niega(correos)
    monkeypatch.undo()
    # sin docentes con cuenta
    await sesion.execute(
        text("DELETE FROM usuario WHERE persona_id IN (SELECT persona_id FROM docente)")
    )
    await niega(correos)
    # estructura parcial: un periodo pasado sin sus secciones
    await sesion.execute(
        text(
            "INSERT INTO periodo (codigo, inicio, fin, max_creditos) "
            "VALUES ('2024B', '2024-09-02', '2024-12-21', 22)"
        )
    )
    parcial = await _conteos(sesion)
    with pytest.raises(SystemExit):
        await avanzados.convertir(sesion, correos)
    assert await _conteos(sesion) == parcial


async def test_avanzados_no_imprime_datos_personales(
    sesion: AsyncSession, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    correos = await _alumnos(sesion)
    codigos = (
        await sesion.scalars(
            select(Estudiante.codigo)
            .join(Persona, Persona.id == Estudiante.persona_id)
            .where(Persona.correo.in_(correos))
        )
    ).all()
    prohibido = [*correos, "avanzado", "Nombre", "Paterno", "Materno", *codigos]

    await avanzados.main(_csv(tmp_path / "a.csv", correos))
    salida = capsys.readouterr()
    assert "4 convertidos" in salida.out
    # Errores: una fila que no existe y, ya convertidos, una repetición.
    with pytest.raises(SystemExit) as error:
        await avanzados.main(
            _csv(tmp_path / "b.csv", [correos[0], CORREO.format("nadie")])
        )
    mensajes = [salida.out, salida.err, str(error.value)]
    await avanzados.main(_csv(tmp_path / "c.csv", correos))
    mensajes.append(capsys.readouterr().out)
    with pytest.raises(SystemExit) as error:
        await avanzados.borrar(sesion, [CORREO.format("nadie")])
    mensajes.append(str(error.value))
    for mensaje in mensajes:
        assert not any(p in mensaje for p in prohibido), mensaje


async def test_avanzados_borrar(sesion: AsyncSession):
    correos = await _alumnos(sesion)
    await _convertir(sesion, correos)
    await sesion.execute(
        text("UPDATE persona SET stripe_customer_id = 'cus_falso' WHERE correo = :c"),
        {"c": correos[0]},
    )
    await sesion.commit()
    # Una fila que no existe: se niega y no borra a nadie.
    with pytest.raises(SystemExit):
        await avanzados.borrar(sesion, [correos[0], CORREO.format("nadie")])
    await sesion.rollback()
    assert await _uno(sesion, "SELECT count(*) FROM matricula") == 70 + 4 * 5

    assert await avanzados.borrar(sesion, correos[:2]) == (2, 1)
    await sesion.commit()
    for correo in correos[:2]:
        assert (
            await _n(
                sesion,
                f"SELECT count(*) FROM persona WHERE correo = '{correo}'",
                correos,
            )
            == 0
        )
    # Quedan los otros 2 (5 matrículas, 156 notas y 5 deudas) y los 70 ficticios.
    assert await _uno(sesion, "SELECT count(*) FROM matricula") == 70 + 2 * 5
    assert await _uno(sesion, "SELECT count(*) FROM calificacion") == 2 * 156
    assert await _uno(sesion, "SELECT count(*) FROM deuda") == 2 * 5
    assert await _uno(sesion, "SELECT count(*) FROM pago") == 2 * 5
    assert (
        await _uno(
            sesion,
            "SELECT count(*) FROM usuario "
            "WHERE persona_id NOT IN (SELECT persona_id FROM docente)",
        )
        == 2
    )
    assert await _uno(sesion, "SELECT count(*) FROM estudiante") == 70 + 2
