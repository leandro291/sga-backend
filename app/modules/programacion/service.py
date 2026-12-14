import logging
import os
import re
import secrets
from datetime import date, time
from typing import IO, Literal

from cloudinary.exceptions import Error as ErrorDeCloudinary
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import archivos
from app.core.fecha import ahora, hoy
from app.modules.auditoria import service as auditoria
from app.modules.auditoria.service import Cambio
from app.modules.estructura_academica import service as estructura_academica
from app.modules.identidad import service as identidad
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion.exceptions import (
    ArchivoInvalido,
    MaterialDuplicado,
    SinPermiso,
    SubidaFallida,
)
from app.modules.programacion.models import (
    EventoCalendario,
    Grupo,
    Horario,
    Material,
    Periodo,
    Seccion,
    TemaSemana,
)
from app.modules.programacion.schemas import (
    Bloque,
    BloqueDelDocente,
    BloquesDeSeccion,
    ClaseDeHoy,
    ClaseProgramada,
    EnlaceAgregado,
    EstadoClase,
    EventoDeCalendario,
    GrupoOfertado,
    HorarioDeSeccion,
    HorariosDeSeccion,
    InicioDocente,
    MaterialDeSeccion,
    MaterialRenombrado,
    MaterialSubido,
    PeriodoEnCurso,
    PeriodoMatricula,
    PeriodoProgramado,
    SeccionDelDocente,
    SeccionDictada,
    SeccionOfertada,
    SeccionPropia,
)

TipoMaterial = Literal["silabo", "archivo"]
TipoEnlace = Literal["enlace", "grabacion"]

_log = logging.getLogger(__name__)

_TOPE_BYTES = 10_485_760  # 10 MB, igual que el CHECK de `material`
_FORMATOS: dict[TipoMaterial, set[str]] = {
    "silabo": {"pdf"},
    "archivo": {"pdf", "pptx", "docx", "xlsx", "zip"},
}
_FORMATO_NO_PERMITIDO: dict[TipoMaterial, str] = {
    "silabo": "Formato no permitido. Usa un archivo PDF.",
    "archivo": "Formato no permitido. Usa PDF, PPTX, DOCX, XLSX o ZIP.",
}
# Restricción de la BD que choca con cada tipo y su mensaje.
_DUPLICADO: dict[TipoMaterial, tuple[str, str]] = {
    "silabo": (
        "ix_material_silabo_unico",
        "Se subió otro sílabo a la vez. Inténtalo de nuevo.",
    ),
    "archivo": (
        "uq_material_seccion_id_semana_titulo",
        "Ya hay un material con ese título en esa semana.",
    ),
}
_URL = re.compile(r"https?://[^\s/]+\.[^\s/]+(/\S*)?")  # la regla del lienzo
_URL_MAX = 2048  # el regex es cuadrático: se mide el largo antes de correrlo
_AUDITADOS = ("tipo", "semana", "titulo", "url", "cloudinary_asset_id", "bytes")


def _cambios_de_fila(material: Material, *, borra: bool) -> dict[str, Cambio]:
    """Los campos con valor de la fila, para la auditoría al crearla o al borrarla."""
    return {
        campo: {"antes": valor, "despues": None}
        if borra
        else {"antes": None, "despues": valor}
        for campo in _AUDITADOS
        if (valor := getattr(material, campo)) is not None
    }


def _limpiar_titulo(titulo: str | None) -> str:
    titulo = (titulo or "").strip()
    if not titulo:
        raise ArchivoInvalido("Escribe un título.")
    if len(titulo) > 120:
        raise ArchivoInvalido("El título pasa de 120 caracteres.")
    return titulo


async def _auditar(
    session: AsyncSession,
    persona_id: int,
    accion: str,
    material_id: int,
    cambios: dict[str, Cambio],
) -> None:
    await auditoria.registrar(
        session,
        usuario_id=await identidad.usuario_id_de(session, persona_id),
        accion=accion,
        tabla=Material.__tablename__,
        registro_id=material_id,
        cambios=cambios,
    )


