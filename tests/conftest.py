"""Infraestructura comun de las pruebas.

- Levanta MediResist (el SUT) en un hilo con una base SQLite temporal: cada ejecucion
  parte de datos limpios y no depende de nada instalado aparte.
- Entrega un navegador Chrome (headless por defecto; HEADLESS=0 para verlo).
- Guarda en el JUnit XML el modulo, la tecnica y el tipo de cada caso, que luego
  usa el cargador de metricas (qa-insights cargar).
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest
from selenium import webdriver
from werkzeug.serving import make_server

RAIZ = Path(__file__).resolve().parent.parent
CAPTURAS = RAIZ / "reports" / "capturas"


# --------------------------------------------------------------------------- SUT
@pytest.fixture(scope="session")
def sut(tmp_path_factory):
    """Arranca MediResist y devuelve (app, base_url)."""
    import app as sut_app  # viene de sut/mediresist (pythonpath en pyproject)

    db_path = tmp_path_factory.mktemp("sut") / "mediresist.db"
    flask_app = sut_app.create_app(
        {
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path.as_posix()}",
            "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"check_same_thread": False}},
            "SECRET_KEY": "qa-insights",
            "SEED_DEMO_DATA": True,
        }
    )
    server = make_server("127.0.0.1", 0, flask_app, threaded=True)
    hilo = threading.Thread(target=server.serve_forever, daemon=True)
    hilo.start()
    yield flask_app, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="session")
def base_url(sut):
    return sut[1]


@pytest.fixture(autouse=True)
def reiniciar_bloqueo_login():
    """El SUT bloquea 5 min tras 3 logins fallidos desde la misma IP.

    Todas las pruebas salen de 127.0.0.1, asi que se limpia ese estado antes de cada
    caso (equivale a reiniciar el entorno) para que una prueba no contamine a otra.
    """
    import app as sut_app

    sut_app.FAILED_LOGINS.clear()
    yield


# ----------------------------------------------------------------------- datos
@pytest.fixture
def paciente(sut):
    """Crea un paciente nuevo (unico por prueba) directamente en la BD del SUT."""
    from support.datos import crear_paciente

    return crear_paciente(sut[0])


@pytest.fixture(scope="session")
def medicos(sut):
    """{nombre: id} de los medicos precargados."""
    from models import Medico

    with sut[0].app_context():
        return {m.nombre: m.id for m in Medico.query.all()}


# -------------------------------------------------------------------- navegador
@pytest.fixture(scope="session")
def _driver():
    opciones = webdriver.ChromeOptions()
    if os.environ.get("HEADLESS", "1") != "0":
        opciones.add_argument("--headless=new")
    opciones.add_argument(f"--window-size={os.environ.get('VENTANA', '1366,900')}")
    opciones.add_argument("--lang=es-PE")
    driver = webdriver.Chrome(options=opciones)  # Selenium Manager resuelve el driver
    yield driver
    driver.quit()


@pytest.fixture
def navegador(_driver, base_url, request):
    """Navegador limpio para cada prueba (sin cookies ni sesion previa)."""
    _driver.get(base_url + "/login")
    _driver.delete_all_cookies()
    yield _driver
    informe = getattr(request.node, "informe_call", None)
    if informe is not None and informe.failed:
        CAPTURAS.mkdir(parents=True, exist_ok=True)
        nombre = request.node.nodeid.replace("/", "_").replace("::", "__")
        for c in '[]<>:"|?*':
            nombre = nombre.replace(c, "_")
        _driver.save_screenshot(str(CAPTURAS / f"{nombre}.png"))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    informe = yield
    if informe.when == "call":
        item.informe_call = informe
    return informe


# ------------------------------------------------------------------- metadatos
@pytest.fixture(autouse=True)
def _metadatos(request, record_property):
    """Escribe modulo, tecnica y tipo en el JUnit XML para el analisis posterior."""
    for nombre in ("modulo", "tecnica"):
        marca = request.node.get_closest_marker(nombre)
        record_property(nombre, marca.args[0] if marca else "sin_clasificar")
    ruta = Path(str(request.node.path)).as_posix()
    tipo = next((t for t in ("e2e", "api", "unit") if f"/{t}/" in ruta), "otro")
    record_property("tipo", tipo)
