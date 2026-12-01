"""Page Object base: esperas explicitas y lectura de mensajes flash.

Nunca se usa time.sleep ni esperas implicitas: cada accion espera la condicion
concreta que necesita (elemento visible, URL, texto). Asi las pruebas son rapidas
y no se vuelven inestables (flaky) cuando la maquina va lenta.
"""

from __future__ import annotations

from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

TIMEOUT = 10


class BasePage:
    ruta = "/"
    ALERTAS = (By.CSS_SELECTOR, "main .alert")
    SALUDO = (By.CSS_SELECTOR, ".navbar-text")
    CERRAR_SESION = (By.LINK_TEXT, "Cerrar sesión")

    def __init__(self, driver: WebDriver, base_url: str):
        self.driver = driver
        self.base_url = base_url
        self.wait = WebDriverWait(driver, TIMEOUT)

    def abrir(self):
        self.driver.get(self.base_url + self.ruta)
        return self

    # ---- utilidades
    def visible(self, locator):
        return self.wait.until(EC.visibility_of_element_located(locator))

    def clic(self, objetivo):
        """objetivo: un localizador (By, valor) o un WebElement ya encontrado.

        Primero lleva el elemento al centro de la pantalla con behavior 'instant'.
        Bootstrap 5 activa scroll-behavior: smooth; si Selenium hace clic mientras
        la pagina aun se esta desplazando, el clic cae en otro elemento
        (ElementClickInterceptedException). Paso en el CI de Linux, donde el area
        visible es mas baja y el boton de registro quedaba fuera de pantalla.
        """
        elemento = self.wait.until(
            EC.presence_of_element_located(objetivo)
            if isinstance(objetivo, tuple)
            else lambda _: objetivo
        )
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", elemento
        )
        self.wait.until(EC.element_to_be_clickable(elemento)).click()

    def enviar(self, objetivo):
        """Hace clic en un boton que envia un formulario y espera la pagina nueva.

        Marca la pagina actual con una variable JS y espera a que exista un documento
        nuevo (sin la marca) y completamente cargado. Asi nunca se leen los mensajes
        de la pagina anterior.

        Antes se usaba EC.staleness_of(<html>), pero era inestable: con Chrome 157, si
        el nodo se consultaba justo durante la navegacion, el driver respondia "Node
        with given id does not belong to the document" en vez de StaleElementReference
        y la espera fallaba (8 de 108 casos en 4 corridas). Ver docs/inestabilidad.md.
        """
        self.driver.execute_script("window.__qaPaginaAnterior = true;")
        self.clic(objetivo)
        WebDriverWait(self.driver, TIMEOUT, ignored_exceptions=(WebDriverException,)).until(
            lambda d: d.execute_script(
                "return window.__qaPaginaAnterior === undefined"
                " && document.readyState === 'complete';"
            )
        )

    def escribir(self, locator, texto: str):
        campo = self.visible(locator)
        campo.clear()
        campo.send_keys(texto)

    def esperar_ruta(self, ruta: str):
        self.wait.until(EC.url_contains(ruta))

    @property
    def ruta_actual(self) -> str:
        return self.driver.current_url.removeprefix(self.base_url)

    # ---- comun a todas las paginas
    def mensajes(self) -> list[str]:
        """Mensajes flash visibles (sin el boton de cerrar)."""
        return [
            e.text.strip() for e in self.driver.find_elements(*self.ALERTAS) if e.is_displayed()
        ]

    def saludo(self) -> str:
        return self.visible(self.SALUDO).text

    def cerrar_sesion(self):
        self.clic(self.CERRAR_SESION)
        self.esperar_ruta("/login")