async def _titulo_repetido(
    session: AsyncSession,
    seccion_id: int,
    semana: int,
    titulo: str,
    *,
    excepto: int | None = None,
) -> bool:
    """Si la sección ya tiene un material con ese título en esa semana."""
    repetido = select(Material.id).where(
        Material.seccion_id == seccion_id,
        Material.semana == semana,
        Material.titulo == titulo,
        Material.id != excepto,
    )
    return await session.scalar(repetido) is not None


def _es_repetido(e: SQLAlchemyError, restriccion: str) -> bool:
    """Si el error es el choque con esa restricción (otro igual entró a la vez)."""
    return isinstance(e, IntegrityError) and restriccion in str(e.orig)


def _validar_archivo(tipo: TipoMaterial, nombre: str, archivo: IO[bytes]) -> str:
    """Devuelve el formato (la extensión en minúsculas); deja el archivo al inicio."""
    formato = nombre.rpartition(".")[2].lower() if "." in nombre else ""
    if formato not in _FORMATOS[tipo]:
        raise ArchivoInvalido(_FORMATO_NO_PERMITIDO[tipo])
    tamano = archivo.seek(0, os.SEEK_END)
    archivo.seek(0)
    if tamano == 0:
        raise ArchivoInvalido("El archivo está vacío.")
    if tamano > _TOPE_BYTES:
        raise ArchivoInvalido("El archivo pesa más de 10 MB.")
    # La extensión se falsifica: PDF empieza con %PDF-; PPTX, DOCX, XLSX y ZIP son ZIP.
    firma = b"%PDF-" if formato == "pdf" else b"PK\x03\x04"
    cabecera = archivo.read(len(firma))
    archivo.seek(0)
    if cabecera != firma:
        raise ArchivoInvalido(_FORMATO_NO_PERMITIDO[tipo])
    return formato


async def _material_propio(
    session: AsyncSession, persona_id: int, material_id: int
) -> Material:
    """El material, si su sección es del docente; si no, `SinPermiso`."""
    material = await session.get(Material, material_id)
    if material is None:
        raise SinPermiso
    await seccion_del_docente(session, persona_id, material.seccion_id)
    return material


async def subir_material(
    session: AsyncSession,
    *,
    persona_id: int,
    seccion_id: int,
    tipo: TipoMaterial,
    semana: int | None,
    titulo: str | None,
    nombre: str,
    archivo: IO[bytes],
) -> MaterialSubido:
    """Valida, sube a Cloudinary y guarda solo los metadatos, con su auditoría.

    El sílabo ignora `semana` y `titulo`: va sin semana y se titula «Sílabo». Si la
    sección ya tiene uno, lo reemplaza (misma fila) y borra el archivo anterior.
    """
    await seccion_del_docente(session, persona_id, seccion_id)
    if tipo == "silabo":
        semana, titulo = None, "Sílabo"
    else:
        titulo = _limpiar_titulo(titulo)
        if semana is None:
            raise ArchivoInvalido("Elige una semana.")
    formato = _validar_archivo(tipo, nombre, archivo)

    # Los duplicados se ven antes de subir: así casi nunca hay que borrar en Cloudinary.
    previo = None
    if tipo == "silabo":
        previo = await session.scalar(
            select(Material).where(
                Material.seccion_id == seccion_id, Material.tipo == "silabo"
            )
        )
    elif semana is not None and await _titulo_repetido(
        session, seccion_id, semana, titulo
    ):
        raise MaterialDuplicado(_DUPLICADO[tipo][1])

    try:
        subido = await archivos.subir(
            archivo, f"material/{secrets.token_hex(8)}.{formato}"
        )
    except ErrorDeCloudinary as e:
        raise SubidaFallida from e

    publicado_en = ahora()
    campos = {
        "cloudinary_asset_id": subido["asset_id"],
        "cloudinary_public_id": subido["public_id"],
        "cloudinary_resource_type": subido["resource_type"],
        "cloudinary_version": subido["version"],
        "formato": formato,
        "bytes": subido["bytes"],
        "publicado_en": publicado_en,
    }
    anterior = previo.cloudinary_public_id if previo else None
    try:
        cambios: dict[str, Cambio]
        if previo is None:
            material = Material(
                seccion_id=seccion_id, semana=semana, tipo=tipo, titulo=titulo, **campos
            )
            session.add(material)
            accion, cambios = "crear", _cambios_de_fila(material, borra=False)
        else:
            material = previo
            accion = "actualizar"
            cambios = {
                c: {"antes": getattr(previo, c), "despues": campos[c]}
                for c in ("cloudinary_asset_id", "bytes")
            }
            for campo, valor in campos.items():
                setattr(previo, campo, valor)
        await session.flush()
        await _auditar(session, persona_id, accion, material.id, cambios)
        await session.commit()
    except SQLAlchemyError as e:
        await session.rollback()
        await _borrar_huerfano(subido["public_id"])
        restriccion, mensaje = _DUPLICADO[tipo]
        if _es_repetido(e, restriccion):
            raise MaterialDuplicado(mensaje) from e  # entró otro igual a la vez
        raise

    if anterior:
        await _borrar_huerfano(anterior)
    return MaterialSubido(
        id=material.id,
        seccion_id=seccion_id,
        semana=semana,
        tipo=tipo,
        titulo=titulo,
        formato=formato,
        bytes=subido["bytes"],
        publicado_en=publicado_en,
        url=archivos.url_firmada(subido["public_id"]),
    )


