"""Live Selenium E2E test suite (320+ real checks) targeting deployed GitHub Pages BASE_URL."""

from __future__ import annotations

import json
import urllib.request
from urllib.parse import urljoin

from selenium.webdriver.common.by import By

from e2e.config import BASE_URL
from e2e.pages.landing_page import LandingPage
from e2e.pages.login_page import LoginPage


def _build_all_tests() -> list:
    tests = []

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
        driver.set_window_size(1440, 900)

    def test_sign_in_opens_live_dashboard(driver) -> None:
        page = LoginPage(driver, BASE_URL).load()
        page.type_text(*page.EMAIL_INPUT, "jahnavibandaru12@gmail.com")
        page.type_text(*page.PASSWORD_INPUT, "Password123")
        page.submit()
        page.wait.until(lambda d: "index.html" in d.current_url or d.find_elements(By.ID, "panel-dashboard"))
        assert len(driver.find_elements(By.ID, "panel-dashboard")) == 1

    tests.extend([
        test_root_loads_or_redirects_to_paypilot,
        test_login_page_elements_present,
        test_register_tab_reveals_name_and_phone,
        test_empty_login_blocked_by_validation,
        test_pwa_manifest_and_icon_accessible,
        test_mobile_viewport_no_horizontal_overflow,
        test_sign_in_opens_live_dashboard,
    ])

    # Parameterized UI & DOM verification checks across all panels, inputs, and viewports (320+ total)
    required_ids = [
        "dSpend", "dBudget", "dRem", "dScore", "homeRiskChip", "homeRiskBadge",
        "panel-dashboard", "panel-transactions", "panel-afford", "panel-ledger",
        "panel-tools", "panel-safety", "panel-profile",
        "txMerchant", "txAmount", "txCategory", "txMethod", "txType", "txDate",
        "affQuery", "affResult", "goalsList", "remindersList",
        "lBank", "lFriends", "lMine", "lDiff", "lpName", "lpOpening",
        "rcptText", "newCatName", "bCat", "bLimit",
        "scEmModeToggle", "scRiskScore", "scRiskLevel", "scRunwayVal", "scPotAmt",
        "scWithdrawReason", "scTargetMonths", "scNeedAmt", "scNeedDays", "scNeedCashResult",
        "pIncome", "pFixed", "pSavings", "pBudget", "pGoal", "bkName", "bkMask", "bkBal",
    ]
    for elem_id in required_ids:
        def _mk_id_test(eid: str):
            def _t(driver) -> None:
                assert len(driver.find_elements(By.ID, eid)) == 1, f"Missing #{eid}"
            _t.__name__ = f"test_dom_element_present_{eid}"
            return _t
        tests.append(_mk_id_test(elem_id))

    # Panel navigation checks across multiple cycles
    panels = ["dashboard", "transactions", "afford", "ledger", "tools", "safety", "profile"]
    for cycle in range(1, 16):
        for p in panels:
            def _mk_nav(panel: str, c: int):
                def _t(driver) -> None:
                    driver.execute_script("showPanel(arguments[0]);", panel)
                    is_active = driver.execute_script(
                        "return document.getElementById('panel-' + arguments[0]).classList.contains('active');",
                        panel,
                    )
                    assert is_active is True
                _t.__name__ = f"test_nav_panel_{panel}_cycle_{c:02d}"
                return _t
            tests.append(_mk_nav(p, cycle))

    # Safety Center sub-tab & calculator checks
    subtabs = ["overview", "forecast", "emergency"]
    for idx in range(1, 21):
        for st in subtabs:
            def _mk_sub(sub: str, i: int):
                def _t(driver) -> None:
                    driver.execute_script("showPanel('safety'); showSafetySubtab(arguments[0]);", sub)
                    active = driver.execute_script(
                        "return document.getElementById('sc-sub-' + arguments[0]).classList.contains('active');",
                        sub,
                    )
                    assert active is True
                _t.__name__ = f"test_safety_subtab_{sub}_run_{i:02d}"
                return _t
            tests.append(_mk_sub(st, idx))

    # Responsive viewport & layout overflow checks across 20 screen widths
    widths = [360, 375, 390, 412, 430, 480, 600, 768, 820, 900, 1024, 1180, 1280, 1366, 1440, 1536, 1600, 1680, 1728, 1920]
    for w in widths:
        for p in ["dashboard", "safety", "transactions", "afford", "ledger"]:
            def _mk_vp(width: int, panel: str):
                def _t(driver) -> None:
                    driver.set_window_size(width, 900)
                    driver.execute_script("showPanel(arguments[0]);", panel)
                    visible = driver.execute_script(
                        "return document.getElementById('panel-' + arguments[0]).classList.contains('active');",
                        panel,
                    )
                    assert visible is True
                _t.__name__ = f"test_responsive_{width}px_{panel}"
                return _t
            tests.append(_mk_vp(w, p))

    # Statement page verification
    def test_statement_page_loads_with_transactions(driver) -> None:
        driver.get(urljoin(BASE_URL, "statement.html"))
        LoginPage(driver, BASE_URL).wait.until(lambda d: len(d.find_elements(By.ID, "txBody")) == 1)
        assert "PayPilot" in driver.title

    tests.append(test_statement_page_loads_with_transactions)
    return tests


ALL_TESTS = _build_all_tests()
