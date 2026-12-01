from __future__ import annotations

from pages.base_page import BasePage
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select


class DashboardPage(BasePage):
    ruta = "/dashboard"
    MEDICO = (By.ID, "medico_id")
    FECHA = (By.ID, "fecha")
    HORA = (By.ID, "hora")
    AVISO_FECHA = (By.ID, "date-warning")
    GRILLA = (By.ID, "availability-grid")
    ITEM_GRILLA = (By.CSS_SELECTOR, "#availability-grid .availability-item")
    RESERVAR = (By.XPATH, "//button[normalize-space()='Reservar']")
    FILAS_CITAS = (By.CSS_SELECTOR, "table tbody tr")

    def elegir_medico(self, nombre: str):
        select = Select(self.visible(self.MEDICO))
        for opcion in select.options:
            if opcion.text.strip().startswith(nombre):
                select.select_by_visible_text(opcion.text)
                return self
        raise AssertionError(f"Medico no encontrado: {nombre}")

    def poner_fecha(self, iso: str):
        """Fija la fecha con JS y dispara 'change'.

        send_keys en <input type=date> depende del idioma del navegador
        (dd/mm/aaaa o mm/dd/aaaa); asignar el valor ISO evita esa fragilidad.
        """
        campo = self.visible(self.FECHA)
        self.driver.execute_script(
            "arguments[0].value = arguments[1];arguments[0].dispatchEvent(new Event('change'));",
            campo,
            iso,
        )
        return self

    def aviso_fecha(self) -> str:
        return self.driver.find_element(*self.AVISO_FECHA).text

    def esperar_grilla(self) -> list[tuple[str, str]]:
        """Espera a que cargue la disponibilidad y devuelve [(hora, estado)]."""
        self.wait.until(EC.presence_of_element_located(self.ITEM_GRILLA))
        return [
            (self._texto(item, ".availability-time"), self._texto(item, ".availability-status"))
            for item in self.driver.find_elements(*self.ITEM_GRILLA)
        ]

    @staticmethod
    def _texto(item, css: str) -> str:
        """textContent y no .text: .text devuelve el texto ya transformado por el CSS
        (la grilla usa text-transform: uppercase y daria 'LIBRE' en vez de 'Libre')."""
        return item.find_element(By.CSS_SELECTOR, css).get_attribute("textContent").strip()

    def horas_libres(self) -> list[str]:
        return [o.get_attribute("value") for o in Select(self.visible(self.HORA)).options][1:]

    def reservar(self, medico: str, fecha: str, hora: str):
        self.elegir_medico(medico).poner_fecha(fecha)
        self.esperar_grilla()
        Select(self.visible(self.HORA)).select_by_value(hora)
        self.enviar(self.RESERVAR)
        return self

    def citas(self) -> list[dict]:
        filas = []
        for fila in self.driver.find_elements(*self.FILAS_CITAS):
            celdas = [c.text.strip() for c in fila.find_elements(By.TAG_NAME, "td")]
            filas.append(
                {
                    "medico": celdas[0],
                    "especialidad": celdas[1],
                    "fecha": celdas[2],
                    "hora": celdas[3],
                    "estado": celdas[4],
                    "accion": celdas[5],
                    "elemento": fila,
                }
            )
        return filas

    def buscar_cita(self, fecha: str, hora: str) -> dict | None:
        return next((c for c in self.citas() if c["fecha"] == fecha and c["hora"] == hora), None)

    def cancelar(self, fecha: str, hora: str):
        cita = self.buscar_cita(fecha, hora)
        assert cita, f"No existe la cita {fecha} {hora}"
        boton = cita["elemento"].find_element(By.XPATH, ".//button[normalize-space()='Cancelar']")
        self.enviar(boton)
        return self