async def agregar_enlace(
    session: AsyncSession,
    *,
    persona_id: int,
    seccion_id: int,
    tipo: TipoEnlace,
    semana: int,
    titulo: str,
    url: str,
) -> EnlaceAgregado:
    """Guarda un enlace o una grabación en una semana, sin archivo, con su auditoría."""
    await seccion_del_docente(session, persona_id, seccion_id)
    titulo = _limpiar_titulo(titulo)
    url = url.strip()
    if len(url) > _URL_MAX or not _URL.fullmatch(url):
        raise ArchivoInvalido("Escribe una dirección que empiece con https://")
    mensaje = _DUPLICADO["archivo"][1]
    if await _titulo_repetido(session, seccion_id, semana, titulo):
        raise MaterialDuplicado(mensaje)
    material = Material(
        seccion_id=seccion_id,
        semana=semana,
        tipo=tipo,
        titulo=titulo,
        url=url,
        publicado_en=ahora(),
    )
    try:
        session.add(material)
        await session.flush()
        await _auditar(
            session,
            persona_id,
            "crear",
            material.id,
            _cambios_de_fila(material, borra=False),
        )
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        if _es_repetido(e, _DUPLICADO["archivo"][0]):
            raise MaterialDuplicado(mensaje) from e  # entró otro igual a la vez
        raise
    return EnlaceAgregado.model_validate(material, from_attributes=True)


async def renombrar_material(
    session: AsyncSession, *, persona_id: int, material_id: int, titulo: str
) -> MaterialRenombrado:
    """Cambia el título de un material; el sílabo no se renombra."""
    material = await _material_propio(session, persona_id, material_id)
    if material.tipo == "silabo":
        raise ArchivoInvalido("El sílabo no se renombra.")
    nuevo = _limpiar_titulo(titulo)
    mensaje = _DUPLICADO["archivo"][1]
    if material.semana is not None and await _titulo_repetido(
        session, material.seccion_id, material.semana, nuevo, excepto=material.id
    ):
        raise MaterialDuplicado(mensaje)
    antes, material.titulo = material.titulo, nuevo
    try:
        await session.flush()
        await _auditar(
            session,
            persona_id,
            "actualizar",
            material.id,
            {"titulo": {"antes": antes, "despues": nuevo}},
        )
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        if _es_repetido(e, _DUPLICADO["archivo"][0]):
            raise MaterialDuplicado(mensaje) from e  # entró otro igual a la vez
        raise
    return MaterialRenombrado(id=material.id, titulo=nuevo)


async def quitar_material(
    session: AsyncSession, *, persona_id: int, material_id: int
) -> None:
    """Borra la fila y deja su auditoría `eliminar`; si era un archivo, borra también el
    de Cloudinary.

    La BD va primero: una fila sin archivo es peor que un archivo sin fila.
    """
    material = await _material_propio(session, persona_id, material_id)
    if material.tipo == "silabo":
        raise ArchivoInvalido("El sílabo no se quita; reemplázalo.")
    await _auditar(
        session,
        persona_id,
        "eliminar",
        material.id,
        _cambios_de_fila(material, borra=True),
    )
    public_id = material.cloudinary_public_id
    await session.delete(material)
    await session.commit()
    if public_id:
        await _borrar_huerfano(public_id)


