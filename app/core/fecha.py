from datetime import date, datetime, timedelta, timezone

from app.core.config import settings

# Lima no tiene horario de verano: un desfase fijo basta.
LIMA = timezone(timedelta(hours=-5))


def hoy() -> date:
    """El «hoy» de la aplicación: `FECHA_DEMO` si está fijada, si no, la fecha de Lima.

    Todo servicio o pantalla lee «hoy» solo con esta función.
    """
    return settings.fecha_demo or datetime.now(LIMA).date()


def ahora() -> datetime:
    """El día de `hoy()` con la hora de Lima (con `FECHA_DEMO`, el de la demo)."""
    return datetime.combine(hoy(), datetime.now(LIMA).time(), LIMA)
