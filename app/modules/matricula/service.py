from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import combinations
from typing import cast
from unicodedata import combining, normalize

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.excel import generar_xlsx
from app.core.fecha import ahora, hoy
from app.modules.auditoria import service as auditoria
from app.modules.estructura_academica import service as estructura_academica
from app.modules.identidad import service as identidad
from app.modules.matricula import schemas
from app.modules.matricula.exceptions import (
    MatriculaCompletada,
    MatriculaConcurrente,
    MatriculaCongelada,
    NoSePuedeMatricular,
    SeccionInvalida,
    SinCodigoLibre,
    SinCupo,
    SinMatriculaCompletada,
    SinPeriodo,
)
from app.modules.matricula.models import (
    DetalleMatricula,
    DetalleMatriculaGrupo,
    Estudiante,
    Matricula,
)
from app.modules.pagos import service as pagos
from app.modules.planes_estudio import service as planes_estudio
from app.modules.planes_estudio.service import CursoDelPlan
from app.modules.programacion import service as programacion
from app.modules.programacion.schemas import (
    Bloque,
    ClaseDeHoy,
    PeriodoMatricula,
    PeriodoProgramado,
    SeccionOfertada,
)


@dataclass(frozen=True)
class Congelada:
    """Su matrícula de `periodo_id` sigue en curso: matricula otra desde `desde`."""

    periodo_id: int
    desde: date


@dataclass(frozen=True)
class Acceso:
    """Lo que `evaluacion` sabe del alumno y `matricula` no puede importar: los cursos
    aprobados (`curso_id`, regla 10) y si su matrícula está congelada."""

    aprobados: frozenset[int]
    congelada: Congelada | None


@dataclass(frozen=True)
class _Elegido:
    """Un curso elegido con lo que `_validar` necesita, ya resuelto."""

    codigo: str
    creditos: int
    bloques: list[Bloque]  # los de su sección y solo los de su grupo elegido
    sin_cupo: bool
    correquisitos: list[str]  # los correquisitos que no están aprobados


async def es_estudiante(session: AsyncSession, persona_id: int) -> bool:
    return await session.get(Estudiante, persona_id) is not None


# Los códigos `AA15210NNN` del 101 al 212 son del seed; los del alta automática
# empiezan en el 301.
_PRIMER_NUMERO = 301
_ULTIMO_NUMERO = 999


async def crear_estudiante(
    session: AsyncSession,
    nombres: str,
    paterno: str,
    materno: str,
    correo: str,
    plan_id: int,
    sede_id: int,
    periodo: PeriodoMatricula,
) -> int:
    """Crea la persona, su fila `estudiante` (código siguiente `AA15210NNN`, con `AA` =
    el año del `periodo` de ingreso: así su primer ciclo es el 1) y su deuda del derecho
    de matrícula, que vence al cerrar el plazo (o en 7 días, si ya cerró). Sin
    matrícula, con `flush` (sin `commit`). El `usuario` y el rol los pone
    `enlazar_usuario`. Da el `persona.id`. Quien llama serializa las altas (candado):
    sin él, dos altas a la vez tomarían el mismo número y la `unique` frenaría a una.
    Sin números libres, lanza `SinCodigoLibre`; sin el concepto de matrícula,
    `SinConceptoDeMatricula`."""
    prefijo = f"{periodo.codigo[2:4]}15210"
    usados = await session.scalars(
        select(Estudiante.codigo).where(Estudiante.codigo.like(f"{prefijo}%"))
    )
    numero = max([_PRIMER_NUMERO - 1, *(int(c[-3:]) for c in usados)]) + 1
    if numero > _ULTIMO_NUMERO:
        raise SinCodigoLibre
    persona = await identidad.crear_persona(session, nombres, paterno, materno, correo)
    codigo = f"{prefijo}{numero:03d}"
    session.add(
        Estudiante(
            persona_id=persona.id,
            codigo=codigo,
            plan_id=plan_id,
            sede_id=sede_id,
            periodo_ingreso_id=periodo.id,
        )
    )
    await session.flush()
    vence = periodo.plazo_fin
    if vence < hoy():  # en el periodo en curso el plazo ya pasó
        vence = hoy() + timedelta(days=7)
    await pagos.emitir_derecho_de_matricula(session, persona.id, codigo, periodo, vence)
    return persona.id


async def codigo_de(session: AsyncSession, persona_id: int) -> str:
    """El código de estudiante (10 dígitos) de esa persona."""
    return (
        await session.execute(
            select(Estudiante.codigo).where(Estudiante.persona_id == persona_id)
        )
    ).scalar_one()


