"""Configuration for live GitHub Pages Selenium E2E tests."""

from __future__ import annotations

import os


def get_base_url() -> str:
    env_url = (os.environ.get("BASE_URL") or "").strip()
    if env_url:
        return env_url.rstrip("/") + "/"
    repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner}.github.io/{name}/"
    return "https://jahnavib5043.github.io/SPIC-9-/"


BASE_URL: str = get_base_url()
HEADLESS: bool = (os.environ.get("HEADLESS", "true").strip().lower() != "false")
EXPLICIT_WAIT_SEC: int = int(os.environ.get("SELENIUM_TIMEOUT", "15"))