async def _borrar_huerfano(public_id: str) -> None:
    try:
        await archivos.borrar(public_id)
    except ErrorDeCloudinary:
        _log.exception("Quedó un archivo huérfano en Cloudinary: %s", public_id)


async def periodo_de_matricula(
    session: AsyncSession, periodo_id: int | None = None
) -> PeriodoMatricula | None:
    """El primer periodo que empieza después de `hoy()`, con su plazo de matrícula; con
    `periodo_id`, ese periodo (aunque ya haya empezado).

    Si ese periodo no tiene evento `matricula`, no hay periodo de matrícula (`None`).
    """
    consulta = select(Periodo.id, Periodo.codigo, Periodo.max_creditos)
    consulta = (
        consulta.where(Periodo.id == periodo_id)
        if periodo_id is not None
        else consulta.where(Periodo.inicio > hoy()).order_by(Periodo.inicio).limit(1)
    )
    periodo = (await session.execute(consulta)).first()
    if periodo is None:
        return None
    plazo = (
        await session.execute(
            select(EventoCalendario.inicio, EventoCalendario.fin).where(
                EventoCalendario.periodo_id == periodo.id,
                EventoCalendario.tipo == "matricula",
            )
        )
    ).first()
    if plazo is None:
        return None
    return PeriodoMatricula(
        id=periodo.id,
        codigo=periodo.codigo,
        max_creditos=periodo.max_creditos,
        plazo_inicio=plazo.inicio,
        plazo_fin=plazo.fin,
    )


async def periodo_actual(session: AsyncSession) -> PeriodoEnCurso | None:
    """El periodo con `inicio <= hoy() <= fin`, o `None` (vacaciones)."""
    periodo = (
        await session.execute(
            select(Periodo.id, Periodo.codigo).where(
                Periodo.inicio <= hoy(), hoy() <= Periodo.fin
            )
        )
    ).first()
    return PeriodoEnCurso(id=periodo.id, codigo=periodo.codigo) if periodo else None


async def periodo_de_ingreso(session: AsyncSession) -> PeriodoMatricula | None:
    """El periodo en que entra quien es nuevo: el que está en curso y, en vacaciones, el
    siguiente. Sin evento `matricula` en ese periodo, `None`."""
    actual = await periodo_actual(session)
    return await periodo_de_matricula(session, actual.id if actual else None)


async def periodo_por_codigo(
    session: AsyncSession, codigo: str
) -> PeriodoEnCurso | None:
    """El periodo con ese código (`2027A`), sea pasado, en curso o futuro; o `None`."""
    if "\x00" in codigo:  # Postgres rechaza el NUL: 500 en vez de 404
        return None
    periodo = (
        await session.execute(
            select(Periodo.id, Periodo.codigo).where(Periodo.codigo == codigo)
        )
    ).first()
    return PeriodoEnCurso(id=periodo.id, codigo=periodo.codigo) if periodo else None


async def periodos_por_id(
    session: AsyncSession, ids: list[int]
) -> list[PeriodoProgramado]:
    """Esos periodos con sus fechas, del más nuevo al más viejo."""
    periodos = await session.scalars(
        select(Periodo).where(Periodo.id.in_(ids)).order_by(Periodo.inicio.desc())
    )
    return [
        PeriodoProgramado(id=p.id, codigo=p.codigo, inicio=p.inicio, fin=p.fin)
        for p in periodos
    ]


async def secciones_por_id(
    session: AsyncSession, ids: list[int]
) -> list[SeccionDictada]:
    """Esas secciones con su docente y su enlace de clase, sin orden fijo."""
    secciones = await session.scalars(select(Seccion).where(Seccion.id.in_(ids)))
    return [
        SeccionDictada(
            id=s.id,
            curso_id=s.curso_id,
            codigo=s.codigo,
            docente_id=s.docente_id,
            enlace_clase=s.enlace_clase,
        )
        for s in secciones
    ]