async def ficha_del_estudiante(
    session: AsyncSession, persona_id: int
) -> schemas.FichaEstudiante:
    """Su código, su plan, su periodo de ingreso (`2024B`) y su sede."""
    estudiante = await session.get_one(Estudiante, persona_id)
    (ingreso,) = await programacion.periodos_por_id(
        session, [estudiante.periodo_ingreso_id]
    )
    return schemas.FichaEstudiante(
        codigo=estudiante.codigo,
        plan_id=estudiante.plan_id,
        ingreso=ingreso.codigo,
        sede=await estructura_academica.nombre_sede(session, estudiante.sede_id),
    )


async def estudiante_de(session: AsyncSession, matricula_id: int) -> int | None:
    """El `persona_id` del estudiante de la matrícula, o `None` si no existe."""
    matricula = await session.get(Matricula, matricula_id)
    return matricula.estudiante_id if matricula else None


async def _periodo_que_matricula(
    session: AsyncSession, persona_id: int
) -> PeriodoMatricula | None:
    """El nuevo (sin ninguna matrícula `completado`; un borrador no cuenta), el periodo
    de ingreso; los demás, el siguiente."""
    completada = select(Matricula.id).where(
        Matricula.estudiante_id == persona_id, Matricula.estado == "completado"
    )
    if await session.scalar(completada.limit(1)) is None:
        return await programacion.periodo_de_ingreso(session)
    return await programacion.periodo_de_matricula(session)


async def _periodo(session: AsyncSession, persona_id: int) -> PeriodoMatricula:
    periodo = await _periodo_que_matricula(session, persona_id)
    if periodo is None:
        raise SinPeriodo
    return periodo


async def _matricula_de(
    session: AsyncSession, persona_id: int, periodo_id: int, *, bloquear: bool = False
) -> Matricula | None:
    """Con `bloquear`, la fila queda bloqueada hasta el fin de la transacción."""
    consulta = select(Matricula).where(
        Matricula.estudiante_id == persona_id, Matricula.periodo_id == periodo_id
    )
    return await session.scalar(consulta.with_for_update() if bloquear else consulta)


async def _detalles(
    session: AsyncSession, matricula: Matricula | None
) -> dict[int, tuple[int, int | None]]:
    """Sección → (detalle, grupo elegido) de cada detalle de la matrícula."""
    if matricula is None:
        return {}
    filas = await session.execute(
        select(
            DetalleMatricula.seccion_id,
            DetalleMatricula.id,
            DetalleMatriculaGrupo.grupo_id,
        )
        .outerjoin(
            DetalleMatriculaGrupo,
            DetalleMatriculaGrupo.detalle_id == DetalleMatricula.id,
        )
        .where(DetalleMatricula.matricula_id == matricula.id)
    )
    return {
        seccion_id: (detalle_id, grupo_id) for seccion_id, detalle_id, grupo_id in filas
    }


async def _ciclo(session: AsyncSession, estudiante: Estudiante, periodo_id: int) -> int:
    """El ciclo que el estudiante matricula: periodos desde su ingreso, más uno."""
    desde = estudiante.periodo_ingreso_id
    return await programacion.periodos_entre(session, desde, periodo_id) + 1


async def _oferta(
    session: AsyncSession, estudiante: Estudiante, periodo_id: int, acceso: Acceso
) -> tuple[list[CursoDelPlan], frozenset[int], dict[int, list[SeccionOfertada]]]:
    """Cursos que puede matricular, cursos aprobados y secciones de cada curso.

    Aprobado = `acceso.aprobados` (nota final ≥ 11 de un periodo cerrado). Se
    lista un curso sin aprobar, con todos sus prerrequisitos aprobados, de su ciclo o
    anterior (o electivo de cualquier ciclo) y con al menos una sección en el periodo.
    """
    aprobados = acceso.aprobados
    ciclo = await _ciclo(session, estudiante, periodo_id)
    candidatos = [
        c
        for c in await planes_estudio.cursos_del_plan(session, estudiante.plan_id)
        if c.id not in aprobados
        and all(r.id in aprobados for r in c.requisitos)
        and (c.ciclo <= ciclo or c.condicion == "electivo")
    ]
    por_curso: dict[int, list[SeccionOfertada]] = defaultdict(list)
    for seccion in await programacion.secciones_de(
        session, periodo_id, [c.id for c in candidatos]
    ):
        por_curso[seccion.curso_id].append(seccion)
    return [c for c in candidatos if c.id in por_curso], aprobados, por_curso


async def _matriculados(
    session: AsyncSession,
    estudiante: Estudiante,
    periodo_id: int,
    elegidas: dict[int, tuple[int, int | None]],
) -> tuple[list[CursoDelPlan], dict[int, SeccionOfertada]]:
    """Sus cursos de ese periodo y, de cada uno, solo su sección y su grupo elegidos."""
    curso_ids = await programacion.cursos_de_secciones(session, list(elegidas))
    secciones = {
        s.curso_id: s.model_copy(
            update={"grupos": [g for g in s.grupos if g.id == elegidas[s.id][1]]}
        )
        for s in await programacion.secciones_de(session, periodo_id, list(curso_ids))
        if s.id in elegidas
    }
    cursos = [
        c
        for c in await planes_estudio.cursos_del_plan(session, estudiante.plan_id)
        if c.id in secciones
    ]
    return cursos, secciones


