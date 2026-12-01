"""Autenticacion: inicio y cierre de sesion, bloqueo por intentos fallidos y rutas protegidas."""

import pytest
from pages.auth_pages import LoginPage
from pages.dashboard_page import DashboardPage

pytestmark = pytest.mark.modulo("auth")

ERROR_CREDENCIALES = "Email o contraseña incorrectos."


@pytest.mark.tecnica("particiones")
def test_login_valido_lleva_al_panel(navegador, base_url, paciente):
    login = LoginPage(navegador, base_url).abrir()
    login.login(paciente["email"], paciente["password"])

    assert login.ruta_actual == "/dashboard"
    assert "Inicio de sesión exitoso." in login.mensajes()
    assert login.saludo() == f"Hola, {paciente['nombre']}"


@pytest.mark.tecnica("particiones")
def test_login_normaliza_mayusculas_y_espacios_del_email(navegador, base_url, paciente):
    login = LoginPage(navegador, base_url).abrir()
    login.login(f"  {paciente['email'].upper()}  ", paciente["password"])

    assert login.ruta_actual == "/dashboard"


@pytest.mark.tecnica("particiones")
@pytest.mark.parametrize(
    "caso",
    ["password_incorrecta", "email_no_registrado"],
)
def test_login_invalido_muestra_mensaje_generico(navegador, base_url, paciente, caso):
    """Ambos casos deben dar el MISMO mensaje: no revelar que emails existen."""
    email = paciente["email"] if caso == "password_incorrecta" else "nadie.qa@example.com"
    login = LoginPage(navegador, base_url).abrir()
    login.login(email, "Incorrecta1!")

    assert login.ruta_actual == "/login"
    assert login.mensajes() == [ERROR_CREDENCIALES]


@pytest.mark.tecnica("transicion_estados")
def test_tercer_intento_fallido_bloquea_incluso_con_password_correcta(
    navegador, base_url, paciente
):
    """Estados: 0 fallos -> 1 -> 2 -> 3 (bloqueado). Bloqueado, ni la clave correcta entra."""
    login = LoginPage(navegador, base_url).abrir()
    for _ in range(2):
        login.login(paciente["email"], "Incorrecta1!")
        assert login.mensajes() == [ERROR_CREDENCIALES]

    login.login(paciente["email"], "Incorrecta1!")  # tercer fallo -> bloqueo
    login.login(paciente["email"], paciente["password"])

    assert login.ruta_actual == "/login"
    assert login.mensajes() == ["Demasiados intentos. Espere 5 minutos."]


@pytest.mark.tecnica("valores_limite")
def test_dos_intentos_fallidos_aun_permiten_entrar(navegador, base_url, paciente):
    """Limite inferior del bloqueo: con 2 fallos (umbral - 1) todavia se puede ingresar."""
    login = LoginPage(navegador, base_url).abrir()
    for _ in range(2):
        login.login(paciente["email"], "Incorrecta1!")

    login.login(paciente["email"], paciente["password"])

    assert login.ruta_actual == "/dashboard"


@pytest.mark.tecnica("seguridad")
def test_panel_sin_sesion_redirige_al_login(navegador, base_url):
    panel = DashboardPage(navegador, base_url).abrir()

    assert panel.ruta_actual == "/login"
    assert "Debe iniciar sesión para continuar." in panel.mensajes()


@pytest.mark.tecnica("flujo")
def test_cerrar_sesion_impide_volver_al_panel(navegador, base_url, paciente):
    login = LoginPage(navegador, base_url).abrir()
    login.login(paciente["email"], paciente["password"])
    login.cerrar_sesion()

    assert "Sesión cerrada." in login.mensajes()
    panel = DashboardPage(navegador, base_url).abrir()
    assert panel.ruta_actual == "/login"


@pytest.mark.tecnica("flujo")
def test_mostrar_password_alterna_el_tipo_del_campo(navegador, base_url):
    login = LoginPage(navegador, base_url).abrir()
    assert login.tipo_campo_password() == "password"

    login.alternar_mostrar_password()
    assert login.tipo_campo_password() == "text"

    login.alternar_mostrar_password()
    assert login.tipo_campo_password() == "password"
