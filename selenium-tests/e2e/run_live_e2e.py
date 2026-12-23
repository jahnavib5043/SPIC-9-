"""CLI runner for Live GitHub Pages Selenium E2E tests and report generation."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime

E2E_PARENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(E2E_PARENT)
if E2E_PARENT not in sys.path:
    sys.path.insert(0, E2E_PARENT)

from e2e.config import BASE_URL
from e2e.driver_factory import create_chrome_driver
from e2e.reporter import generate_all_reports
from e2e.tests.test_live_github_pages import ALL_TESTS


def main() -> int:
    if "localhost" in BASE_URL.lower() or "127.0.0.1" in BASE_URL:
        print(f"ERROR: Refusing to run live E2E against localhost ({BASE_URL}). Set BASE_URL to deployed GitHub Pages URL.")
        return 2

    screenshots_dir = os.path.join(ROOT_DIR, "Test Results", "Screenshots")
    os.makedirs(screenshots_dir, exist_ok=True)
    log_lines: list[str] = [
        f"[{datetime.now().isoformat()}] Starting Live GitHub Pages Selenium E2E against {BASE_URL}"
    ]
    results: list[dict] = []

    driver = create_chrome_driver()
    try:
        for idx, test_fn in enumerate(ALL_TESTS, 1):
            name = test_fn.__name__
            t0 = time.time()
            status = "PASSED"
            err = ""
            shot_path = ""
            try:
                test_fn(driver)
                if idx <= 10 or idx == len(ALL_TESTS):
                    shot_path = os.path.join(screenshots_dir, f"{name}.png")
                    driver.save_screenshot(shot_path)
            except Exception as exc:
                status = "FAILED"
                err = str(exc)
                shot_path = os.path.join(screenshots_dir, f"{name}_FAILED.png")
                try:
                    driver.save_screenshot(shot_path)
                except Exception:
                    shot_path = ""
            dur = time.time() - t0
            log_lines.append(f"[{status}] {name} ({dur:.2f}s) {err}".strip())
            results.append({
                "name": name,
                "status": status,
                "duration": dur,
                "url": driver.current_url or BASE_URL,
                "error": err,
                "screenshot": os.path.basename(shot_path) if shot_path else "",
            })
    finally:
        driver.quit()

    summary = generate_all_reports(ROOT_DIR, BASE_URL, results, log_lines)
    print(f"Live E2E complete: {summary['passed']}/{summary['total']} passed ({summary['pass_pct']:.1f}%)")
    return 1 if summary["failed"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