async def _revisar_congelada(session: AsyncSession, acceso: Acceso) -> None:
    if acceso.congelada is not None:
        [periodo] = await programacion.periodos_por_id(
            session, [acceso.congelada.periodo_id]
        )
        raise MatriculaCongelada(periodo.codigo, acceso.congelada.desde)


async def _ocupados(
    session: AsyncSession, columna: InstrumentedAttribute[int], ids: list[int]
) -> dict[int, int]:
    """Cuántas filas de matrícula (borrador o completada) tiene cada id de `columna`."""
    filas = await session.execute(
        select(columna, func.count()).where(columna.in_(ids)).group_by(columna)
    )
    return {i: n for i, n in filas}


def _validar(elegidos: list[_Elegido]) -> schemas.Validacion:
    """Créditos, cruces, cupos y correquisitos de los cursos elegidos (sin BD)."""
    codigos = {e.codigo for e in elegidos}
    return schemas.Validacion(
        creditos=sum(e.creditos for e in elegidos),
        cruces=[
            schemas.Cruce(
                cursos=[a.codigo, b.codigo], dia=x.dia, inicio=max(x.inicio, y.inicio)
            )
            for a, b in combinations(elegidos, 2)
            for x in a.bloques
            for y in b.bloques
            if x.dia == y.dia and x.inicio < y.fin and y.inicio < x.fin
        ],
        sin_cupo=[e.codigo for e in elegidos if e.sin_cupo],
        correquisitos=[
            schemas.CorrequisitoFaltante(curso=e.codigo, requiere=r)
            for e in elegidos
            for r in e.correquisitos
            if r not in codigos
        ],
    )


async def ver_matricula(
    session: AsyncSession,
    persona_id: int,
    acceso: Acceso,
    periodo: PeriodoMatricula | None = None,
) -> schemas.Matricula:
    """La matrícula del periodo que se matricula (o la de `periodo`); no escribe nada.

    Congelada, es su matrícula completada del periodo en curso, solo con sus cursos
    (cada uno con su sección y su grupo), y `habilita_desde` con la fecha.
    """
    estudiante = await session.get_one(Estudiante, persona_id)
    aprobados = acceso.aprobados
    if acceso.congelada is not None:
        periodo = await programacion.periodo_de_matricula(
            session, acceso.congelada.periodo_id
        )
        if periodo is None:
            raise SinPeriodo
        matricula = await _matricula_de(session, persona_id, periodo.id)
        cursos, de_curso = await _matriculados(
            session, estudiante, periodo.id, await _detalles(session, matricula)
        )
        por_curso = {i: [s] for i, s in de_curso.items()}
    else:
        periodo = periodo or await _periodo(session, persona_id)
        matricula = await _matricula_de(session, persona_id, periodo.id)
        cursos, aprobados, por_curso = await _oferta(
            session, estudiante, periodo.id, acceso
        )
    ofertadas = [s for secciones in por_curso.values() for s in secciones]
    de_seccion = await _ocupados(
        session, DetalleMatricula.seccion_id, [s.id for s in ofertadas]
    )
    de_grupo = await _ocupados(
        session,
        DetalleMatriculaGrupo.grupo_id,
        [g.id for s in ofertadas for g in s.grupos],
    )
    elegidas = await _detalles(session, matricula)

    def libres(cupo: int, ocupados: int) -> int:
        return max(cupo - ocupados, 0)

    elegidos: list[_Elegido] = []
    for c in cursos:
        for s in por_curso[c.id]:
            if s.id not in elegidas:
                continue
            grupo = next((g for g in s.grupos if g.id == elegidas[s.id][1]), None)
            elegidos.append(
                _Elegido(
                    codigo=c.codigo,
                    creditos=c.creditos,
                    bloques=s.bloques + (grupo.bloques if grupo else []),
                    sin_cupo=de_seccion.get(s.id, 0) > s.cupo
                    or (grupo is not None and de_grupo.get(grupo.id, 0) > grupo.cupo),
                    correquisitos=[
                        r.codigo for r in c.correquisitos if r.id not in aprobados
                    ],
                )
            )

    return schemas.Matricula(
        periodo=periodo.codigo,
        plazo_inicio=periodo.plazo_inicio,
        plazo_fin=periodo.plazo_fin,
        plan=await planes_estudio.nombre_plan(session, estudiante.plan_id),
        sede=await estructura_academica.nombre_sede(session, estudiante.sede_id),
        deuda_pendiente=await pagos.tiene_deuda(session, persona_id),
        max_creditos=periodo.max_creditos,
        validacion=_validar(elegidos),
        numero=matricula.numero if matricula else None,
        estado=cast(schemas.EstadoMatricula | None, matricula and matricula.estado),
        habilita_desde=acceso.congelada.desde if acceso.congelada else None,
        cursos=[
            schemas.CursoMatricula(
                codigo=c.codigo,
                nombre=c.nombre,
                creditos=c.creditos,
                condicion=cast(schemas.Condicion, c.condicion),
                ciclo=c.ciclo,
                requisitos=[
                    schemas.RequisitoCurso(codigo=r.codigo, aprobado=r.id in aprobados)
                    for r in c.requisitos
                ],
                elegida=next(
                    (
                        schemas.Eleccion(seccion=s.id, grupo=elegidas[s.id][1])
                        for s in por_curso[c.id]
                        if s.id in elegidas
                    ),
                    None,
                ),
                secciones=[
                    schemas.SeccionDisponible(
                        id=s.id,
                        codigo=s.codigo,
                        libres=libres(s.cupo, de_seccion.get(s.id, 0)),
                        cupo=s.cupo,
                        bloques=s.bloques,
                        grupos=[
                            schemas.GrupoDisponible(
                                id=g.id,
                                codigo=g.codigo,
                                libres=libres(g.cupo, de_grupo.get(g.id, 0)),
                                cupo=g.cupo,
                                bloques=g.bloques,
                            )
                            for g in s.grupos
                        ],
                    )
                    for s in por_curso[c.id]
                ],
            )
            for c in cursos
        ],
    )


