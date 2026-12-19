import pytest

from demostudio import scenario
from demostudio.browser import launch
from demostudio.recorder import Recorder

pytestmark = pytest.mark.browser


@pytest.fixture
def session(chromium_ok, mock_url, write_scn):
    from playwright.sync_api import sync_playwright
    scn = scenario.load(write_scn({"base_url": mock_url}, []))
    logs = []
    rec = Recorder(scn, log=logs.append)
    with sync_playwright() as p:
        b, ctx = launch(p, scn, headless=True)
        page = ctx.new_page()
        rec.attach(ctx, page)
        page.goto(mock_url + "/catalog")
        page.wait_for_timeout(300)
        yield page, rec, logs, mock_url
        b.close()


def test_records_a_navigation(session):
    page, rec, _, base = session
    page.fill("input[type=search]", "search"); page.keyboard.press("Tab"); page.wait_for_timeout(200)
    page.click("text=search-service"); page.wait_for_timeout(400)
    page.click('[data-testid="about-card"] h2', modifiers=["Alt"]); page.wait_for_timeout(200)
    page.click("text=CI/CD"); page.wait_for_timeout(2300)
    page.goto(base + "/docs"); page.wait_for_timeout(300)
    kinds = [scenario.action_of(s)[0] for s in rec.steps]
    assert kinds == ["goto", "fill", "click", "highlight", "click", "goto"]
    assert rec.steps[0]["goto"] == "/catalog" and rec.steps[-1]["goto"] == "/docs"
    assert rec.steps[1]["fill"]["text"] == "search"
    assert rec.steps[2]["click"] == 'text="search-service"'          # the link, not the row containing it
    assert all(s["say"] == "" for s in rec.steps)


def test_alt_click_does_not_activate(session):
    page, rec, _, _ = session
    url = page.url
    page.click("text=checkout-api", modifiers=["Alt"]); page.wait_for_timeout(400)
    assert page.url == url
    assert scenario.action_of(rec.steps[-1])[0] == "highlight"


def test_selectors_are_unique_on_page(session):
    page, rec, _, _ = session
    page.click("text=Créer…"); page.wait_for_timeout(300)
    page.click('[data-testid="template-1"] button'); page.wait_for_timeout(200)
    page.click("text=Pipeline de données"); page.wait_for_timeout(200)
    for s in rec.steps:
        act, arg = scenario.action_of(s)
        if act in ("click", "highlight"):
            assert page.locator(arg).count() == 1, arg


def test_enter_records_fill_then_press_once(session):
    page, rec, _, _ = session
    page.click("input[type=search]"); page.keyboard.type("cert"); page.keyboard.press("Enter")
    page.keyboard.press("Tab"); page.wait_for_timeout(300)
    kinds = [scenario.action_of(s)[0] for s in rec.steps]
    assert kinds.count("fill") == 1 and kinds[-1] == "press"
    assert kinds.index("fill") < kinds.index("press")


def test_password_never_recorded(session):
    page, rec, logs, _ = session
    page.evaluate("document.querySelector('.card').insertAdjacentHTML('beforeend','<input type=password id=pw>')")
    page.fill("#pw", "secret123"); page.keyboard.press("Tab"); page.wait_for_timeout(300)
    assert not any("secret123" in str(s) for s in rec.steps)
    assert any("mot de passe" in l for l in logs)
