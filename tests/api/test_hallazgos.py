"""Casos de error guessing que revelaron defectos reales del SUT.

Cada uno esta marcado xfail(strict=True) con el id del defecto (docs/defectos.csv):
- Mientras el defecto exista, el caso figura como "defecto conocido" sin romper el CI.
- Cuando alguien lo corrija, el caso pasara (XPASS) y strict=True hara fallar la
  ejecucion para recordar quitar la marca y cerrar el defecto.
"""

import pytest
from support.datos import asignador, crear_paciente
from support.http import ClienteSUT, mensajes

OK = "Cita reservada correctamente."


def entrar(base_url, sut) -> ClienteSUT:
    p = crear_paciente(sut[0])
    c = ClienteSUT(base_url)
    c.login(p["email"], p["password"])
    return c


@pytest.mark.modulo("cancelacion")
@pytest.mark.tecnica("error_guessing")
@pytest.mark.xfail(
    strict=True,
    reason="BUG-001: un horario cancelado aparece Libre pero no se puede volver a reservar",
)
def test_horario_cancelado_se_puede_volver_a_reservar(base_url, sut, medicos):
    juan = medicos["Dr. Juan Perez"]
    fecha, hora = asignador.siguiente()
    primero = entrar(base_url, sut)
    assert primero.reservar(juan, fecha, hora) == [OK]

    from models import Cita

    with sut[0].app_context():
        cita_id = Cita.query.filter_by(fecha=_fecha(fecha), medico_id=juan).one().id
    r = primero.post_form(f"/cancel/{cita_id}", {}, csrf_de="/dashboard")
    assert mensajes(r.text) == ["Cita cancelada correctamente."]

    slots = {s["time"]: s["status"] for s in primero.disponibilidad(juan, fecha).json()["slots"]}
    assert slots[hora] == "Libre"  # la API lo ofrece como libre...

    segundo = entrar(base_url, sut)
    assert segundo.reservar(juan, fecha, hora) == [OK]  # ...pero no se puede reservar


@pytest.mark.modulo("auth")
@pytest.mark.tecnica("seguridad")
@pytest.mark.xfail(
    strict=True,
    reason="BUG-002: el bloqueo por IP se evade cambiando la cabecera X-Forwarded-For",
)
def test_bloqueo_por_ip_no_se_evade_con_x_forwarded_for(base_url):
    """Ataque de fuerza bruta repartido entre muchos emails desde una misma IP."""
    c = ClienteSUT(base_url)
    for i in range(3):  # 3 fallos con emails distintos -> la IP queda bloqueada
        c.login(f"victima{i}.qa@example.com", "Incorrecta1!")
    bloqueada = mensajes(c.login("victima9.qa@example.com", "Incorrecta1!").text)
    assert bloqueada == ["Demasiados intentos. Espere 5 minutos."]

    # Mismo cliente, misma IP real; solo cambia una cabecera que el cliente controla.
    c.s.headers["X-Forwarded-For"] = "203.0.113.77"
    evadida = mensajes(c.login("victima10.qa@example.com", "Incorrecta1!").text)

    assert evadida == ["Demasiados intentos. Espere 5 minutos."]


@pytest.mark.modulo("registro")
@pytest.mark.tecnica("error_guessing")
@pytest.mark.xfail(
    strict=True,
    reason="BUG-003: el registro rechaza nombres con tildes (José, María)",
)
@pytest.mark.parametrize(("n", "nombre"), [(1, "José Pérez"), (2, "María Gómez")])
def test_registro_acepta_nombres_con_tildes(base_url, n, nombre):
    c = ClienteSUT(base_url)
    r = c.post_form(
        "/register",
        {
            "nombre": nombre,
            "email": f"tilde{n}.qa@example.com",
            "edad": "30",
            "telefono": "912345678",
            "password": "Pass123!",
            "confirm_password": "Pass123!",
        },
        csrf_de="/register",
    )

    assert "Registro exitoso. Ahora puede iniciar sesión." in mensajes(r.text)


def _fecha(iso: str):
    from datetime import date

    return date.fromisoformat(iso)
