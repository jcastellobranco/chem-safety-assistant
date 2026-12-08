"""Browser tests: the built page, the real Pyodide runtime and the real records snapshot."""
from pathlib import Path

import pytest
from playwright.sync_api import expect

ROOT = Path(__file__).parent.parent.parent
pytestmark = pytest.mark.e2e


def ready(page, url):
    page.goto(url)
    expect(page.locator("body")).to_have_attribute("data-state", "ready", timeout=90_000)


def test_boots_and_becomes_ready(page, site_url):
    ready(page, site_url)
    assert page.evaluate("window.chemsafe.view([180]).labels[0].name") == "acetone"


def test_loading_copy_is_in_the_page():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert "Loading the verified safety engine…" in html


def test_load_failure_shows_retry(page, site_url):
    page.route("**/pyodide/**", lambda route: route.abort())
    page.goto(site_url)
    expect(page.locator("body")).to_have_attribute("data-state", "error", timeout=30_000)
    expect(page.get_by_role("button", name="Retry")).to_be_visible()
