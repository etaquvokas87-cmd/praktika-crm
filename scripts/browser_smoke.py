"""Browser smoke test using only synthetic data and a local HTTP server."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(ROOT)))
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}/"
errors = []
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        context = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
        page = context.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        response = page.goto(base)
        assert response and response.ok, "Main page not available"
        expect(page.locator("#pageTitle")).to_have_text("Рабочий стол")
        for tab in ("calendar", "clients", "booking", "tasks", "settings"):
            page.locator(f'[data-tab="{tab}"]').click()
            expect(page.locator("#view")).not_to_be_empty()
        page.locator('[data-tab="tasks"]').click()
        page.locator("#tText").fill("QA synthetic task")
        page.get_by_role("button", name="Добавить задачу").click()
        expect(page.get_by_text("QA synthetic task", exact=True)).to_be_visible()
        page.reload()
        page.locator('[data-tab="tasks"]').click()
        expect(page.get_by_text("QA synthetic task", exact=True)).to_be_visible()
        assert not errors, "Uncaught browser errors: " + "; ".join(errors)
        context.close()
        browser.close()
        print("Browser smoke checks passed")
finally:
    server.shutdown()
    server.server_close()
