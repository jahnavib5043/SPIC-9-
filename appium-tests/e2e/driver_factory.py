"""Appium UiAutomator2 driver factory."""

from __future__ import annotations

import os

from appium import webdriver
from appium.options.android import UiAutomator2Options

from e2e.config import APK_PATH, APPIUM_URL, DEVICE_NAME


def create_android_driver() -> webdriver.Remote:
    opts = UiAutomator2Options()
    opts.platform_name = "Android"
    opts.automation_name = "UiAutomator2"
    opts.device_name = DEVICE_NAME
    opts.app = os.path.abspath(APK_PATH)
    opts.auto_grant_permissions = True
    opts.new_command_timeout = 120
    return webdriver.Remote(APPIUM_URL, options=opts)
