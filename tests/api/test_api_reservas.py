"""Pruebas a nivel HTTP, sin navegador.

La UI solo ofrece horas validas, pero un cliente puede enviar cualquier cosa por
POST. Estas pruebas comprueban que el SERVIDOR aplica las mismas reglas por su
cuenta (no confia en el frontend), ademas de la API de disponibilidad.
"""

from datetime import date, timedelta

import pytest
from support.datos import asignador, dia_habil, proximo_fin_de_semana
from support.http import ClienteSUT, mensajes

OK = "Cita reservada correctamente."


@pytest.fixture
def cliente(base_url, paciente) -> ClienteSUT:
    c = ClienteSUT(base_url)
    r = c.login(paciente["email"], paciente["password"])
    assert r.url.endswith("/dashboard"), mensajes(r.text)
    return c


@pytest.fixture
def juan(medicos) -> int:
    return medicos["Dr. Juan Perez"]


# ------------------------------------------------------------ disponibilidad
@pytest.mark.modulo("disponibilidad")
@pytest.mark.tecnica("flujo")
def test_disponibilidad_devuelve_16_bloques_con_almuerzo(cliente, juan):
    r = cliente.disponibilidad(juan, dia_habil(40).isoformat())

    assert r.status_code == 200
    slots = r.json()["slots"]
    assert len(slots) == 16
    assert {s["status"] for s in slots} <= {"Libre", "Ocupada", "Almuerzo"}
    assert [s["time"] for s in slots if s["status"] == "Almuerzo"] == ["12:30", "13:00"]


@pytest.mark.modulo("disponibilidad")
@pytest.mark.tecnica("seguridad")
def test_disponibilidad_exige_sesion(base_url, juan):
    r = ClienteSUT(base_url).disponibilidad(juan, dia_habil(40).isoformat())

    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")


@pytest.mark.modulo("disponibilidad")
@pytest.mark.tecnica("particiones")
@pytest.mark.parametrize(
    ("medico", "fecha", "error"),
    [
        ("999", "VALIDA", "El médico seleccionado no existe."),
        ("abc", "VALIDA", "Debe seleccionar un médico válido."),
        ("JUAN", "2027-13-40", "La fecha debe tener formato YYYY-MM-DD."),
        ("JUAN", "FINDE", "La fecha debe ser un día hábil (lunes a viernes)."),
        ("JUAN", "AYER", "La fecha debe ser al menos un día después de hoy."),
    ],
)
def test_disponibilidad_rechaza_entradas_invalidas(cliente, juan, medico, fecha, error):
    medico = juan if medico == "JUAN" else medico
    fecha = {
        "VALIDA": dia_habil(40).isoformat(),
        "FINDE": proximo_fin_de_semana().isoformat(),
        "AYER": (date.today() - timedelta(days=1)).isoformat(),
    }.get(fecha, fecha)

    r = cliente.disponibilidad(medico, fecha)

    assert r.status_code == 400
    assert r.json() == {"error": error}


# --------------------------------------------- reglas de negocio en servidor
@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("valores_limite")
@pytest.mark.parametrize(
    ("hora", "error"),
    [
        ("08:30", "El médico no atiende a esa hora."),  # antes del inicio (09:00)
        ("09:00", None),  # primer bloque
        ("16:30", None),  # ultimo bloque: termina justo a las 17:00
        ("17:00", "El médico no atiende a esa hora."),  # terminaria 17:30
        ("12:00", None),  # termina justo cuando empieza el almuerzo
        ("12:30", "El médico no atiende durante el almuerzo."),
        ("13:00", "El médico no atiende durante el almuerzo."),
        ("13:30", None),  # primer bloque tras el almuerzo
    ],
)
def test_limites_del_horario_en_servidor(cliente, juan, hora, error):
    fecha = asignador.dia_exclusivo()  # dia propio: el horario seguro esta libre

    resultado = cliente.reservar(juan, fecha, hora)

    assert resultado == [error or OK]


@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("particiones")
@pytest.mark.parametrize(
    ("hora", "error"),
    [
        ("09:15", "La hora debe ser cada 30 minutos (ej. 09:00, 09:30)."),
        ("9am", "La hora debe tener formato HH:MM."),
        ("25:00", "La hora debe tener formato HH:MM."),
        ("", "La hora debe tener formato HH:MM."),
    ],
)
def test_hora_invalida_enviada_sin_la_ui(cliente, juan, hora, error):
    fecha = asignador.dia_exclusivo()

    assert cliente.reservar(juan, fecha, hora) == [error]


@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("valores_limite")
@pytest.mark.parametrize(
    ("dias", "error"),
    [
        (0, "La fecha debe ser al menos un día después de hoy."),
        (121, "La cita no puede exceder los 120 días."),
    ],
    ids=["hoy", "dia_121"],
)
def test_limites_de_fecha_en_servidor(cliente, juan, dias, error):
    fecha = (date.today() + timedelta(days=dias)).isoformat()

    assert cliente.reservar(juan, fecha, "10:30") == [error]


@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("valores_limite")
def test_dia_120_es_el_ultimo_permitido(cliente, juan):
    """Limite superior valido. Si el dia 120 cae en fin de semana se usa el habil anterior."""
    d = date.today() + timedelta(days=120)
    while d.weekday() >= 5:
        d -= timedelta(days=1)

    assert cliente.reservar(juan, d.isoformat(), "16:00") == [OK]


@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("error_guessing")
def test_doble_reserva_del_mismo_horario_es_rechazada(cliente, juan, sut, base_url):
    from support.datos import crear_paciente

    fecha, hora = asignador.siguiente()
    assert cliente.reservar(juan, fecha, hora) == [OK]

    otro = crear_paciente(sut[0])
    segundo = ClienteSUT(base_url)
    segundo.login(otro["email"], otro["password"])

    assert segundo.reservar(juan, fecha, hora) == ["Ya existe una cita en ese horario."]


@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("seguridad")
def test_post_sin_token_csrf_es_rechazado(cliente, juan):
    fecha, hora = asignador.siguiente()

    r = cliente.post_form(
        "/reserve", {"medico_id": juan, "fecha": fecha, "hora": hora}, csrf_de=None
    )

    assert r.status_code == 400


@pytest.mark.modulo("cancelacion")
@pytest.mark.tecnica("seguridad")
def test_no_se_puede_cancelar_la_cita_de_otro_paciente(cliente, sut):
    """IDOR: adivinar el id de una cita ajena no debe permitir cancelarla."""
    from models import Cita, db

    with sut[0].app_context():
        ajena = Cita.query.filter(Cita.estado == "programada").first()
        id_ajena = ajena.id

    r = cliente.post_form(f"/cancel/{id_ajena}", {}, csrf_de="/dashboard")

    assert mensajes(r.text) == ["La cita no existe o ya fue cancelada."]
    with sut[0].app_context():
        assert db.session.get(Cita, id_ajena).estado == "programada"
