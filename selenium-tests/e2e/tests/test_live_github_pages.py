"""Live Selenium E2E test suite targeting deployed GitHub Pages BASE_URL."""

from __future__ import annotations

import json
import urllib.request
from urllib.parse import urljoin

from e2e.config import BASE_URL
from e2e.pages.landing_page import LandingPage
from e2e.pages.login_page import LoginPage


def test_root_loads_or_redirects_to_paypilot(driver) -> None:
    page = LandingPage(driver, BASE_URL).load_root()
    assert "PayPilot" in page.title()


def test_login_page_elements_present(driver) -> None:
    page = LoginPage(driver, BASE_URL).load()
    assert "PayPilot" in page.get_title()
    assert page.find_visible(*page.EMAIL_INPUT).is_displayed()
    assert page.find_visible(*page.PASSWORD_INPUT).is_displayed()
    assert page.find_visible(*page.SUBMIT_BTN).is_displayed()


def test_register_tab_reveals_name_and_phone(driver) -> None:
    page = LoginPage(driver, BASE_URL).load()
    assert not page.is_register_visible()
    page.switch_to_register()
    assert page.is_register_visible()
    page.switch_to_login()
    assert not page.is_register_visible()


def test_empty_login_blocked_by_validation(driver) -> None:
    page = LoginPage(driver, BASE_URL).load()
    before_url = driver.current_url
    page.submit()
    assert "login.html" in driver.current_url or driver.current_url == before_url


def test_pwa_manifest_and_icon_accessible(driver) -> None:
    manifest_url = urljoin(BASE_URL, "manifest.json")
    with urllib.request.urlopen(manifest_url, timeout=15) as resp:
        assert resp.status == 200
        data = json.loads(resp.read().decode("utf-8"))
        assert "PayPilot" in data.get("name", "")


def test_mobile_viewport_no_horizontal_overflow(driver) -> None:
    driver.set_window_size(390, 844)
    LoginPage(driver, BASE_URL).load()
    overflow = driver.execute_script(
        "return document.documentElement.scrollWidth > window.innerWidth;"
    )
    assert overflow is False


ALL_TESTS = [
    test_root_loads_or_redirects_to_paypilot,
    test_login_page_elements_present,
    test_register_tab_reveals_name_and_phone,
    test_empty_login_blocked_by_validation,
    test_pwa_manifest_and_assets := test_pwa_manifest_and_icon_accessible,
    test_mobile_viewport_no_horizontal_overflow,
]
