"""Reservas y cancelaciones desde la interfaz."""

from datetime import date, timedelta

import pytest
from pages.auth_pages import LoginPage
from pages.dashboard_page import DashboardPage
from support.datos import asignador, crear_paciente, dia_habil, proximo_fin_de_semana

JUAN = "Dr. Juan Perez"


@pytest.fixture
def panel(navegador, base_url, paciente):
    LoginPage(navegador, base_url).abrir().login(paciente["email"], paciente["password"])
    return DashboardPage(navegador, base_url)


@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("flujo")
def test_reserva_valida_aparece_en_mis_citas(panel):
    fecha, hora = asignador.siguiente()

    panel.reservar(JUAN, fecha, hora)

    assert "Cita reservada correctamente." in panel.mensajes()
    cita = panel.buscar_cita(fecha, hora)
    assert cita is not None
    assert cita["medico"] == JUAN
    assert cita["estado"] == "Programada"
    assert cita["accion"] == "Cancelar"


@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("error_guessing")
def test_horario_reservado_por_otro_paciente_deja_de_estar_libre(panel, sut, base_url):
    fecha, hora = asignador.siguiente()
    panel.reservar(JUAN, fecha, hora)
    panel.cerrar_sesion()

    otro = crear_paciente(sut[0])
    LoginPage(panel.driver, base_url).login(otro["email"], otro["password"])
    panel.elegir_medico(JUAN).poner_fecha(fecha)
    grilla = dict(panel.esperar_grilla())

    assert grilla[hora] == "Ocupada"
    assert hora not in panel.horas_libres()


@pytest.mark.modulo("disponibilidad")
@pytest.mark.tecnica("particiones")
def test_grilla_marca_el_almuerzo_y_no_lo_ofrece(panel):
    panel.elegir_medico(JUAN).poner_fecha(dia_habil(30).isoformat())
    grilla = dict(panel.esperar_grilla())

    assert grilla["12:30"] == "Almuerzo"
    assert grilla["13:00"] == "Almuerzo"
    assert grilla["12:00"] in ("Libre", "Ocupada")
    assert "12:30" not in panel.horas_libres()
    assert "13:00" not in panel.horas_libres()


@pytest.mark.modulo("disponibilidad")
@pytest.mark.tecnica("valores_limite")
def test_grilla_respeta_el_horario_del_medico(panel):
    """Dr. Juan Perez atiende 09:00-17:00 en bloques de 30 min: 09:00 primero, 16:30 ultimo."""
    panel.elegir_medico(JUAN).poner_fecha(dia_habil(31).isoformat())
    horas = [h for h, _ in panel.esperar_grilla()]

    assert horas[0] == "09:00"
    assert horas[-1] == "16:30"
    assert len(horas) == 16


@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("valores_limite")
@pytest.mark.parametrize(
    ("dias", "aviso"),
    [
        (0, "La fecha debe ser al menos un día después de hoy."),
        (121, "La cita no puede exceder los 120 días."),
    ],
    ids=["hoy", "dia_121"],
)
def test_aviso_de_fecha_fuera_de_rango(panel, dias, aviso):
    panel.elegir_medico(JUAN).poner_fecha((date.today() + timedelta(days=dias)).isoformat())

    assert panel.aviso_fecha() == aviso


@pytest.mark.modulo("reservas")
@pytest.mark.tecnica("particiones")
def test_aviso_de_fin_de_semana(panel):
    panel.elegir_medico(JUAN).poner_fecha(proximo_fin_de_semana().isoformat())

    assert panel.aviso_fecha() == "La fecha no puede ser sábado ni domingo."


@pytest.mark.modulo("cancelacion")
@pytest.mark.tecnica("flujo")
def test_cancelar_cita_futura_la_quita_de_mis_citas(panel):
    fecha, hora = asignador.siguiente()
    panel.reservar(JUAN, fecha, hora)

    panel.cancelar(fecha, hora)

    assert "Cita cancelada correctamente." in panel.mensajes()
    assert panel.buscar_cita(fecha, hora) is None


@pytest.mark.modulo("cancelacion")
@pytest.mark.tecnica("flujo")
def test_horario_cancelado_vuelve_a_estar_libre(panel):
    fecha, hora = asignador.siguiente()
    panel.reservar(JUAN, fecha, hora)
    panel.cancelar(fecha, hora)

    panel.elegir_medico(JUAN).poner_fecha(fecha)
    assert dict(panel.esperar_grilla())[hora] == "Libre"
