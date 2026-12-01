"""Datos de prueba: pacientes unicos, fechas habiles y horarios libres sin choques."""

from __future__ import annotations

import itertools
import threading
from datetime import date, timedelta

PASSWORD = "Pass123!"
_contador = itertools.count(1)


def crear_paciente(flask_app, password: str = PASSWORD) -> dict:
    """Inserta un paciente con email unico y devuelve sus credenciales."""
    from models import User, db
    from werkzeug.security import generate_password_hash

    n = next(_contador)
    datos = {
        "nombre": "Paciente Prueba",
        "email": f"paciente{n}.qa@example.com",
        "password": password,
    }
    with flask_app.app_context():
        db.session.add(
            User(
                nombre=datos["nombre"],
                email=datos["email"],
                edad=30,
                telefono="912345678",
                password_hash=generate_password_hash(password),
            )
        )
        db.session.commit()
    return datos


def dia_habil(desde_hoy: int, hoy: date | None = None) -> date:
    """Primer dia de lunes a viernes a partir de hoy + desde_hoy dias."""
    d = (hoy or date.today()) + timedelta(days=desde_hoy)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def proximo_fin_de_semana(hoy: date | None = None) -> date:
    d = (hoy or date.today()) + timedelta(days=1)
    while d.weekday() != 5:
        d += timedelta(days=1)
    return d


# Horarios de Dr. Juan Perez (09:00-17:00, almuerzo 12:30-13:30) que no chocan con
# el almuerzo. Cada prueba que reserva pide un horario propio al asignador, asi las
# pruebas no dependen del orden en que se ejecutan.
HORAS_JUAN = [
    "09:00", "09:30", "10:30", "11:00", "11:30", "12:00",
    "13:30", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30",
]  # fmt: skip


class AsignadorHorarios:
    """Reparte datos de reserva sin choques entre pruebas.

    - siguiente(): un horario (fecha, hora) para una sola reserva (dias 20-59).
    - dia_exclusivo(): un dia completo para la prueba, que puede reservar cualquier
      hora ese dia sin pisar a otras (dias 60-110).
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._horarios = ((d, h) for d in self._dias(20, 60) for h in HORAS_JUAN)
        self._dias_exclusivos = self._dias(60, 111)

    @staticmethod
    def _dias(desde: int, hasta: int):
        vistos = set()
        for offset in range(desde, hasta):
            dia = dia_habil(offset)
            if dia not in vistos and (dia - date.today()).days < hasta:
                vistos.add(dia)
                yield dia.isoformat()

    def siguiente(self) -> tuple[str, str]:
        with self._lock:
            return next(self._horarios)

    def dia_exclusivo(self) -> str:
        with self._lock:
            return next(self._dias_exclusivos)


asignador = AsignadorHorarios()