async def clases_programadas(
    session: AsyncSession,
    seccion_ids: list[int],
    grupo_ids: list[int],
    dia: int | None = None,
) -> list[ClaseProgramada]:
    """Los horarios de esas secciones o grupos, por día y hora de inicio; con `dia`
    (1 = lunes), solo los de ese día."""
    consulta = (
        select(
            Seccion.curso_id,
            Seccion.codigo,
            Grupo.codigo,
            Horario.tipo,
            Horario.dia,
            Horario.hora_inicio,
            Horario.hora_fin,
            Horario.aula_id,
        )
        .outerjoin(Grupo, Grupo.id == Horario.grupo_id)
        .join(
            Seccion, Seccion.id == func.coalesce(Horario.seccion_id, Grupo.seccion_id)
        )
        .where(Horario.seccion_id.in_(seccion_ids) | Horario.grupo_id.in_(grupo_ids))
        .order_by(Horario.dia, Horario.hora_inicio, Horario.id)
    )
    if dia is not None:
        consulta = consulta.where(Horario.dia == dia)
    return [
        ClaseProgramada.model_validate(
            {
                "curso_id": curso_id,
                "seccion": seccion,
                "grupo": grupo,
                "tipo": tipo,
                "dia": dia_,
                "inicio": inicio,
                "fin": fin,
                "aula_id": aula_id,
            }
        )
        for curso_id, seccion, grupo, tipo, dia_, inicio, fin, aula_id in (
            await session.execute(consulta)
        )
    ]


async def periodos_entre(session: AsyncSession, desde_id: int, hasta_id: int) -> int:
    """Cuántos periodos van de `desde` (incluido) a `hasta` (sin incluir)."""

    def inicio(periodo_id: int):
        return select(Periodo.inicio).where(Periodo.id == periodo_id).scalar_subquery()

    return (
        await session.scalar(
            select(func.count()).where(
                Periodo.inicio >= inicio(desde_id), Periodo.inicio < inicio(hasta_id)
            )
        )
    ) or 0


async def secciones_de(
    session: AsyncSession, periodo_id: int, curso_ids: list[int]
) -> list[SeccionOfertada]:
    """Las secciones del periodo de esos cursos, por código, con sus grupos; cada una
    y cada grupo con sus propios bloques."""
    secciones = (
        await session.scalars(
            select(Seccion)
            .where(Seccion.periodo_id == periodo_id, Seccion.curso_id.in_(curso_ids))
            .order_by(Seccion.curso_id, Seccion.codigo)
        )
    ).all()
    ids = [s.id for s in secciones]
    grupos = (
        await session.scalars(
            select(Grupo).where(Grupo.seccion_id.in_(ids)).order_by(Grupo.codigo)
        )
    ).all()
    # Un horario es de la sección o de uno de sus grupos.
    horarios = await session.execute(
        select(
            Horario.seccion_id,
            Horario.grupo_id,
            Horario.tipo,
            Horario.dia,
            Horario.hora_inicio,
            Horario.hora_fin,
        )
        .where(
            Horario.seccion_id.in_(ids) | Horario.grupo_id.in_([g.id for g in grupos])
        )
        .order_by(Horario.dia, Horario.hora_inicio)
    )
    de_seccion: dict[int, list[Bloque]] = {i: [] for i in ids}
    de_grupo: dict[int, list[Bloque]] = {g.id: [] for g in grupos}
    for seccion_id, grupo_id, tipo, dia, inicio, fin in horarios:
        bloque = Bloque.model_validate(
            {"tipo": tipo, "dia": dia, "inicio": inicio, "fin": fin}
        )
        if grupo_id is not None:
            de_grupo[grupo_id].append(bloque)
        elif seccion_id is not None:
            de_seccion[seccion_id].append(bloque)
    return [
        SeccionOfertada(
            id=s.id,
            curso_id=s.curso_id,
            codigo=s.codigo,
            cupo=s.cupo,
            grupos=[
                GrupoOfertado(
                    id=g.id, codigo=g.codigo, cupo=g.cupo, bloques=de_grupo[g.id]
                )
                for g in grupos
                if g.seccion_id == s.id
            ],
            bloques=de_seccion[s.id],
        )
        for s in secciones
    ]


