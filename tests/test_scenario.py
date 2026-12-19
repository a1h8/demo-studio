import pytest

from demostudio import scenario


def test_defaults_merged(write_scn):
    scn = scenario.load(write_scn({"viewport": {"width": 800}}, [{"say": "Bonjour"}]))
    cfg = scn["config"]
    assert cfg["viewport"] == {"width": 800, "height": 900}      # deep merge
    assert cfg["voice"]["engine"] == "kokoro"
    assert scn["raw_config"] == {"viewport": {"width": 800}}      # user config left untouched


@pytest.mark.parametrize("step,msg", [
    ({"click": "a", "goto": "/x", "say": "s"}, "only one action"),
    ({}, "neither action nor text"),
    ({"fill": "input", "say": "s"}, "fill expects"),
    ({"press": {"selector": "x"}}, "press expects"),
    ("not a dict", "invalid format"),
])
def test_invalid_steps(write_scn, step, msg):
    with pytest.raises(scenario.ScenarioError) as e:
        scenario.load(write_scn({}, [step]))
    assert "step 1" in str(e.value)
    if msg != "only one action":
        assert msg in str(e.value)


def test_action_only_or_say_only_are_valid(write_scn):
    scn = scenario.load(write_scn({}, [{"say": "seul"}, {"wait": 1}, {"click": "text=OK", "say": ""}]))
    assert [scenario.action_of(s)[0] for s in scn["steps"]] == [None, "wait", "click"]


@pytest.mark.parametrize("base,target,expected", [
    ("https://bs.local", "/catalog", "https://bs.local/catalog"),
    ("https://bs.local/", "catalog", "https://bs.local/catalog"),
    ("http://h/index.html#", "/catalog", "http://h/index.html#/catalog"),
    ("https://bs.local", "https://autre/x", "https://autre/x"),
    ("", "file:///tmp/a.html", "file:///tmp/a.html"),
])
def test_resolve_url(base, target, expected):
    assert scenario.resolve_url({"base_url": base}, target) == expected


def test_resolve_relative_without_base_fails():
    with pytest.raises(scenario.ScenarioError):
        scenario.resolve_url({"base_url": ""}, "/catalog")


@pytest.mark.parametrize("base,url", [
    ("https://bs.local", "https://bs.local/catalog/default/component/x"),
    ("http://h/index.html#", "http://h/index.html#/docs"),
])
def test_relative_roundtrip(base, url):
    cfg = {"base_url": base}
    rel = scenario.relative_to_base(cfg, url)
    assert rel.startswith("/")
    assert scenario.resolve_url(cfg, rel) == url


def test_relative_keeps_foreign_url():
    assert scenario.relative_to_base({"base_url": "https://bs"}, "https://sso/login") == "https://sso/login"


def test_write_then_load(tmp_path):
    p = tmp_path / "s.yaml"
    steps = [{"goto": "/catalog", "say": "Here's a café, « quotes »"}, {"fill": {"selector": "input", "text": "x"}, "say": ""}]
    scenario.write(p, "Titre", {"base_url": "https://bs"}, steps)
    scn = scenario.load(p)
    assert scn["steps"] == steps and scn["title"] == "Titre"
    assert p.read_text(encoding="utf-8").startswith("# Demo scenario")
