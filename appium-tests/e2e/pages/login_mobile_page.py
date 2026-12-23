"""Page Object Model for PayPilot Mobile Login & Splash screens."""

from __future__ import annotations

from e2e.pages.base_mobile_page import BaseMobilePage


class LoginMobilePage(BaseMobilePage):
    def wait_for_paypilot_loaded(self) -> None:
        self.find_by_text("PayPilot")

    def open_register(self) -> None:
        self.tap_by_text("Register")

    def open_login(self) -> None:
        self.tap_by_text("Login")
