import cloudinary
import pytest

from app.core.archivos import _configurar
from app.core.config import Settings, settings


@pytest.fixture
def credenciales(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "cloudinary_cloud_name", "demo")
    monkeypatch.setattr(settings, "cloudinary_api_key", "123")
    monkeypatch.setattr(settings, "cloudinary_api_secret", "secreto")


def test_settings_lee_las_tres_variables(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "demo")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "123")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "secreto")
    leidas = Settings(_env_file=None, database_url="x")  # pyright: ignore[reportCallIssue]
    assert leidas.cloudinary_cloud_name == "demo"
    assert leidas.cloudinary_api_key == "123"
    assert leidas.cloudinary_api_secret == "secreto"


@pytest.mark.usefixtures("credenciales")
def test_sin_una_variable_falla_con_mensaje_claro(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "cloudinary_api_secret", None)
    with pytest.raises(RuntimeError, match="CLOUDINARY_API_SECRET"):
        _configurar()


@pytest.mark.usefixtures("credenciales")
def test_con_las_tres_configura_el_sdk():
    _configurar()
    assert cloudinary.config().cloud_name == "demo"
    assert cloudinary.config().api_key == "123"
