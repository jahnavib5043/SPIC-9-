"""Chrome WebDriver factory configured for headless CI and local runs."""

from __future__ import annotations

from selenium import webdriver
from selenium.webdriver.chrome.options import Options

from e2e.config import HEADLESS


def create_chrome_driver() -> webdriver.Chrome:
    opts = Options()
    if HEADLESS:
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1440,900")
    driver = webdriver.Chrome(options=opts)
    driver.set_page_load_timeout(30)
    return driver
