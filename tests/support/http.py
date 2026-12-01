"""Cliente HTTP para las pruebas de API: maneja la sesion y el token CSRF."""

from __future__ import annotations

import html
import re

import requests

_CSRF = re.compile(r'name="csrf_token" value="([^"]+)"')
_ALERTA = re.compile(r'<div class="alert[^"]*"[^>]*>\s*(.*?)\s*<button', re.S)


class ClienteSUT:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.s = requests.Session()

    def get(self, ruta: str, **kw) -> requests.Response:
        return self.s.get(self.base_url + ruta, timeout=10, **kw)

    def csrf(self, ruta: str = "/login") -> str:
        m = _CSRF.search(self.get(ruta).text)
        assert m, f"No se encontro csrf_token en {ruta}"
        return m.group(1)

    def post_form(self, ruta: str, datos: dict, csrf_de: str | None = "/login", **kw):
        datos = dict(datos)
        if csrf_de:
            datos["csrf_token"] = self.csrf(csrf_de)
        return self.s.post(self.base_url + ruta, data=datos, timeout=10, **kw)

    def login(self, email: str, password: str) -> requests.Response:
        return self.post_form("/login", {"email": email, "password": password})

    def reservar(self, medico_id: int | str, fecha: str, hora: str) -> list[str]:
        """Reserva por POST directo (sin pasar por la UI) y devuelve los mensajes."""
        r = self.post_form(
            "/reserve",
            {"medico_id": medico_id, "fecha": fecha, "hora": hora},
            csrf_de="/dashboard",
        )
        return mensajes(r.text)

    def disponibilidad(self, medico_id, fecha) -> requests.Response:
        return self.get(
            "/api/availability",
            params={"medico_id": medico_id, "fecha": fecha},
            allow_redirects=False,
        )


def mensajes(pagina: str) -> list[str]:
    """Textos de los mensajes flash (alertas Bootstrap) de una pagina."""
    return [html.unescape(m).strip() for m in _ALERTA.findall(pagina)]
