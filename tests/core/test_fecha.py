from datetime import date, datetime

import pytest

from app.core.config import Settings, settings
from app.core.fecha import LIMA, ahora, hoy


def test_fecha_demo_vacia_cuenta_como_ausente(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FECHA_DEMO", "")
    assert Settings(_env_file=None, database_url="x").fecha_demo is None  # pyright: ignore[reportCallIssue]
    monkeypatch.setenv("FECHA_DEMO", "2026-12-03")
    assert Settings(_env_file=None, database_url="x").fecha_demo == date(2026, 12, 3)  # pyright: ignore[reportCallIssue]


def test_hoy_usa_la_fecha_demo_y_si_falta_la_de_lima(monkeypatch: pytest.MonkeyPatch):
    assert hoy() == date(2026, 12, 3)  # la fija el conftest
    monkeypatch.setattr(settings, "fecha_demo", None)
    assert hoy() == datetime.now(LIMA).date()


def test_ahora_cae_en_hoy_y_tiene_zona():
    momento = ahora()
    assert momento.date() == hoy() == date(2026, 12, 3)
    assert momento.utcoffset() == LIMA.utcoffset(None)
    assert momento.microsecond == 0
