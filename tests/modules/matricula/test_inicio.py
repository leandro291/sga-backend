from datetime import time

import pytest

from app.modules.matricula.service import _estado_clase


@pytest.mark.parametrize(
    ("hora", "estado"),
    [
        (time(9, 39), "pendiente"),  # antes del inicio
        (time(9, 40), "ahora"),  # inicio == hora
        (time(12, 59), "ahora"),
        (time(13, 0), "terminada"),  # fin == hora
    ],
)
def test_estado_clase_en_los_limites(hora: time, estado: str):
    assert _estado_clase(time(9, 40), time(13, 0), hora) == estado
