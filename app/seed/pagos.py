"""Conceptos, la deuda 2027A de cada estudiante y los pagos (RF-35)."""

from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA
from app.modules.pagos.models import ConceptoPago, Deuda, Pago
from app.seed import datos
from app.seed.estructura import Estructura
from app.seed.personas import Personas


def _pago(deuda: Deuda, fecha: date, recibo: str) -> Pago:
    return Pago(
        deuda_id=deuda.id,
        estado="succeeded",
        monto_centimos=deuda.monto_centimos,
        moneda=deuda.moneda,
        recibo=recibo,
        pagado_en=datetime.combine(fecha, datos.HORA_REFERENCIA, LIMA),
    )


async def cargar(session: AsyncSession, est: Estructura, per: Personas) -> None:
    conceptos = {
        nombre: ConceptoPago(nombre=nombre, monto_centimos=monto, moneda=datos.MONEDA)
        for nombre, monto in datos.CONCEPTOS
    }
    session.add_all(conceptos.values())
    await session.flush()

    def deuda(
        persona_id: int,
        concepto: str,
        periodo: str | None,
        codigo_pago: str,
        emitida_el: date,
        vence_el: date,
    ) -> Deuda:
        return Deuda(
            persona_id=persona_id,
            concepto_id=conceptos[concepto].id,
            periodo_id=est.periodos[periodo].id if periodo else None,
            codigo_pago=codigo_pago,
            monto_centimos=conceptos[concepto].monto_centimos,
            moneda=datos.MONEDA,
            emitida_el=emitida_el,
            vence_el=vence_el,
        )

    matriculas = [
        deuda(
            a.persona_id,
            datos.MATRICULA,
            "2027A",
            f"{a.codigo}-27A-0001",
            datos.EMISION_2027A,
            datos.VENCE_2027A,
        )
        for a in per.alumnos
    ]
    alejandra = next(a for a in per.alumnos if a.codigo == datos.ALEJANDRA)
    antiguos = [
        (
            deuda(
                alejandra.persona_id,
                concepto,
                periodo,
                f"{alejandra.codigo}-{fecha:%y}-{n:04d}",
                fecha,
                fecha,
            ),
            fecha,
            recibo,
        )
        for n, (fecha, concepto, periodo, recibo) in enumerate(datos.PAGOS_ALEJANDRA, 2)
    ]
    session.add_all([*matriculas, *(d for d, _, _ in antiguos)])
    await session.flush()

    # Deben 2027A uno de cada diez y Alejandra; los demás la pagaron.
    session.add_all(
        _pago(d, datos.PAGO_2027A, f"R-0045-{131_000 + i}")
        for i, (a, d) in enumerate(zip(per.alumnos, matriculas, strict=True))
        if i % datos.DEUDA_CADA != 3 and a.codigo != datos.ALEJANDRA
    )
    session.add_all(_pago(d, fecha, recibo) for d, fecha, recibo in antiguos)
    await session.flush()