async def _crear(
    session: AsyncSession, estudiante: Estudiante, periodo_id: int
) -> Matricula:
    """Borrador nuevo: el número sigue al mayor; el ciclo cuenta desde el ingreso."""
    mayor = await session.scalar(select(func.max(Matricula.numero)))
    numero = int(mayor.removeprefix("52-")) + 1 if mayor else 1
    matricula = Matricula(
        numero=f"52-{numero:07d}",
        estudiante_id=estudiante.persona_id,
        periodo_id=periodo_id,
        estado="borrador",
        ciclo=await _ciclo(session, estudiante, periodo_id),
        completada_en=None,
    )
    session.add(matricula)
    await session.flush()
    return matricula


def _pares(elegidas: dict[int, int | None]) -> list[list[int | None]]:
    """`[seccion, grupo]` ordenados por sección, para la auditoría."""
    return [[seccion, elegidas[seccion]] for seccion in sorted(elegidas)]


def _revisar_forma(
    por_curso: dict[int, list[SeccionOfertada]], secciones: list[schemas.Eleccion]
) -> dict[int, SeccionOfertada]:
    """Revisa la forma de las elecciones (sin cupos) y devuelve las secciones ofertadas.

    Secciones ofertadas a sus cursos listados (con sus prerrequisitos y su plan de
    ingreso), una por curso, y el grupo de la sección si tiene grupos (si no, `None`).
    """
    ofertadas = {s.id: s for lista in por_curso.values() for s in lista}
    if any(e.seccion not in ofertadas for e in secciones):
        raise SeccionInvalida("Esa sección no está disponible para ti.")
    if len({ofertadas[e.seccion].curso_id for e in secciones}) < len(secciones):
        raise SeccionInvalida("Elige una sola sección por curso.")
    for e in secciones:
        grupos = {g.id for g in ofertadas[e.seccion].grupos}
        if e.grupo is None and grupos:
            raise SeccionInvalida("Elige un grupo de laboratorio o práctica.")
        if e.grupo is not None and e.grupo not in grupos:
            raise SeccionInvalida("Ese grupo no es de esa sección.")
    return ofertadas


async def _revisar_cupos(
    session: AsyncSession,
    ofertadas: dict[int, SeccionOfertada],
    pedidas: dict[int, int | None],
    entran: list[int],
    cambian: list[int],
) -> None:
    """Bloquea las secciones que `entran` o `cambian` de grupo, cuenta sus ocupados y
    lanza `SinCupo` si la sección (solo las que entran: las que cambian ya tienen al
    alumno dentro) o el grupo elegido ya está lleno."""
    await programacion.bloquear_secciones(session, sorted(entran + cambian))
    ocupadas = await _ocupados(session, DetalleMatricula.seccion_id, entran)
    if any(ocupadas.get(s, 0) >= ofertadas[s].cupo for s in entran):
        raise SinCupo("Esa sección ya no tiene cupo.")
    grupos = {g: s for s in entran + cambian if (g := pedidas[s]) is not None}
    ocupados = await _ocupados(session, DetalleMatriculaGrupo.grupo_id, list(grupos))
    cupos = {g.id: g.cupo for s in grupos.values() for g in ofertadas[s].grupos}
    if any(ocupados.get(g, 0) >= cupos[g] for g in grupos):
        raise SinCupo("Ese grupo ya no tiene cupo.")


