"""Real-browser smoke test for the monitoring dashboard.

Starts the actual Flask/Socket.IO dashboard in a background thread, drives it
with Chromium via Playwright, and clicks every tab. Skipped automatically when
Playwright or its browser binaries are unavailable (as in the minimal CI test
job).
"""

from __future__ import annotations

import socket
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest

playwright = pytest.importorskip(
    "playwright.sync_api", reason="Playwright is not installed"
)

TABS = [
    "live",
    "trading",
    "forensics",
    "backtest",
    "intelligence",
    "agents",
    "validation",
    "reports",
    "settings",
]


def _server_port() -> int:
    """Use the dashboard's default port so Socket.IO's CORS allow-list matches.

    ``monitoring_api`` builds ``_ALLOWED_ORIGINS`` from ``FINAPI_PORT`` at
    import time (default 5000). A random port would be rejected by Engine.IO
    even though the HTTP dashboard itself loads.
    """
    port = 5000
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            pytest.skip(f"Port {port} is already in use; cannot start dashboard")
    return port


@pytest.fixture(scope="module")
def dashboard_url() -> Iterator[str]:
    from monitoring_system import monitoring_api

    port = _server_port()
    url = f"http://127.0.0.1:{port}"

    def serve() -> None:
        monitoring_api.socketio.run(
            monitoring_api.app,
            host="127.0.0.1",
            port=port,
            debug=False,
            use_reloader=False,
            allow_unsafe_werkzeug=True,
        )

    thread = threading.Thread(target=serve, name="dashboard-test-server", daemon=True)
    thread.start()

    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/dashboard", timeout=1) as response:
                if response.status == 200:
                    break
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            time.sleep(0.1)
    else:
        pytest.skip("Dashboard server did not start within 20 seconds")

    yield url

    try:
        monitoring_api.socketio.stop()
    except Exception:
        pass


@pytest.fixture(scope="module")
def browser() -> Iterator[object]:
    try:
        with playwright.sync_playwright() as p:
            instance = p.chromium.launch(headless=True)
            yield instance
            instance.close()
    except Exception as exc:  # missing browser binary / sandbox restrictions
        pytest.skip(f"Chromium unavailable: {exc}")


@pytest.mark.browser
class TestDashboardBrowser:
    def test_dashboard_loads_without_javascript_errors(
        self, dashboard_url: str, browser: object
    ) -> None:
        page = browser.new_page()
        page_errors: list[str] = []
        console_errors: list[str] = []
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.on(
            "console",
            lambda msg: console_errors.append(msg.text)
            if msg.type == "error"
            else None,
        )

        page.goto(f"{dashboard_url}/dashboard", wait_until="load")
        page.wait_for_selector('[data-tab="live"]', timeout=10_000)

        assert "FinSight" in page.title()
        assert page.locator("[data-tab]").count() == len(TABS)
        assert page.locator("section.tab-pane").count() == len(TABS)

        # Give the async loaders and the Socket.IO handshake a beat to run.
        page.wait_for_timeout(1_000)

        assert page_errors == []
        assert console_errors == []
        page.close()

    def test_every_tab_activates_its_pane(
        self, dashboard_url: str, browser: object
    ) -> None:
        page = browser.new_page()
        page.goto(f"{dashboard_url}/dashboard", wait_until="load")
        page.wait_for_selector('[data-tab="live"]', timeout=10_000)

        for tab in TABS:
            page.click(f'[data-tab="{tab}"]')

            assert page.locator(f'[data-tab="{tab}"]').get_attribute(
                "aria-selected"
            ) == "true"
            pane = page.locator(f"#pane-{tab}")
            assert "active" in (pane.get_attribute("class") or "")
            assert pane.is_visible()
            # Only one pane may be active at a time.
            assert page.locator("section.tab-pane.active").count() == 1

        page.close()

    def test_keyboard_navigation_moves_between_tabs(
        self, dashboard_url: str, browser: object
    ) -> None:
        page = browser.new_page()
        page.goto(f"{dashboard_url}/dashboard", wait_until="load")
        live = page.locator('[data-tab="live"]')
        live.focus()
        live.press("ArrowRight")

        assert page.locator('[data-tab="trading"]').get_attribute(
            "aria-selected"
        ) == "true"
        assert page.locator("#pane-trading").is_visible()

        page.locator('[data-tab="trading"]').press("ArrowLeft")
        assert live.get_attribute("aria-selected") == "true"
        assert page.locator("#pane-live").is_visible()

        page.close()

    def test_socket_connection_indicator_turns_live(
        self, dashboard_url: str, browser: object
    ) -> None:
        page = browser.new_page()
        page.goto(f"{dashboard_url}/dashboard", wait_until="load")
        page.wait_for_selector("#conn-text", timeout=10_000)

        page.wait_for_function(
            "() => document.querySelector('#conn-text').textContent.trim() === 'Live'",
            timeout=10_000,
        )
        assert page.locator("#conn-indicator").get_attribute("class") == "conn on"

        page.close()