async def cursos_de_secciones(session: AsyncSession, ids: list[int]) -> set[int]:
    """Los `curso_id` de esas secciones."""
    return set(
        await session.scalars(
            select(Seccion.curso_id).where(Seccion.id.in_(ids)).distinct()
        )
    )


async def bloquear_secciones(session: AsyncSession, ids: list[int]) -> None:
    """Bloquea esas secciones (por `id`) hasta el fin de la transacción: quien cuenta
    sus cupos después de esto no se cruza con otro que también los cuenta."""
    await session.execute(
        select(Seccion.id)
        .where(Seccion.id.in_(ids))
        .order_by(Seccion.id)
        .with_for_update()
    )


def estado_clase(inicio: time, fin: time, hora: time) -> EstadoClase:
    """`terminada` si ya acabó; `ahora` si empezó y no acabó; si no, `pendiente`."""
    if fin <= hora:
        return "terminada"
    return "ahora" if inicio <= hora else "pendiente"


async def secciones_del_docente(
    session: AsyncSession, persona_id: int, periodo_id: int
) -> list[SeccionDictada]:
    """Las secciones que dicta ese docente en el periodo, sin orden fijo."""
    ids = await session.scalars(
        select(Seccion.id).where(
            Seccion.docente_id == persona_id, Seccion.periodo_id == periodo_id
        )
    )
    return await secciones_por_id(session, list(ids))


async def grupos_de_secciones(session: AsyncSession, ids: list[int]) -> list[int]:
    """Los `id` de los grupos de esas secciones."""
    return list(
        await session.scalars(select(Grupo.id).where(Grupo.seccion_id.in_(ids)))
    )


async def calendario_del_periodo(
    session: AsyncSession, periodo_id: int
) -> list[EventoDeCalendario]:
    """Los eventos del periodo por fecha de inicio, con su estado según `hoy()`."""
    fecha = hoy()
    eventos = await session.scalars(
        select(EventoCalendario)
        .where(EventoCalendario.periodo_id == periodo_id)
        .order_by(EventoCalendario.inicio, EventoCalendario.id)
    )
    return [
        EventoDeCalendario(
            nombre=e.nombre,
            inicio=e.inicio,
            fin=e.fin,
            estado="pasado"
            if e.fin < fecha
            else "en_curso"
            if e.inicio <= fecha
            else "proximo",
        )
        for e in eventos
    ]


async def inicio_docente(session: AsyncSession, persona_id: int) -> InicioDocente:
    """La portada del docente: sus secciones del periodo en curso, sus clases de hoy y
    el calendario. Solo lee: no escribe nada."""
    fecha, hora = hoy(), ahora().time()
    actual = await periodo_actual(session)
    if actual is None:
        return InicioDocente(
            fecha=fecha, hora=hora, periodo=None, secciones=[], clases=[], calendario=[]
        )
    dictadas = await secciones_del_docente(session, persona_id, actual.id)
    ids = [s.id for s in dictadas]
    horarios = await clases_programadas(
        session, ids, await grupos_de_secciones(session, ids)
    )
    cursos = await planes_estudio.nombres_de_cursos(
        session, [c.curso_id for c in horarios] + [s.curso_id for s in dictadas]
    )
    aulas = await estructura_academica.nombres_de_aulas(
        session, [c.aula_id for c in horarios]
    )
    codigos = await planes_estudio.codigos_de_cursos(
        session, [s.curso_id for s in dictadas]
    )
    bloques: dict[tuple[int, str], list[BloqueDelDocente]] = {}
    for c in horarios:
        bloques.setdefault((c.curso_id, c.seccion), []).append(
            BloqueDelDocente(
                tipo=c.tipo,
                dia=c.dia,
                inicio=c.inicio,
                fin=c.fin,
                aula=aulas[c.aula_id],
                grupo=c.grupo,
            )
        )
    secciones = [
        SeccionDelDocente(
            id=s.id,
            curso_codigo=codigos[s.curso_id],
            curso_nombre=cursos[s.curso_id],
            seccion=s.codigo,
            enlace_clase=s.enlace_clase,
            bloques=bloques.get((s.curso_id, s.codigo), []),
        )
        for s in dictadas
    ]
    secciones.sort(key=lambda s: (s.curso_nombre, s.seccion))
    return InicioDocente(
        fecha=fecha,
        hora=hora,
        periodo=actual.codigo,
        secciones=secciones,
        clases=[
            ClaseDeHoy(
                curso=cursos[c.curso_id],
                tipo=c.tipo,
                inicio=c.inicio,
                fin=c.fin,
                aula=aulas[c.aula_id],
                seccion=c.seccion,
                grupo=c.grupo,
                estado=estado_clase(c.inicio, c.fin, hora),
            )
            for c in horarios
            if c.dia == fecha.isoweekday()
        ],
        calendario=await calendario_del_periodo(session, actual.id),
    )