async def guardar_borrador(
    session: AsyncSession,
    persona_id: int,
    secciones: list[schemas.Eleccion],
    acceso: Acceso,
) -> schemas.Matricula:
    """Reemplaza las secciones y grupos del borrador (lo crea si falta) y lo audita.

    Valida la forma (`_revisar_forma`) y que las secciones y grupos que entran tengan
    cupo: bloquea la matrícula y esas secciones, así dos a la vez no pasan el cupo.
    Lanza `MatriculaCongelada` antes que cualquier otra revisión.
    """
    await _revisar_congelada(session, acceso)
    periodo = await _periodo(session, persona_id)
    estudiante = await session.get_one(Estudiante, persona_id)
    matricula = await _matricula_de(session, persona_id, periodo.id, bloquear=True)
    if matricula is not None and matricula.estado == "completado":
        raise MatriculaCompletada
    _, _, por_curso = await _oferta(session, estudiante, periodo.id, acceso)
    ofertadas = _revisar_forma(por_curso, secciones)

    pedidas = {e.seccion: e.grupo for e in secciones}
    detalles = await _detalles(session, matricula)
    guardadas = {seccion: grupo for seccion, (_, grupo) in detalles.items()}
    if matricula is not None and guardadas == pedidas:
        return await ver_matricula(session, persona_id, acceso)
    salen = guardadas.keys() - pedidas.keys()
    cambian = {
        s for s in guardadas.keys() & pedidas.keys() if guardadas[s] != pedidas[s]
    }
    entran = sorted(pedidas.keys() - guardadas.keys())
    if entran or cambian:
        await _revisar_cupos(session, ofertadas, pedidas, entran, sorted(cambian))

    try:
        accion = "actualizar"
        if matricula is None:
            accion = "crear"
            matricula = await _crear(session, estudiante, periodo.id)
        viejos = [detalles[s][0] for s in salen | cambian]
        if viejos:
            await session.execute(
                delete(DetalleMatriculaGrupo).where(
                    DetalleMatriculaGrupo.detalle_id.in_(viejos)
                )
            )
        if salen:
            await session.execute(
                delete(DetalleMatricula).where(
                    DetalleMatricula.id.in_([detalles[s][0] for s in salen])
                )
            )
        nuevos = [
            DetalleMatricula(matricula_id=matricula.id, seccion_id=s) for s in entran
        ]
        session.add_all(nuevos)
        await session.flush()
        detalle_de = {s: d for s, (d, _) in detalles.items()} | {
            d.seccion_id: d.id for d in nuevos
        }
        session.add_all(
            DetalleMatriculaGrupo(detalle_id=detalle_de[s], grupo_id=grupo)
            for s in sorted(cambian | set(entran))
            if (grupo := pedidas[s]) is not None
        )
        await auditoria.registrar(
            session,
            usuario_id=await identidad.usuario_id_de(session, persona_id),
            accion=accion,
            tabla=Matricula.__tablename__,
            registro_id=matricula.id,
            cambios={
                "secciones": {
                    "antes": _pares(guardadas) if accion == "actualizar" else None,
                    "despues": _pares(pedidas),
                }
            },
        )
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise MatriculaConcurrente from e
    return await ver_matricula(session, persona_id, acceso)


def _motivos(m: schemas.Matricula) -> list[str]:
    """Lo que impide matricular, en el orden de las reglas; vacío si todo se cumple."""
    v = m.validacion
    motivos = [f"{c.curso} se lleva con {c.requiere}" for c in v.correquisitos]
    if v.creditos == 0:
        motivos.append("elige al menos un curso")
    elif v.creditos > m.max_creditos:
        motivos.append(f"pasas de {m.max_creditos} créditos (llevas {v.creditos})")
    cruzados = dict.fromkeys(tuple(c.cursos) for c in v.cruces)
    motivos += [f"{a} y {b} se cruzan" for a, b in cruzados]
    motivos += [f"{c} no tiene cupo" for c in v.sin_cupo]
    if m.deuda_pendiente:
        motivos.append("tienes una deuda pendiente")
    return motivos


