"""Browser tests: the built page, the real Pyodide runtime and the real records snapshot."""
from pathlib import Path

import pytest

# Browser tests are opt-in (pip install -e '.[e2e]'); skip, rather than fail, where Playwright is absent.
pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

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


def test_bleach_and_ammonia(page, site_url):
    ready(page, site_url)
    box = page.get_by_role("combobox", name="Chemical")
    box.fill("bleach"); page.get_by_role("option").first.click()
    box.fill("ammon"); page.get_by_role("option", name="ammonia", exact=True).click()
    expect(page.locator("article.label")).to_have_count(2)
    band = page.get_by_role("region", name="Storage verdict")
    expect(band).to_have_attribute("data-verdict", "separate")
    expect(band).to_contain_text("Store separately")
    expect(band).to_contain_text("chloramine")
    assert "c=23665760,222" in page.url


def test_shared_link_and_bad_cids(page, site_url):
    ready(page, site_url + "?c=abc,999999,180")
    expect(page.locator("article.label")).to_have_count(1)
    expect(page.locator("article.label")).to_have_attribute("aria-label", "acetone")


def test_unknown_search_message(page, site_url):
    ready(page, site_url)
    page.get_by_role("combobox", name="Chemical").fill("unobtainium")
    expect(page.get_by_text("Not in this demo's 30 chemicals")).to_be_visible()


def test_keyboard_only(page, site_url):
    ready(page, site_url)
    box = page.get_by_role("combobox", name="Chemical")
    box.fill("methanol"); box.press("ArrowDown"); box.press("Enter")
    expect(page.locator("article.label")).to_have_count(1)
    box.press("Backspace")
    expect(page.locator("article.label")).to_have_count(0)


def test_precautions_fold_and_examples(page, site_url):
    ready(page, site_url)
    page.get_by_role("button", name="Methanol", exact=True).click()
    prevention = page.locator("article.label details").filter(has_text="Prevention")
    expect(prevention).not_to_have_attribute("open", "")
    prevention.locator("summary").click()
    expect(prevention).to_contain_text("P210")
    expect(prevention).to_contain_text("Keep away from heat")


def test_third_pick_is_refused(page, site_url):
    ready(page, site_url + "?c=180,702")
    page.get_by_role("combobox", name="Chemical").fill("methanol")
    expect(page.get_by_text("Remove one to compare another")).to_be_visible()


def test_mobile_stacks_labels(page, site_url):
    page.set_viewport_size({"width": 390, "height": 844})
    ready(page, site_url + "?c=23665760,222")
    a, b = page.locator("article.label").all()
    assert b.bounding_box()["y"] >= a.bounding_box()["y"] + a.bounding_box()["height"] - 1


def test_loading_message_hides_when_ready(page, site_url):
    ready(page, site_url)
    expect(page.get_by_text("Loading the verified safety engine…")).to_be_hidden()
    expect(page.get_by_role("alert")).to_be_hidden()


def test_results_and_attribution(page, site_url):
    ready(page, site_url)
    results = page.get_by_role("region", name="Results")
    expect(results).to_contain_text("22 / 25")
    expect(results).to_contain_text("0 / 12")
    expect(results).to_contain_text("potassium permanganate")
    footer = page.get_by_role("contentinfo")
    expect(footer).to_contain_text(
        "Educational tool. It does not replace the Safety Data Sheet, a risk assessment or a safety professional.")
    for name in ("PubChem", "ECHA", "CLP"):
        expect(footer).to_contain_text(name)


def test_wasm_failure_shows_retry_that_recovers(page, site_url):
    page.route("**/*.wasm", lambda route: route.abort())
    page.goto(site_url)
    expect(page.locator("body")).to_have_attribute("data-state", "error", timeout=30_000)
    page.unroute("**/*.wasm")
    page.get_by_role("button", name="Retry").click()
    expect(page.locator("body")).to_have_attribute("data-state", "ready", timeout=90_000)
    assert page.evaluate("window.chemsafe.view([180]).labels[0].name") == "acetone"


def test_python_error_after_boot_is_shown_not_blank(page, site_url):
    ready(page, site_url)
    page.evaluate("() => { window.chemsafe.view = () => { throw new Error('boom'); }; }")
    page.get_by_role("button", name="Methanol", exact=True).click()
    expect(page.locator("#results")).to_contain_text("Something went wrong")


def test_screen_reader_text_and_short_announcement(page, site_url):
    ready(page, site_url + "?c=23665760,222")
    first_hazard = page.locator("article.label .hazards li").first
    assert first_hazard.inner_text().startswith("H314 Causes")
    assert page.locator("#results").get_attribute("aria-live") is None
    expect(page.locator("#announce")).to_have_text(
        "Showing sodium hypochlorite and ammonia. Store separately.")
