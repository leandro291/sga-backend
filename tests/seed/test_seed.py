from collections.abc import AsyncIterator
from datetime import date, datetime, time
from types import SimpleNamespace
from typing import Any, Self

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import engine, session_factory
from app.core.fecha import LIMA, hoy
from app.modules.evaluacion.merito import merito_de
from app.seed import clerk, sembrar

pytestmark = pytest.mark.anyio

ALEJANDRA = "2415210318"

# Horarios con su sección, periodo y docente (los de grupo llegan por su sección).
HORARIOS = """
    WITH h AS (
        SELECT h.id, h.dia, h.hora_inicio, h.hora_fin, h.aula_id,
               s.periodo_id, s.docente_id
        FROM horario h
        LEFT JOIN grupo g ON g.id = h.grupo_id
        JOIN seccion s ON s.id = COALESCE(h.seccion_id, g.seccion_id)
    )
    SELECT count(*) FROM h a JOIN h b
      ON a.id < b.id AND a.periodo_id = b.periodo_id AND a.dia = b.dia
     AND a.hora_inicio < b.hora_fin AND b.hora_inicio < a.hora_fin
     AND a.{columna} = b.{columna}
"""

# Todas deben dar 0 filas (o 0 en la cuenta) con el seed cargado.
VIOLACIONES = {
    "docente con dos clases a la vez": HORARIOS.format(columna="docente_id"),
    "aula con dos clases a la vez": HORARIOS.format(columna="aula_id"),
    "alumno con dos clases a la vez": """
        WITH hd AS (
            SELECT m.estudiante_id, m.periodo_id, h.id AS hid,
                   h.dia, h.hora_inicio, h.hora_fin
            FROM matricula m
            JOIN detalle_matricula d ON d.matricula_id = m.id
            JOIN horario h ON h.seccion_id = d.seccion_id
            WHERE m.estado = 'completado'
            UNION ALL
            SELECT m.estudiante_id, m.periodo_id, h.id,
                   h.dia, h.hora_inicio, h.hora_fin
            FROM matricula m
            JOIN detalle_matricula d ON d.matricula_id = m.id
            JOIN detalle_matricula_grupo dg ON dg.detalle_id = d.id
            JOIN horario h ON h.grupo_id = dg.grupo_id
            WHERE m.estado = 'completado'
        )
        SELECT count(*) FROM hd a JOIN hd b
          ON a.estudiante_id = b.estudiante_id AND a.periodo_id = b.periodo_id
         AND a.hid < b.hid AND a.dia = b.dia
         AND a.hora_inicio < b.hora_fin AND b.hora_inicio < a.hora_fin
    """,
    "sección sobre su cupo": """
        SELECT count(*) FROM seccion s
        WHERE (SELECT count(*) FROM detalle_matricula d
               JOIN matricula m ON m.id = d.matricula_id
               WHERE d.seccion_id = s.id AND m.estado = 'completado') > s.cupo
    """,
    "grupo sobre su cupo": """
        SELECT count(*) FROM grupo g
        WHERE (SELECT count(*) FROM detalle_matricula_grupo dg
               JOIN detalle_matricula d ON d.id = dg.detalle_id
               JOIN matricula m ON m.id = d.matricula_id
               WHERE dg.grupo_id = g.id AND m.estado = 'completado') > g.cupo
    """,
    "matrícula con más créditos que el máximo del periodo": """
        SELECT count(*) FROM (
            SELECT p.max_creditos, sum(c.creditos) AS creditos
            FROM matricula m
            JOIN periodo p ON p.id = m.periodo_id
            JOIN detalle_matricula d ON d.matricula_id = m.id
            JOIN seccion s ON s.id = d.seccion_id
            JOIN curso c ON c.id = s.curso_id
            WHERE m.estado = 'completado'
            GROUP BY m.id, p.max_creditos
        ) x WHERE creditos > max_creditos
    """,
    "requisito sin aprobar en un periodo anterior": """
        WITH promedio AS (
            SELECT m.estudiante_id, m.periodo_id, s.curso_id,
                   sum(ca.nota * e.peso) / 100.0 AS nota
            FROM calificacion ca
            JOIN evaluacion e ON e.id = ca.evaluacion_id
            JOIN detalle_matricula d ON d.id = ca.detalle_id
            JOIN matricula m ON m.id = d.matricula_id
            JOIN seccion s ON s.id = d.seccion_id
            GROUP BY d.id, m.estudiante_id, m.periodo_id, s.curso_id
        )
        SELECT count(*)
        FROM matricula m
        JOIN detalle_matricula d ON d.matricula_id = m.id
        JOIN seccion s ON s.id = d.seccion_id
        JOIN periodo p ON p.id = m.periodo_id
        JOIN prerrequisito pr ON pr.curso_id = s.curso_id
        WHERE m.estado = 'completado' AND NOT EXISTS (
            SELECT 1 FROM promedio
            JOIN periodo q ON q.id = promedio.periodo_id
            WHERE promedio.estudiante_id = m.estudiante_id
              AND promedio.curso_id = pr.requisito_id
              AND q.inicio < p.inicio AND promedio.nota >= 10.5
        )
    """,
    "EP fuera de la U2 o EF fuera de la U4": """
        SELECT count(*) FROM evaluacion
        WHERE (codigo = 'EP' AND unidad_numero <> 2)
           OR (codigo = 'EF' AND unidad_numero <> 4)
    """,
    "unidad vencida sin publicar": """
        SELECT count(*)
        FROM evaluacion e
        JOIN seccion s ON s.id = e.seccion_id
        JOIN evento_calendario ev
          ON ev.periodo_id = s.periodo_id AND ev.tipo = 'fin_unidad'
         AND ev.unidad_numero = e.unidad_numero
        WHERE ev.fin < :hoy AND e.publicada_en IS NULL
    """,
}