async def completar(
    session: AsyncSession, persona_id: int, acceso: Acceso
) -> schemas.Matricula:
    """Pasa el borrador a `completado` si cumple las reglas; desde ahí queda bloqueado.

    Bloquea la matrícula, así un `PUT` y un «Matricular» a la vez no se mezclan. Sin
    matrícula cuenta como 0 créditos y no se puede matricular. Lanza
    `MatriculaCongelada` antes que cualquier otra revisión.
    """
    await _revisar_congelada(session, acceso)
    periodo = await _periodo(session, persona_id)
    estudiante = await session.get_one(Estudiante, persona_id)
    matricula = await _matricula_de(session, persona_id, periodo.id, bloquear=True)
    if matricula is not None and matricula.estado == "completado":
        raise MatriculaCompletada
    _, _, por_curso = await _oferta(session, estudiante, periodo.id, acceso)
    guardadas = await _detalles(session, matricula)
    _revisar_forma(
        por_curso,
        [schemas.Eleccion(seccion=s, grupo=g) for s, (_, g) in guardadas.items()],
    )
    actual = await ver_matricula(session, persona_id, acceso)
    if motivos := _motivos(actual):
        raise NoSePuedeMatricular(f"No puedes matricularte: {'; '.join(motivos)}")
    if matricula is None:  # sin matrícula son 0 créditos
        raise NoSePuedeMatricular("No puedes matricularte: elige al menos un curso")
    matricula.estado = "completado"
    matricula.completada_en = ahora()
    await auditoria.registrar(
        session,
        usuario_id=await identidad.usuario_id_de(session, persona_id),
        accion="actualizar",
        tabla=Matricula.__tablename__,
        registro_id=matricula.id,
        cambios={"estado": {"antes": "borrador", "despues": "completado"}},
    )
    await session.commit()
    # Ya no es nuevo: sin `periodo`, la respuesta sería la oferta del siguiente.
    return await ver_matricula(session, persona_id, acceso, periodo)


async def inicio_estudiante(
    session: AsyncSession, persona_id: int
) -> schemas.InicioEstudiante:
    """La portada del estudiante: sus clases de hoy, su matrícula del periodo en curso,
    su deuda y el plazo del periodo que se matricula. Solo lee: no escribe nada."""
    estudiante = await session.get_one(Estudiante, persona_id)
    fecha, hora = hoy(), ahora().time()
    actual = await programacion.periodo_actual(session)
    matricula = await _matricula_de(session, persona_id, actual.id) if actual else None
    detalles = await _detalles(session, matricula)

    clases: list[ClaseDeHoy] = []
    if matricula is not None and matricula.estado == "completado":
        programadas = await programacion.clases_programadas(
            session,
            list(detalles),
            [g for _, g in detalles.values() if g is not None],
            fecha.isoweekday(),
        )
        aulas = await estructura_academica.nombres_de_aulas(
            session, [c.aula_id for c in programadas]
        )
        cursos = await planes_estudio.nombres_de_cursos(
            session, [c.curso_id for c in programadas]
        )
        clases = [
            ClaseDeHoy(
                curso=cursos[c.curso_id],
                tipo=c.tipo,
                inicio=c.inicio,
                fin=c.fin,
                aula=aulas[c.aula_id],
                seccion=c.seccion,
                grupo=c.grupo,
                estado=programacion.estado_clase(c.inicio, c.fin, hora),
            )
            for c in programadas
        ]

    siguiente = await _periodo_que_matricula(session, persona_id)
    de_siguiente = (
        await _matricula_de(session, persona_id, siguiente.id) if siguiente else None
    )
    return schemas.InicioEstudiante(
        fecha=fecha,
        hora=hora,
        periodo=actual.codigo if actual else None,
        clases=clases,
        matricula=schemas.MatriculaActual(
            numero=matricula.numero,
            estado=cast(schemas.EstadoMatricula, matricula.estado),
            cursos=len(detalles),
            plan=await planes_estudio.nombre_plan(session, estudiante.plan_id),
        )
        if matricula
        else None,
        deuda_pendiente=await pagos.tiene_deuda(session, persona_id),
        siguiente=schemas.SiguienteMatricula(
            periodo=siguiente.codigo,
            plazo_inicio=siguiente.plazo_inicio,
            plazo_fin=siguiente.plazo_fin,
            estado=cast(
                schemas.EstadoMatricula | None, de_siguiente and de_siguiente.estado
            ),
        )
        if siguiente
        else None,
    )


async def datos_constancia(
    session: AsyncSession, persona_id: int, periodo: str
) -> schemas.DatosConstancia:
    """Los cursos, créditos y horario de la matrícula completada de ese periodo.

    Lanza `SinMatriculaCompletada` si el periodo no existe o no hay matrícula, o está en
    borrador. Solo lee: no escribe nada.
    """
    actual = await programacion.periodo_por_codigo(session, periodo)
    matricula = await _matricula_de(session, persona_id, actual.id) if actual else None
    if actual is None or matricula is None or matricula.estado != "completado":
        raise SinMatriculaCompletada
    estudiante = await session.get_one(Estudiante, persona_id)
    elegidas = await _detalles(session, matricula)
    cursos_del_periodo, secciones = await _matriculados(
        session, estudiante, actual.id, elegidas
    )
    cursos: list[schemas.CursoConstancia] = []
    for c in cursos_del_periodo:
        s = secciones[c.id]
        grupo = next((g for g in s.grupos if g.id == elegidas[s.id][1]), None)
        cursos.append(
            schemas.CursoConstancia(
                codigo=c.codigo,
                nombre=c.nombre,
                creditos=c.creditos,
                seccion=s.codigo,
                grupo=grupo.codigo if grupo else None,
                bloques=sorted(
                    s.bloques + (grupo.bloques if grupo else []),
                    key=lambda b: (b.dia, b.inicio),
                ),
            )
        )
    return schemas.DatosConstancia(
        matricula_id=matricula.id,
        numero=matricula.numero,
        periodo=actual.codigo,
        codigo_estudiante=estudiante.codigo,
        plan=await planes_estudio.nombre_plan(session, estudiante.plan_id),
        sede=await estructura_academica.nombre_sede(session, estudiante.sede_id),
        cursos=cursos,
        total_creditos=sum(c.creditos for c in cursos),
    )