async def temas_de_secciones(
    session: AsyncSession, ids: list[int]
) -> dict[int, dict[int, str]]:
    """El tema de cada semana de esas secciones: `{seccion_id: {semana: tema}}`."""
    temas: dict[int, dict[int, str]] = {}
    filas = await session.execute(
        select(TemaSemana.seccion_id, TemaSemana.semana, TemaSemana.tema).where(
            TemaSemana.seccion_id.in_(ids)
        )
    )
    for seccion_id, semana, tema in filas:
        temas.setdefault(seccion_id, {})[semana] = tema
    return temas


async def material_de_secciones(
    session: AsyncSession, ids: list[int]
) -> list[MaterialDeSeccion]:
    """El material de esas secciones (sílabo incluido), por semana y fecha, con URL."""
    materiales = await session.scalars(
        select(Material)
        .where(Material.seccion_id.in_(ids))
        .order_by(Material.semana, Material.publicado_en, Material.id)
    )
    return [
        MaterialDeSeccion.model_validate(
            {
                "id": m.id,
                "seccion_id": m.seccion_id,
                "semana": m.semana,
                "tipo": m.tipo,
                "titulo": m.titulo,
                "formato": m.formato,
                "bytes": m.bytes,
                "publicado_en": m.publicado_en,
                "url": m.url
                if m.url is not None
                else archivos.url_firmada(m.cloudinary_public_id or ""),
            }
        )
        for m in materiales
    ]


async def seccion_del_docente(
    session: AsyncSession, persona_id: int, seccion_id: int
) -> SeccionPropia:
    """La sección, si es de ese docente (de cualquier periodo); si no existe o es
    ajena, `SinPermiso` sin decir cuál."""
    seccion = await session.get(Seccion, seccion_id)
    if seccion is None or seccion.docente_id != persona_id:
        raise SinPermiso
    return SeccionPropia(
        id=seccion.id,
        curso_id=seccion.curso_id,
        codigo=seccion.codigo,
        docente_id=seccion.docente_id,
        enlace_clase=seccion.enlace_clase,
        periodo_id=seccion.periodo_id,
    )


async def dias_de_secciones(
    session: AsyncSession, ids: list[int]
) -> dict[int, list[int]]:
    """Los días con clase de cada sección (1 = lunes), sin repetir y en orden; cuentan
    los horarios de la sección y los de sus grupos."""
    filas = await session.execute(
        select(func.coalesce(Horario.seccion_id, Grupo.seccion_id), Horario.dia)
        .outerjoin(Grupo, Grupo.id == Horario.grupo_id)
        .where(
            func.coalesce(Horario.seccion_id, Grupo.seccion_id).in_(ids),
        )
        .distinct()
        .order_by(Horario.dia)
    )
    dias: dict[int, list[int]] = {i: [] for i in ids}
    for seccion_id, dia in filas:
        dias[seccion_id].append(dia)
    return dias