@pytest.fixture
async def sesion() -> AsyncIterator[AsyncSession]:
    # Otros tests pueden dejar conexiones de un bucle ya cerrado: se descartan.
    await engine.dispose(close=False)
    async with session_factory() as session:
        yield session
    await engine.dispose()  # el siguiente test corre en otro bucle de eventos


async def _uno(sesion: AsyncSession, sql: str, **params: object) -> object:
    return (await sesion.execute(text(sql), params)).scalar_one()


async def test_el_seed_corre_dos_veces_sin_duplicar(sesion: AsyncSession):
    primera = await sembrar(sesion)
    persona = "SELECT persona_id FROM estudiante WHERE codigo = :c"
    id_primera = await _uno(sesion, persona, c=ALEJANDRA)
    segunda = await sembrar(sesion)
    assert primera == segunda
    assert primera["estudiante"] == 90 and primera["docente"] == 12
    assert await _uno(sesion, persona, c=ALEJANDRA) == id_primera


async def test_deben_alejandra_y_9_mas_el_derecho_2027a(sesion: AsyncSession):
    await sembrar(sesion)
    pendientes = """
        SELECT count(*) FROM deuda d WHERE NOT EXISTS (
            SELECT 1 FROM pago p WHERE p.deuda_id = d.id AND p.estado = 'succeeded'
        )
    """
    assert await _uno(sesion, pendientes) == 10
    suya = pendientes + " AND d.codigo_pago = :c || '-27A-0001'"
    assert await _uno(sesion, suya, c=ALEJANDRA) == 1


async def test_nadie_es_estudiante_y_docente_y_cada_rol_tiene_su_fila(
    sesion: AsyncSession,
):
    await sembrar(sesion)
    assert (
        await _uno(
            sesion, "SELECT count(*) FROM estudiante JOIN docente USING (persona_id)"
        )
        == 0
    )
    assert (
        await _uno(
            sesion,
            """
        SELECT count(*) FROM persona p
        WHERE NOT EXISTS (SELECT 1 FROM estudiante e WHERE e.persona_id = p.id)
          AND NOT EXISTS (SELECT 1 FROM docente d WHERE d.persona_id = p.id)
    """,
        )
        == 0
    )
    # Hoy no hay usuario_rol (llega con la 0.6); la consulta vale desde entonces.
    assert (
        await _uno(
            sesion,
            """
        SELECT count(*) FROM usuario_rol ur
        JOIN rol r ON r.id = ur.rol_id
        JOIN usuario u ON u.id = ur.usuario_id
        WHERE (r.nombre = 'estudiante' AND NOT EXISTS (
                   SELECT 1 FROM estudiante e WHERE e.persona_id = u.persona_id))
           OR (r.nombre = 'docente' AND NOT EXISTS (
                   SELECT 1 FROM docente d WHERE d.persona_id = u.persona_id))
    """,
        )
        == 0
    )


