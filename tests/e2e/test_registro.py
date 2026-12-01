"""Registro de pacientes: valores limite y particiones de cada campo del formulario.

Cada caso cambia UN solo campo respecto de un registro valido, asi un fallo
apunta directamente a la regla que se rompio.
"""

import itertools

import pytest
from pages.auth_pages import LoginPage, RegisterPage

pytestmark = pytest.mark.modulo("registro")

_n = itertools.count(1)


def datos_validos(**cambios) -> dict:
    datos = {
        "nombre": "Lucia Quispe",
        "email": f"registro{next(_n)}.qa@example.com",
        "edad": "30",
        "telefono": "912345678",
        "password": "Pass123!",
        "confirm_password": "Pass123!",
    }
    datos.update(cambios)
    if "password" in cambios and "confirm_password" not in cambios:
        datos["confirm_password"] = cambios["password"]
    return datos


def registrar(navegador, base_url, **cambios):
    pagina = RegisterPage(navegador, base_url).abrir()
    datos = datos_validos(**cambios)
    pagina.registrar(**datos)
    return pagina, datos


@pytest.mark.tecnica("flujo")
def test_registro_valido_permite_iniciar_sesion(navegador, base_url):
    pagina, datos = registrar(navegador, base_url)

    assert pagina.ruta_actual == "/login"
    assert "Registro exitoso. Ahora puede iniciar sesión." in pagina.mensajes()

    login = LoginPage(navegador, base_url)
    login.login(datos["email"], datos["password"])
    assert login.ruta_actual == "/dashboard"


# ----------------------------------------------------------- valores limite
EDAD_ERROR = "La edad debe estar entre 18 y 100."
NOMBRE_ERROR = "El nombre debe tener entre 2 y 50 caracteres."
PASS_CORTA = "La contraseña debe tener al menos 8 caracteres."
PASS_LARGA = "La contraseña no puede exceder 64 caracteres."


@pytest.mark.tecnica("valores_limite")
@pytest.mark.parametrize(
    ("campo", "valor", "error"),
    [
        ("edad", "17", EDAD_ERROR),
        ("edad", "18", None),
        ("edad", "100", None),
        ("edad", "101", EDAD_ERROR),
        ("nombre", "A", NOMBRE_ERROR),
        ("nombre", "Al", None),
        ("nombre", "A" * 50, None),
        ("nombre", "A" * 51, NOMBRE_ERROR),
        ("password", "Pa1!abc", PASS_CORTA),  # 7
        ("password", "Pa1!abcd", None),  # 8
        ("password", "Pa1!" + "a" * 60, None),  # 64
        ("password", "Pa1!" + "a" * 61, PASS_LARGA),  # 65
    ],
    ids=lambda v: v if isinstance(v, str) and len(v) < 12 else None,
)
def test_limites_de_campos(navegador, base_url, campo, valor, error):
    pagina, _ = registrar(navegador, base_url, **{campo: valor})

    if error is None:
        assert pagina.ruta_actual == "/login", pagina.mensajes()
    else:
        assert pagina.ruta_actual == "/register"
        assert pagina.mensajes() == [error]


# --------------------------------------------------------------- particiones
SIN_ESPECIAL = "La contraseña debe incluir al menos un carácter especial: !@#$%^&*."


@pytest.mark.tecnica("particiones")
@pytest.mark.parametrize(
    ("campo", "valor", "error"),
    [
        ("edad", "treinta", "La edad debe ser un número entero."),
        ("edad", "30.5", "La edad debe ser un número entero."),
        ("telefono", "812345678", "El teléfono debe tener 9 dígitos y empezar con 9."),
        ("telefono", "91234567", "El teléfono debe tener 9 dígitos y empezar con 9."),
        ("telefono", "+51912345678", "El teléfono debe tener 9 dígitos y empezar con 9."),
        ("nombre", "Lucia 2", "El nombre solo puede contener letras y espacios."),
        ("email", "lucia@", "El email no tiene un formato válido."),
        ("password", "pass123!", "La contraseña debe incluir al menos una mayúscula."),
        ("password", "PASS123!", "La contraseña debe incluir al menos una minúscula."),
        ("password", "Password!", "La contraseña debe incluir al menos un dígito."),
        ("password", "Password1", SIN_ESPECIAL),
    ],
)  # fmt: skip
def test_particiones_invalidas_muestran_su_mensaje(navegador, base_url, campo, valor, error):
    pagina, _ = registrar(navegador, base_url, **{campo: valor})

    assert pagina.ruta_actual == "/register"
    assert pagina.mensajes() == [error]


@pytest.mark.tecnica("particiones")
def test_confirmacion_distinta_es_rechazada(navegador, base_url):
    pagina, _ = registrar(navegador, base_url, confirm_password="Pass123?")

    assert pagina.mensajes() == ["La confirmación de contraseña no coincide."]


@pytest.mark.tecnica("error_guessing")
def test_email_duplicado_aunque_cambien_mayusculas(navegador, base_url):
    _, datos = registrar(navegador, base_url)

    pagina, _ = registrar(navegador, base_url, email=datos["email"].upper())

    assert pagina.ruta_actual == "/register"
    assert pagina.mensajes() == ["El email ya está registrado."]


@pytest.mark.tecnica("error_guessing")
def test_formulario_conserva_datos_tras_un_error(navegador, base_url):
    """Usabilidad: si falla una validacion no se pierde lo ya escrito (salvo claves)."""
    pagina, datos = registrar(navegador, base_url, edad="17")

    campo_nombre = navegador.find_element("name", "nombre")
    assert campo_nombre.get_attribute("value") == datos["nombre"]
    assert navegador.find_element("name", "password").get_attribute("value") == ""
