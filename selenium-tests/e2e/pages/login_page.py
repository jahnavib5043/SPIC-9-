"""Page Object Model for PayPilot Login / Register page."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from e2e.pages.base_page import BasePage


class LoginPage(BasePage):
    TAB_LOGIN = (By.ID, "tabLogin")
    TAB_REGISTER = (By.ID, "tabRegister")
    REGISTER_FIELDS = (By.ID, "registerFields")
    NAME_INPUT = (By.ID, "name")
    PHONE_INPUT = (By.ID, "phone")
    EMAIL_INPUT = (By.ID, "email")
    PASSWORD_INPUT = (By.ID, "password")
    REMEMBER_ME = (By.ID, "rememberMe")
    SUBMIT_BTN = (By.ID, "submitBtn")
    MSG_BOX = (By.ID, "msg")

    def load(self) -> "LoginPage":
        self.open("login.html")
        self.find_visible(*self.EMAIL_INPUT)
        return self

    def switch_to_register(self) -> None:
        self.click(*self.TAB_REGISTER)
        self.find_visible(*self.NAME_INPUT)

    def switch_to_login(self) -> None:
        self.click(*self.TAB_LOGIN)

    def submit(self) -> None:
        self.click(*self.SUBMIT_BTN)

    def is_register_visible(self) -> bool:
        el = self.find_present(*self.REGISTER_FIELDS)
        return el.is_displayed()

    def get_title(self) -> str:
        return self.driver.title