async def test_los_datos_cumplen_las_reglas_y_el_lienzo(sesion: AsyncSession):
    await sembrar(sesion)
    assert hoy() == date(2026, 12, 3)
    for nombre, sql in VIOLACIONES.items():
        assert (
            await _uno(sesion, sql, **({"hoy": hoy()} if ":hoy" in sql else {})) == 0
        ), nombre

    # Alejandra en 2026B: 5 cursos con sus notas U1 a U3 del lienzo.
    notas = (
        await sesion.execute(
            text("""
        SELECT c.codigo, array_agg(ca.nota::int ORDER BY e.unidad_numero)
        FROM estudiante es
        JOIN matricula m ON m.estudiante_id = es.persona_id
        JOIN periodo p ON p.id = m.periodo_id AND p.codigo = '2026B'
        JOIN detalle_matricula d ON d.matricula_id = m.id
        JOIN seccion s ON s.id = d.seccion_id
        JOIN curso c ON c.id = s.curso_id
        JOIN calificacion ca ON ca.detalle_id = d.id
        JOIN evaluacion e ON e.id = ca.evaluacion_id
        WHERE es.codigo = :c GROUP BY c.codigo ORDER BY c.codigo
    """),
            {"c": ALEJANDRA},
        )
    ).all()
    assert [tuple(n) for n in notas] == [
        ("ISEE501", [14, 12, 15]),
        ("ISEE502", [9, 11, 10]),
        ("ISEE503", [16, 18, 17]),
        ("ISEE504", [13, 8, 12]),
        ("ISEE505", [17, 9, 19]),
    ]
    # Villanueva dicta solo sus 3 secciones; ISEE504 02S tiene 22 alumnos y 14 notas
    # de U4 sin publicar.
    assert (
        await _uno(
            sesion,
            """
        SELECT count(*) FROM seccion s JOIN persona p ON p.id = s.docente_id
        WHERE p.apellido_paterno = 'Villanueva'
    """,
        )
        == 3
    )
    assert (
        await sesion.execute(
            text("""
        SELECT count(DISTINCT d.id), count(ca.detalle_id)
        FROM seccion s
        JOIN curso c ON c.id = s.curso_id AND c.codigo = 'ISEE504'
        JOIN periodo p ON p.id = s.periodo_id AND p.codigo = '2026B'
        JOIN detalle_matricula d ON d.seccion_id = s.id
        JOIN evaluacion e ON e.seccion_id = s.id AND e.codigo = 'P1U4'
             AND e.publicada_en IS NULL
        LEFT JOIN calificacion ca ON ca.evaluacion_id = e.id AND ca.detalle_id = d.id
        WHERE s.codigo = '02S'
    """)
        )
    ).one() == (22, 14)


async def test_seed_clerk_con_correos_iguales_no_toca_nada(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "clerk_secret_key", "sk_test_falsa")
    monkeypatch.setattr(settings, "demo_correo_estudiante", "a@unac.edu.pe")
    monkeypatch.setattr(settings, "demo_correo_docente", "a@unac.edu.pe")
    with pytest.raises(SystemExit, match="distintos"):
        await clerk.main()


class ClerkFalso:
    """Sin red: guarda las cuentas creadas y anota cada llamada que escribe."""

    def __init__(self) -> None:
        self.users = self
        self.cuentas: dict[str, SimpleNamespace] = {}
        self.escrituras: list[tuple[str, str, str]] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        pass

    async def list_async(self, request: dict[str, list[str]]) -> list[SimpleNamespace]:
        return [self.cuentas[i] for i in request["external_id"] if i in self.cuentas]

    async def create_async(self, **datos: Any) -> SimpleNamespace:
        correo = SimpleNamespace(email_address=datos["email_address"][0])
        cuenta = SimpleNamespace(
            id=f"user_{datos['external_id']}", email_addresses=[correo]
        )
        self.cuentas[datos["external_id"]] = cuenta
        self.escrituras.append(("crear", datos["username"], datos["password"]))
        return cuenta

    async def update_async(self, **datos: Any) -> SimpleNamespace:
        self.escrituras.append(("actualizar", datos["username"], datos["password"]))
        return next(c for c in self.cuentas.values() if c.id == datos["user_id"])


