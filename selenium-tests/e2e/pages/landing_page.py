"""Page Object Model for PayPilot landing & static assets."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from e2e.pages.base_page import BasePage


class LandingPage(BasePage):
    BODY = (By.TAG_NAME, "body")

    def load_root(self) -> "LandingPage":
        self.open("")
        self.find_present(*self.BODY)
        return self

    def current_url(self) -> str:
        return self.driver.current_url

    def title(self) -> str:
        return self.driver.title
