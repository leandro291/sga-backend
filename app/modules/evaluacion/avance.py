"""Plan académico (RF-28, RF-29): el avance del alumno en su plan, calculado al pedirlo,
y los cursos de los demás planes de su carrera. Solo lee. El acta se deriva del
calendario, no se crea."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import hoy
from app.modules.evaluacion import merito
from app.modules.evaluacion.schemas import (
    CicloPlan,
    CursoDeUnPlan,
    CursoEquivalente,
    CursoPlan,
    CursosDeUnPlan,
    DatosPlan,
    Equivalencias,
    EstadoCurso,
    EstudiantePlan,
    FilaEquivalencia,
    PlanAcademico,
    PlanDeLaCarrera,
    ResumenPlan,
)
from app.modules.evaluacion.service import promedios_finales
from app.modules.matricula import service as matricula
from app.modules.matricula.service import Acceso, Congelada
from app.modules.planes_estudio import service as planes_estudio
from app.modules.planes_estudio.service import CursoDelPlan
from app.modules.programacion import service as programacion

NOTA_APROBATORIA = 11  # regla 10


@dataclass
class Historial:
    """Lo que el alumno cursó, por `curso_id`; solo periodos ya empezados."""

    ciclos: dict[int, int] = field(default_factory=dict)  # periodo_id → ciclo, todos
    aprobados: dict[int, tuple[int, str]] = field(default_factory=dict)  # nota, periodo
    cursando: dict[int, str] = field(default_factory=dict)  # periodo
    sin_publicar: list[int] = field(default_factory=list)  # empezados, U4 sin vencer
    con_promedio: list[merito.Curso] = field(default_factory=list)  # (créditos, nota)


async def historial_de(
    session: AsyncSession, persona_id: int, creditos: dict[int, int]
) -> Historial:
    """Un periodo cerrado (U4 vencida, regla 11) aprueba los cursos con promedio final
    ≥ 11; uno empezado y sin cerrar los deja «cursando». Las notas de un periodo sin
    cerrar nunca aprueban. Un curso desaprobado no cuenta, pero su promedio sí entra en
    `con_promedio` (el acumulado de `/estudiante/merito`)."""
    historial = Historial(
        ciclos=dict(await matricula.periodos_del_estudiante(session, persona_id))
    )
    # ponytail: unas consultas por periodo (son unos 5); juntarlas si llegan a pesar.
    for p in reversed(
        await programacion.periodos_por_id(session, list(historial.ciclos))
    ):
        if p.inicio > hoy():  # aún no empieza: no cuenta, aunque esté matriculado
            continue
        detalles = await matricula.detalles_matriculados(session, persona_id, p.id)
        cursos = {
            s.id: s.curso_id
            for s in await programacion.secciones_por_id(session, list(detalles))
        }
        if not await merito.publicado(session, p.id):
            historial.sin_publicar.append(p.id)
            historial.cursando.update({c: p.codigo for c in cursos.values()})
            continue
        finales = await promedios_finales(
            session, p.id, {d: s for s, (d, _) in detalles.items()}
        )
        for seccion, (detalle, _) in detalles.items():
            nota = finales[detalle]
            if nota is None:
                continue
            curso_id = cursos[seccion]
            if curso_id in creditos:  # un curso de otro plan no pesa en el promedio
                historial.con_promedio.append((creditos[curso_id], nota))
            if nota >= NOTA_APROBATORIA:
                historial.aprobados.setdefault(curso_id, (nota, p.codigo))
    return historial


async def acceso_a_matricula(session: AsyncSession, persona_id: int) -> Acceso:
    """Lo que `matricula` necesita de las notas: los cursos aprobados y, si algún
    periodo ya empezado sigue sin cerrar, la matrícula congelada hasta el día
    siguiente a su fecha límite de la U4. Solo lee.

    Un periodo sin fecha de U4 no se puede congelar (no hay fecha que dar): se ignora.
    """
    historial = await historial_de(session, persona_id, {})
    desde: list[tuple[date, int]] = []
    for periodo_id in historial.sin_publicar:
        if 4 in (limites := await programacion.fechas_limite(session, periodo_id)):
            desde.append((limites[4] + timedelta(days=1), periodo_id))
    congelada = (
        Congelada(periodo_id=max(desde)[1], desde=max(desde)[0]) if desde else None
    )
    return Acceso(aprobados=frozenset(historial.aprobados), congelada=congelada)


def _curso(c: CursoDelPlan) -> CursoDeUnPlan:
    return CursoDeUnPlan(
        codigo=c.codigo,
        nombre=c.nombre,
        ciclo=c.ciclo,
        creditos=c.creditos,
        condicion=c.condicion,  # pyright: ignore[reportArgumentType]
        horas_teoria=c.horas_teoria,
        horas_practica=c.horas_practica,
        horas_laboratorio=c.horas_laboratorio,
        requisitos=[r.codigo for r in c.requisitos],
        correquisitos=[r.codigo for r in c.correquisitos],
    )


def _curso_plan(
    c: CursoDelPlan, estado: EstadoCurso, historial: Historial
) -> CursoPlan:
    nota, periodo = None, None
    if estado == "aprobado":
        nota, periodo = historial.aprobados[c.id]
    elif estado == "cursando":
        periodo = historial.cursando[c.id]
    return CursoPlan(
        **_curso(c).model_dump(), estado=estado, nota=nota, periodo=periodo
    )


def estados(cursos: list[CursoDelPlan], historial: Historial) -> list[CursoPlan]:
    """Aprobado, cursando, habilitado (todos sus prerrequisitos aprobados; un
    prerrequisito cursando no habilita) o pendiente. Los correquisitos no bloquean."""
    resultado: list[CursoPlan] = []
    for c in cursos:
        if c.id in historial.aprobados:
            estado: EstadoCurso = "aprobado"
        elif c.id in historial.cursando:
            estado = "cursando"
        elif all(r.id in historial.aprobados for r in c.requisitos):
            estado = "habilitado"
        else:
            estado = "pendiente"
        resultado.append(_curso_plan(c, estado, historial))
    return resultado


def ciclos_del(cursos: Sequence[CursoDeUnPlan]) -> list[CicloPlan]:
    """Un renglón por ciclo, con todos sus cursos (electivos incluidos). Los conteos por
    estado solo suman en los cursos del alumno (`CursoPlan`)."""
    ciclos: dict[int, CicloPlan] = {}
    for c in cursos:
        r = ciclos.setdefault(
            c.ciclo,
            CicloPlan(
                ciclo=c.ciclo,
                cursos=0,
                creditos=0,
                aprobados=0,
                cursando=0,
                por_llevar=0,
            ),
        )
        r.cursos += 1
        r.creditos += c.creditos
        if not isinstance(c, CursoPlan):
            continue
        if c.estado == "aprobado":
            r.aprobados += 1
        elif c.estado == "cursando":
            r.cursando += 1
        else:
            r.por_llevar += 1
    return list(ciclos.values())


def resumen_de(
    cursos: list[CursoPlan], electivos_requeridos: int, promedio: float | None
) -> ResumenPlan:
    """Cursos y créditos de los obligatorios; los créditos electivos, aparte."""
    obligatorios = [c for c in cursos if c.condicion == "obligatorio"]
    aprobados = [c for c in obligatorios if c.estado == "aprobado"]
    return ResumenPlan(
        cursos_total=len(obligatorios),
        cursos_aprobados=len(aprobados),
        creditos_total=sum(c.creditos for c in obligatorios),
        creditos_aprobados=sum(c.creditos for c in aprobados),
        creditos_electivos_requeridos=electivos_requeridos,
        creditos_electivos_aprobados=sum(
            c.creditos
            for c in cursos
            if c.condicion == "electivo" and c.estado == "aprobado"
        ),
        promedio_ponderado=promedio,
    )


async def _equivalencias(
    session: AsyncSession, plan_id: int, cursos: list[CursoDelPlan]
) -> Equivalencias | None:
    """Una fila por curso del plan; `None` si el plan no tiene equivalencias."""
    filas = {
        e.curso_id: e for e in await planes_estudio.equivalencias_de(session, plan_id)
    }
    if not filas:
        return None
    return Equivalencias(
        plan=next(iter(filas.values())).plan,
        filas=[
            FilaEquivalencia(
                codigo=c.codigo,
                equivalente=CursoEquivalente(
                    codigo=e.codigo, nombre=e.nombre, creditos=e.creditos
                )
                if (e := filas.get(c.id))
                else None,
                tipo=e.tipo if e else None,  # pyright: ignore[reportArgumentType]
            )
            for c in cursos
        ],
    )


async def plan_academico(session: AsyncSession, persona_id: int) -> PlanAcademico:
    """Su plan: estado de cada curso, resumen, ciclos y equivalencias."""
    ficha = await matricula.ficha_del_estudiante(session, persona_id)
    plan = await planes_estudio.cursos_del_plan(session, ficha.plan_id)
    historial = await historial_de(
        session, persona_id, {c.id: c.creditos for c in plan}
    )
    cursos = estados(plan, historial)
    planes = await planes_estudio.planes_de_la_carrera(session, ficha.plan_id)
    propio = next(p for p in planes if p.propio)
    promedio = merito.ponderado(historial.con_promedio)
    actual = await programacion.periodo_actual(session)
    return PlanAcademico(
        estudiante=EstudiantePlan(
            codigo=ficha.codigo,
            ingreso=ficha.ingreso,
            sede=ficha.sede,
            ciclo_actual=historial.ciclos.get(actual.id) if actual else None,
        ),
        plan=DatosPlan.model_validate(propio, from_attributes=True),
        planes=[
            PlanDeLaCarrera.model_validate(p, from_attributes=True) for p in planes
        ],
        resumen=resumen_de(
            cursos,
            propio.creditos_electivos,
            None if promedio is None else float(promedio),
        ),
        ciclos=ciclos_del(cursos),
        cursos=cursos,
        equivalencias=await _equivalencias(session, ficha.plan_id, plan),
    )


async def cursos_de_un_plan(
    session: AsyncSession, persona_id: int, plan_id: int
) -> CursosDeUnPlan | None:
    """Los cursos de un plan de la carrera del alumno; `None` si no es de su carrera."""
    ficha = await matricula.ficha_del_estudiante(session, persona_id)
    planes = await planes_estudio.planes_de_la_carrera(session, ficha.plan_id)
    if plan_id not in {p.id for p in planes}:
        return None
    cursos = [_curso(c) for c in await planes_estudio.cursos_del_plan(session, plan_id)]
    return CursosDeUnPlan(ciclos=ciclos_del(cursos), cursos=cursos)
