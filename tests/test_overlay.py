import time

import pytest

from demostudio import scenario
from demostudio.render import Player, overlay_script

pytestmark = pytest.mark.browser


@pytest.fixture
def page(chromium_ok, mock_url):
    from playwright.sync_api import sync_playwright
    cfg = dict(scenario.DEFAULTS)
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        ctx = b.new_context(viewport={"width": 1200, "height": 800})
        ctx.add_init_script(overlay_script(cfg))
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(mock_url + "/catalog")
        pg.wait_for_function("window.__demo && window.__demo.ready()")
        pg.errors = errors
        yield pg
        b.close()


def test_overlay_loads_without_errors(page):
    assert page.locator("#dsov").count() == 1
    assert page.locator("#dsav-mF").count() == 1          # avatar present, ids prefixed
    assert page.errors == []
    # the overlay must not capture page clicks
    assert page.evaluate("getComputedStyle(document.getElementById('dsov')).pointerEvents") == "none"


def test_mouth_follows_envelope(page):
    d0 = page.get_attribute("#dsav-mF", "d")
    page.evaluate("__demo.speak(Array(60).fill(1), 30, 0)")
    page.wait_for_timeout(300)
    d1 = page.get_attribute("#dsav-mF", "d")
    assert d0 != d1
    h = lambda d: max(float(x) for x in d.replace("C", " ").replace("M", " ").replace("Z", " ").split()[1::2])
    assert h(d1) > h(d0) + 15                              # mouth clearly more open
    page.wait_for_timeout(2200)                            # envelope over: back to rest
    assert abs(h(page.get_attribute("#dsav-mF", "d")) - h(d0)) < 3


def test_subtitle_and_highlight(page):
    page.evaluate("__demo.subtitle('Bonjour <b>pas du HTML</b>')")
    sub = page.locator("#dsov .sub")
    assert sub.inner_text() == "Bonjour <b>pas du HTML</b>"   # plain text, never parsed as HTML
    page.evaluate("__demo.highlight({x:10,y:20,width:100,height:50})")
    page.wait_for_timeout(400)
    assert page.evaluate("getComputedStyle(document.querySelector('#dsov .hl')).opacity") == "1"
    page.evaluate("__demo.highlight(null)")
    page.wait_for_timeout(400)
    assert page.evaluate("getComputedStyle(document.querySelector('#dsov .hl')).opacity") == "0"


def test_cursor_survives_navigation(page, mock_url):
    page.evaluate("__demo.moveTo(321, 123, 50)")
    page.goto("about:blank"); page.goto(mock_url + "/docs")
    page.wait_for_function("window.__demo && window.__demo.ready()")
    pos = page.evaluate("[parseFloat(document.querySelector('#dsov .cur').style.left), parseFloat(document.querySelector('#dsov .cur').style.top)]")
    assert pos == [321, 123]


def test_speech_restored_after_full_reload(page, mock_url):
    scn = {"config": dict(scenario.DEFAULTS), "steps": [], "dir": None}
    pl = Player(scn, page, log=lambda *a: None)
    pl.say = {"text": "Phrase en cours", "env": [0.8] * 120, "t": time.time()}
    pl.show_speech()
    page.reload()                                          # full navigation mid-sentence
    pl.wait_until(time.time() + 1.0)
    assert page.locator("#dsov .sub").inner_text() == "Phrase en cours"


def test_custom_avatar_ids_are_prefixed(tmp_path):
    from demostudio.render import load_avatar
    (tmp_path / "a.svg").write_text('<svg><defs><clipPath id="c"/></defs><g id="mF" clip-path="url(#c)"/></svg>')
    svg = load_avatar({"avatar_svg": "a.svg"}, tmp_path)
    assert 'id="dsav-mF"' in svg and "url(#dsav-c)" in svg and 'id="mF"' not in svg


def test_custom_avatar_without_ids_stays_static(chromium_ok, mock_url, tmp_path):
    from playwright.sync_api import sync_playwright
    (tmp_path / "a.svg").write_text('<svg viewBox="0 0 10 10"><circle cx="5" cy="5" r="4" fill="red"/></svg>')
    cfg = dict(scenario.DEFAULTS, avatar_svg="a.svg")
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True); pg = b.new_page(); errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.add_init_script(overlay_script(cfg, tmp_path))
        pg.goto(mock_url + "/catalog"); pg.wait_for_function("window.__demo && window.__demo.ready()")
        pg.evaluate("__demo.speak([1,1,1], 30, 0)"); pg.wait_for_timeout(300)
        assert errors == [] and pg.locator("#dsov .av circle").count() == 1
        b.close()


def test_default_avatar_has_animation_ids():
    from demostudio.render import AVATAR_IDS, load_avatar
    svg = load_avatar(dict(scenario.DEFAULTS))
    assert all(f'id="dsav-{i}"' in svg for i in AVATAR_IDS)