@pytest.fixture
def clerk_falso(monkeypatch: pytest.MonkeyPatch) -> ClerkFalso:
    falso = ClerkFalso()
    monkeypatch.setattr(clerk, "Clerk", lambda **_: falso)
    monkeypatch.setattr(settings, "clerk_secret_key", "sk_test_falsa")
    monkeypatch.setattr(settings, "demo_correo_estudiante", "a@unac.edu.pe")
    monkeypatch.setattr(settings, "demo_correo_docente", "d@unac.edu.pe")
    monkeypatch.setattr(settings, "demo_password", "contraseña-de-prueba")
    return falso


async def test_seed_clerk_sin_contrasena_no_toca_nada(
    monkeypatch: pytest.MonkeyPatch, clerk_falso: ClerkFalso
):
    monkeypatch.setattr(settings, "demo_password", None)
    with pytest.raises(SystemExit, match="DEMO_PASSWORD"):
        await clerk.main()
    assert clerk_falso.escrituras == []


async def test_seed_clerk_pone_codigo_y_contrasena_al_crear_y_al_actualizar(
    sesion_demo: AsyncSession,
    clerk_falso: ClerkFalso,
    capsys: pytest.CaptureFixture[str],
):
    await clerk.main()
    await clerk.main()

    codigos = [ALEJANDRA, "100001"]
    assert clerk_falso.escrituras == [
        (accion, codigo, "contraseña-de-prueba")
        for accion in ("crear", "actualizar")
        for codigo in codigos
    ]
    assert "contraseña-de-prueba" not in capsys.readouterr().out


async def test_alejandra_tiene_su_puesto_en_el_orden_de_merito(sesion: AsyncSession):
    await sembrar(sesion)
    persona = await _uno(
        sesion, "SELECT persona_id FROM estudiante WHERE codigo = :c", c=ALEJANDRA
    )
    puestos: dict[str, tuple[int, int, bool] | None] = {}
    for codigo in ("2024B", "2025A", "2025B", "2026A", "2026B"):
        periodo = await _uno(
            sesion, "SELECT id FROM periodo WHERE codigo = :c", c=codigo
        )
        m = await merito_de(sesion, int(str(persona)), int(str(periodo)))
        puestos[codigo] = m and (m.puesto, m.total, m.empate)
    assert puestos == {
        "2024B": (15, 44, False),
        "2025A": (3, 44, False),
        "2025B": (19, 44, False),
        "2026A": (2, 44, False),
        "2026B": None,
    }


async def test_cada_seccion_del_docente_de_demo_deja_una_sesion_pendiente(
    sesion: AsyncSession,
):
    """7.1: de lo que ya empezó (3 dic, 9:40), una sesión por sección sin marcas."""
    await sembrar(sesion)
    filas = await sesion.execute(
        text(
            """
            SELECT c.codigo, s.codigo, count(*)
            FROM horario h
            LEFT JOIN grupo g ON g.id = h.grupo_id
            JOIN seccion s ON s.id = COALESCE(h.seccion_id, g.seccion_id)
            JOIN curso c ON c.id = s.curso_id
            JOIN periodo p ON p.id = s.periodo_id
            CROSS JOIN generate_series(1, 16) AS w
            WHERE p.codigo = '2026B'
              AND (c.codigo, s.codigo) IN
                  (('ISEE504', '02S'), ('ISEE504', '01S'), ('ISEE302', '03S'))
              AND (p.inicio + 7 * (w - 1) + (h.dia - 1) + h.hora_inicio)
                  AT TIME ZONE 'America/Lima' <= :ahora
              AND NOT EXISTS (
                  SELECT 1 FROM asistencia a
                  WHERE a.horario_id = h.id AND a.semana = w)
            GROUP BY 1, 2 ORDER BY 1, 2
            """
        ),
        {"ahora": datetime.combine(hoy(), time(9, 40), LIMA)},
    )
    assert [tuple(f) for f in filas] == [
        ("ISEE302", "03S", 1),
        ("ISEE504", "01S", 1),
        ("ISEE504", "02S", 1),
    ]
