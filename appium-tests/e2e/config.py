"""Configuration for Android Appium E2E tests and report hosting."""

from __future__ import annotations

import os

APPIUM_URL: str = os.environ.get("APPIUM_URL", "http://127.0.0.1:4723")
APK_PATH: str = os.environ.get(
    "APK_PATH",
    os.path.join("PayPilot", "frontend", "build", "app", "outputs", "flutter-apk", "app-release.apk"),
)
DEVICE_NAME: str = os.environ.get("ANDROID_DEVICE_NAME", "Android Emulator")
BUILD_NUMBER: str = str(os.environ.get("GITHUB_RUN_NUMBER", "001")).zfill(3)


def get_report_url() -> str:
    repo = (os.environ.get("GITHUB_REPOSITORY") or "jahnavib5043/SPIC-9-").strip()
    owner, name = repo.split("/", 1) if "/" in repo else ("jahnavib5043", "SPIC-9-")
    return f"https://{owner}.github.io/{name}/reports/latest/execution-report.html"


REPORT_URL: str = get_report_url()
