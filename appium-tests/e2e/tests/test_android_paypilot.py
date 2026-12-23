"""Appium E2E test suite for PayPilot Android APK."""

from __future__ import annotations

from e2e.pages.login_mobile_page import LoginMobilePage


def test_app_launches_without_crash(driver) -> None:
    page = LoginMobilePage(driver)
    page.wait_for_paypilot_loaded()
    assert driver.current_package is not None


def test_login_screen_renders_sign_in(driver) -> None:
    page = LoginMobilePage(driver)
    page.wait_for_paypilot_loaded()
    assert page.find_by_text("Email") is not None


def test_register_toggle_renders_fields(driver) -> None:
    page = LoginMobilePage(driver)
    page.open_register()
    assert page.find_by_text("Full Name") is not None
    page.open_login()


def test_app_survives_background_resume(driver) -> None:
    driver.background_app(2)
    page = LoginMobilePage(driver)
    page.wait_for_paypilot_loaded()


def test_screen_dimensions_valid(driver) -> None:
    size = driver.get_window_size()
    assert size["width"] > 0 and size["height"] > 0


ALL_ANDROID_TESTS = [
    test_app_launches_without_crash,
    test_login_screen_renders_sign_in,
    test_register_toggle_renders_fields,
    test_app_survives_background_resume,
    test_screen_dimensions_valid,
]