async def periodo_visible(
    session: AsyncSession, persona_id: int
) -> PeriodoProgramado | None:
    """El periodo que el estudiante ve en sus cursos, horario, material, asistencia y
    notas: el que está en curso; sin matrícula completada en él (o en vacaciones), el
    más próximo que ya matriculó y aún no empieza. Si tampoco hay, el que está en curso
    (`None` en vacaciones)."""
    completadas = [p for p, _ in await periodos_del_estudiante(session, persona_id)]
    actual = await programacion.periodo_actual(session)
    ids = completadas + ([actual.id] if actual else [])
    periodos = await programacion.periodos_por_id(session, ids)  # del más nuevo
    en_curso = next((p for p in periodos if actual and p.id == actual.id), None)
    if en_curso and en_curso.id in completadas:
        return en_curso
    proximos = [p for p in periodos if p.inicio > hoy()]
    return proximos[-1] if proximos else en_curso


async def cursos_del_estudiante(
    session: AsyncSession, persona_id: int
) -> schemas.CursosEstudiante:
    """Los cursos de cada matrícula completada en un periodo ya empezado (el actual y
    los pasados) y en el que se ve sin haber empezado (`periodo_visible`), del más nuevo
    al más viejo, con su sección, docente, enlace y horario
    semanal. Solo lee: no escribe nada."""
    estudiante = await session.get_one(Estudiante, persona_id)
    matriculas = {
        m.periodo_id: m
        for m in await session.scalars(
            select(Matricula).where(
                Matricula.estudiante_id == persona_id, Matricula.estado == "completado"
            )
        )
    }
    plan = {
        c.id: c
        for c in await planes_estudio.cursos_del_plan(session, estudiante.plan_id)
    }
    fecha = hoy()
    visible = await periodo_visible(session, persona_id)
    periodos: list[schemas.PeriodoCursado] = []
    # ponytail: unas consultas por periodo (son unos 5); juntarlas si llegan a pesar.
    for p in await programacion.periodos_por_id(session, list(matriculas)):
        if p.inicio > fecha and not (visible and p.id == visible.id):
            continue
        elegidas = await _detalles(session, matriculas[p.id])
        secciones = await programacion.secciones_por_id(session, list(elegidas))
        clases = await programacion.clases_programadas(
            session,
            list(elegidas),
            [g for _, g in elegidas.values() if g is not None],
        )
        aulas = await estructura_academica.nombres_de_aulas(
            session, [c.aula_id for c in clases]
        )
        docentes = await identidad.nombres_de_docentes(
            session, [s.docente_id for s in secciones]
        )
        periodos.append(
            schemas.PeriodoCursado(
                codigo=p.codigo,
                inicio=p.inicio,
                fin=p.fin,
                estado="finalizado" if p.fin < fecha else "en_curso",
                cursos=[
                    schemas.CursoCursado(
                        codigo=plan[s.curso_id].codigo,
                        nombre=plan[s.curso_id].nombre,
                        seccion=s.codigo,
                        docente=docentes[s.docente_id],
                        enlace_clase=s.enlace_clase,
                        horario=[
                            schemas.BloqueCursado(
                                tipo=c.tipo,
                                dia=c.dia,
                                inicio=c.inicio,
                                fin=c.fin,
                                aula=aulas[c.aula_id],
                                grupo=c.grupo,
                            )
                            for c in clases
                            if c.curso_id == s.curso_id
                        ],
                    )
                    for s in sorted(secciones, key=lambda s: plan[s.curso_id].codigo)
                ],
            )
        )
    return schemas.CursosEstudiante(periodos=periodos)


_DIAS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
_TIPOS = {"T": "Teoría", "P": "Práctica", "L": "Laboratorio"}


