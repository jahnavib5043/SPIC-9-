"""Base Mobile Page Object for PayPilot Flutter Android app."""

from __future__ import annotations

import os

from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class BaseMobilePage:
    def __init__(self, driver, timeout: int = 20) -> None:
        self.driver = driver
        self.wait = WebDriverWait(driver, timeout)

    def find_by_text(self, text: str):
        return self.wait.until(
            EC.presence_of_element_located(
                (AppiumBy.ANDROID_UIAUTOMATOR, f'new UiSelector().textContains("{text}")')
            )
        )

    def tap_by_text(self, text: str) -> None:
        el = self.find_by_text(text)
        el.click()

    def save_screenshot(self, out_dir: str, filename: str) -> str:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, filename)
        self.driver.save_screenshot(path)
        return path
