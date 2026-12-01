from __future__ import annotations

from pages.base_page import BasePage
from selenium.webdriver.common.by import By


class LoginPage(BasePage):
    ruta = "/login"
    EMAIL = (By.NAME, "email")
    PASSWORD = (By.NAME, "password")
    MOSTRAR = (By.ID, "toggle-password")
    INGRESAR = (By.CSS_SELECTOR, "button[type=submit]")
    CREAR_CUENTA = (By.LINK_TEXT, "Crear cuenta")

    def login(self, email: str, password: str):
        self.escribir(self.EMAIL, email)
        self.escribir(self.PASSWORD, password)
        self.enviar(self.INGRESAR)
        return self

    def alternar_mostrar_password(self):
        self.clic(self.MOSTRAR)

    def tipo_campo_password(self) -> str:
        return self.visible(self.PASSWORD).get_attribute("type")


class RegisterPage(BasePage):
    ruta = "/register"
    CAMPOS = ("nombre", "email", "edad", "telefono", "password", "confirm_password")
    REGISTRAR = (By.CSS_SELECTOR, "button[type=submit]")

    def registrar(self, **datos: str):
        """Llena el formulario; los campos no indicados quedan vacios."""
        for campo in self.CAMPOS:
            self.escribir((By.NAME, campo), datos.get(campo, ""))
        self.enviar(self.REGISTRAR)
        return self