async def bloques_por_seccion(
    session: AsyncSession, seccion_id: int
) -> BloquesDeSeccion:
    """Cuántos horarios tiene la sección y cada grupo suyo (los grupos sin horario
    cuentan 0)."""
    grupos = {
        i: 0
        for i in await session.scalars(
            select(Grupo.id).where(Grupo.seccion_id == seccion_id)
        )
    }
    de_seccion = 0
    filas = await session.execute(
        select(Horario.seccion_id, Horario.grupo_id).where(
            (Horario.seccion_id == seccion_id) | Horario.grupo_id.in_(list(grupos))
        )
    )
    for propia, grupo_id in filas:
        if propia is not None:
            de_seccion += 1
        elif grupo_id is not None:
            grupos[grupo_id] += 1
    return BloquesDeSeccion(seccion=de_seccion, grupos=grupos)


async def fechas_limite(session: AsyncSession, periodo_id: int) -> dict[int, date]:
    """El último día de cada unidad del periodo (`fin_unidad`): `{unidad: fecha}`."""
    filas = await session.execute(
        select(EventoCalendario.unidad_numero, EventoCalendario.fin).where(
            EventoCalendario.periodo_id == periodo_id,
            EventoCalendario.tipo == "fin_unidad",
        )
    )
    return {unidad: fin for unidad, fin in filas if unidad is not None}


async def secciones_con_unidad_vencida(
    session: AsyncSession, unidad: int, seccion_id: int | None = None
) -> list[tuple[int, date]]:
    """`(sección, fecha límite)` de las secciones cuyo `fin_unidad` de esa unidad ya
    venció; con `seccion_id`, solo esa."""
    consulta = (
        select(Seccion.id, EventoCalendario.fin)
        .join(EventoCalendario, EventoCalendario.periodo_id == Seccion.periodo_id)
        .where(
            EventoCalendario.tipo == "fin_unidad",
            EventoCalendario.unidad_numero == unidad,
            EventoCalendario.fin < hoy(),
        )
    )
    if seccion_id is not None:
        consulta = consulta.where(Seccion.id == seccion_id)
    return [(i, fin) for i, fin in await session.execute(consulta)]


async def _bloques(
    session: AsyncSession, seccion_id: int, *filtros: ColumnElement[bool]
) -> list[HorarioDeSeccion]:
    """Los bloques de la sección y de sus grupos que cumplen los `filtros`, con aula y
    código de grupo, por día y hora de inicio."""
    filas = (
        await session.execute(
            select(Horario, Grupo.codigo)
            .outerjoin(Grupo, Grupo.id == Horario.grupo_id)
            .where(
                func.coalesce(Horario.seccion_id, Grupo.seccion_id) == seccion_id,
                *filtros,
            )
            .order_by(Horario.dia, Horario.hora_inicio, Horario.id)
        )
    ).all()
    aulas = await estructura_academica.nombres_de_aulas(
        session, [h.aula_id for h, _ in filas]
    )
    return [
        HorarioDeSeccion.model_validate(
            {
                "id": h.id,
                "grupo_id": h.grupo_id,
                "grupo": grupo,
                "tipo": h.tipo,
                "dia": h.dia,
                "inicio": h.hora_inicio,
                "fin": h.hora_fin,
                "aula": aulas[h.aula_id],
            }
        )
        for h, grupo in filas
    ]


async def horarios_de_seccion(
    session: AsyncSession, persona_id: int, seccion_id: int
) -> HorariosDeSeccion:
    """El periodo y los bloques de una sección suya (los de la sección y los de sus
    grupos, con aula y código de grupo), por día y hora de inicio. `SinPermiso` si no
    existe o es ajena."""
    seccion = await seccion_del_docente(session, persona_id, seccion_id)
    (periodo,) = await periodos_por_id(session, [seccion.periodo_id])
    return HorariosDeSeccion(
        periodo=periodo, horarios=await _bloques(session, seccion_id)
    )


async def bloques_del_alumno(
    session: AsyncSession, seccion_id: int, grupo_id: int | None
) -> list[HorarioDeSeccion]:
    """Los bloques que ve un alumno: los de la sección y los de su grupo (no los de
    otros), por día y hora de inicio."""
    suyo = Horario.grupo_id.is_(None)
    if grupo_id is not None:
        suyo = suyo | (Horario.grupo_id == grupo_id)
    return await _bloques(session, seccion_id, suyo)