async def horario_xlsx(session: AsyncSession, persona_id: int) -> tuple[bytes, str]:
    """El Excel del horario del periodo en curso (una fila por clase, por día y hora) y
    su nombre de archivo.

    Lanza `SinMatriculaCompletada` si el periodo en curso no tiene matrícula completada
    o no hay periodo en curso.
    """
    periodos = (await cursos_del_estudiante(session, persona_id)).periodos
    periodo = next((p for p in periodos if p.estado == "en_curso"), None)
    if periodo is None:
        raise SinMatriculaCompletada
    clases = sorted(
        ((b, c) for c in periodo.cursos for b in c.horario),
        key=lambda clase: (clase[0].dia, clase[0].inicio),
    )
    columnas = (
        "Día",
        "Inicio",
        "Fin",
        "Código",
        "Curso",
        "Sección",
        "Grupo",
        "Tipo",
        "Aula",
        "Docente",
    )
    filas = [
        (
            _DIAS[b.dia - 1],
            f"{b.inicio:%H:%M}",
            f"{b.fin:%H:%M}",
            c.codigo,
            c.nombre,
            c.seccion,
            b.grupo,
            _TIPOS[b.tipo],
            b.aula,
            c.docente,
        )
        for b, c in clases
    ]
    return generar_xlsx("Horario", columnas, filas), f"Horario_{periodo.codigo}.xlsx"


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in normalize("NFD", texto.casefold()) if not combining(c))


async def alumnos_de_seccion(
    session: AsyncSession, seccion_id: int
) -> list[schemas.AlumnoMatriculado]:
    """Los alumnos de la sección: solo con matrícula `completado` (un borrador reserva
    cupo pero no cuenta), por apellidos y nombres, sin tomar en cuenta las tildes."""
    filas = (
        await session.execute(
            select(
                DetalleMatricula.id,
                DetalleMatriculaGrupo.grupo_id,
                Estudiante.codigo,
                Estudiante.persona_id,
            )
            .join(Matricula, Matricula.id == DetalleMatricula.matricula_id)
            .join(Estudiante, Estudiante.persona_id == Matricula.estudiante_id)
            .outerjoin(
                DetalleMatriculaGrupo,
                DetalleMatriculaGrupo.detalle_id == DetalleMatricula.id,
            )
            .where(
                DetalleMatricula.seccion_id == seccion_id,
                Matricula.estado == "completado",
            )
        )
    ).all()
    nombres = await identidad.nombres_con_apellidos(session, [f[3] for f in filas])
    alumnos = [
        schemas.AlumnoMatriculado(
            detalle_id=detalle_id,
            grupo_id=grupo_id,
            codigo=codigo,
            nombre=nombres[persona_id],
        )
        for detalle_id, grupo_id, codigo, persona_id in filas
    ]
    return sorted(alumnos, key=lambda a: (_sin_tildes(a.nombre), a.codigo))


async def secciones_matriculadas(
    session: AsyncSession, persona_id: int, periodo_id: int
) -> list[int]:
    """Los `id` de las secciones de su matrícula `completado` de ese periodo; vacío si
    no la tiene (un borrador no cuenta)."""
    return list(await detalles_matriculados(session, persona_id, periodo_id))


async def detalles_matriculados(
    session: AsyncSession, persona_id: int, periodo_id: int
) -> dict[int, tuple[int, int | None]]:
    """Sección → (detalle, grupo elegido) de su matrícula `completado` de ese periodo;
    `{}` si no la tiene (un borrador no cuenta)."""
    matricula = await _matricula_de(session, persona_id, periodo_id)
    if matricula is None or matricula.estado != "completado":
        return {}
    return await _detalles(session, matricula)


async def periodos_del_estudiante(
    session: AsyncSession, persona_id: int
) -> list[tuple[int, int]]:
    """`(periodo, ciclo)` de cada matrícula `completado` del estudiante, sin orden fijo
    (un borrador no cuenta)."""
    filas = await session.execute(
        select(Matricula.periodo_id, Matricula.ciclo).where(
            Matricula.estudiante_id == persona_id, Matricula.estado == "completado"
        )
    )
    return [(periodo_id, ciclo) for periodo_id, ciclo in filas]


async def cursadas_del_ciclo(
    session: AsyncSession, periodo_id: int, ciclo: int
) -> list[tuple[int, int, int]]:
    """`(estudiante, detalle, sección)` de cada curso de las matrículas `completado` de
    ese periodo y ciclo (un borrador no cuenta)."""
    filas = await session.execute(
        select(
            Matricula.estudiante_id, DetalleMatricula.id, DetalleMatricula.seccion_id
        )
        .join(DetalleMatricula, DetalleMatricula.matricula_id == Matricula.id)
        .where(
            Matricula.periodo_id == periodo_id,
            Matricula.ciclo == ciclo,
            Matricula.estado == "completado",
        )
    )
    return [(e, d, s) for e, d, s in filas]


async def contar_alumnos(session: AsyncSession, ids: list[int]) -> dict[int, int]:
    """Cuántos alumnos (matrícula `completado`) tiene cada sección; 0 si ninguno."""
    filas = await session.execute(
        select(DetalleMatricula.seccion_id, func.count())
        .join(Matricula, Matricula.id == DetalleMatricula.matricula_id)
        .where(DetalleMatricula.seccion_id.in_(ids), Matricula.estado == "completado")
        .group_by(DetalleMatricula.seccion_id)
    )
    cuentas = {seccion_id: n for seccion_id, n in filas}
    return {i: cuentas.get(i, 0) for i in ids}
