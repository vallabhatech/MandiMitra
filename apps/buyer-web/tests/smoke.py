"""Run after npm run build using an isolated synthetic database. Ports 3000 and 8000."""

import os
import subprocess
import sys
import time
from pathlib import Path
from threading import Thread

import httpx
import uvicorn
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from services.api.tests.test_platform import Platform
from services.api.app.main import app


def main():
    Platform.setUpClass()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=8000, access_log=False)
    )
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    proc = subprocess.Popen(
        [
            "node",
            "node_modules/next/dist/bin/next",
            "start",
            "--hostname",
            "127.0.0.1",
            "--port",
            "3000",
        ],
        cwd=ROOT / "apps/buyer-web",
    )
    try:
        for _ in range(60):
            try:
                if (
                    httpx.get(
                        "http://127.0.0.1:3000/api/v1/commodities", trust_env=False
                    ).status_code
                    == 200
                ):
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("Application did not become ready")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.getenv("CHROMIUM_PATH"),
                args=["--no-sandbox"],
            )
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.goto("http://127.0.0.1:3000")
            page.get_by_text("synthetic fixture", exact=False).first.wait_for()
            page.get_by_text("Price outlook and market comparison").click()
            page.get_by_label("Estimate horizon").select_option("3")
            page.get_by_text("No approved model", exact=False).wait_for()
            page.get_by_label("From", exact=True).fill("2090-01-01")
            page.get_by_role("button", name="Find observed prices").click()
            page.get_by_text("No observations match these filters.").wait_for()
            page.get_by_role("button", name="Trade", exact=True).click()
            page.get_by_text("No published lots match.").wait_for()
            page.get_by_role("button", name="Messages", exact=True).click()
            page.get_by_text("Sign in to view your conversations.").wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            browser.close()
            print(
                "PASS: mobile market search, forecast abstention, empty filters, public lots, protected messages and viewport."
            )
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        server.should_exit = True
        thread.join(10)
        Platform.tearDownClass()
        Platform.doClassCleanups()


if __name__ == "__main__":
    main()
