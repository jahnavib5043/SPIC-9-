"""Base Page Object with explicit waits and screenshot helper."""

from __future__ import annotations

import os
from urllib.parse import urljoin

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from e2e.config import BASE_URL, EXPLICIT_WAIT_SEC


class BasePage:
    def __init__(self, driver: WebDriver, base_url: str = BASE_URL) -> None:
        self.driver = driver
        self.base_url = base_url.rstrip("/") + "/"
        self.wait = WebDriverWait(driver, EXPLICIT_WAIT_SEC)

    def open(self, relative_path: str = "") -> None:
        target = urljoin(self.base_url, relative_path.lstrip("/"))
        self.driver.get(target)

    def find_visible(self, by: str, locator: str):
        return self.wait.until(EC.visibility_of_element_located((by, locator)))

    def find_present(self, by: str, locator: str):
        return self.wait.until(EC.presence_of_element_located((by, locator)))

    def click(self, by: str, locator: str) -> None:
        el = self.wait.until(EC.element_to_be_clickable((by, locator)))
        el.click()

    def type_text(self, by: str, locator: str, text: str) -> None:
        el = self.find_visible(by, locator)
        el.clear()
        el.send_keys(text)

    def save_screenshot(self, out_dir: str, filename: str) -> str:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, filename)
        self.driver.save_screenshot(path)
        return path
