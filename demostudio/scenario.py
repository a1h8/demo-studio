"""Loading, validating and writing scenarios (version-controlled YAML files)."""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

ACTIONS = ("goto", "slide", "click", "fill", "press", "hover", "highlight", "scroll", "wait")

DEFAULTS = {
    "base_url": "",
    "viewport": {"width": 1440, "height": 900},
    "browser": {"channel": "chromium", "executable": None, "headless": True, "ignore_https_errors": False},
    "auth_state": ".auth/state.json",
    "voice": {"engine": "kokoro", "voice": "af_heart", "lang": "en-us", "speed": 1.0, "model_dir": "models"},
    "locale": "en-US",
    "avatar": True,
    "avatar_size": 150,
    "avatar_svg": None,  # your own avatar (SVG), see README
    "subtitles": True,
    "notice": "Synthetic voice",
    "pause": 0.5,        # silence after each sentence (s)
    "action_at": 0.4,    # delay between sentence start and action (s)
    "hold": 0.8,         # minimum on-screen time after an action (s)
    "timeout": 15,       # max wait for an element (s)
    "output": "out",
}


class ScenarioError(ValueError):
    pass


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def action_of(step: dict) -> tuple[str | None, object]:
    found = [a for a in ACTIONS if a in step]
    if len(found) > 1:
        raise ScenarioError(f"a step can have only one action, found: {', '.join(found)}")
    return (found[0], step[found[0]]) if found else (None, None)


def load(path: str | Path) -> dict:
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cfg = _merge(DEFAULTS, data.get("config") or {})
    steps = data.get("steps") or []
    for i, s in enumerate(steps, 1):
        if not isinstance(s, dict):
            raise ScenarioError(f"step {i}: invalid format")
        try:
            act, arg = action_of(s)
        except ScenarioError as e:
            raise ScenarioError(f"step {i}: {e}") from None
        if act is None and not s.get("say"):
            raise ScenarioError(f"step {i}: neither action nor text")
        if act == "fill" and not (isinstance(arg, dict) and "selector" in arg and "text" in arg):
            raise ScenarioError(f"step {i}: fill expects {{selector, text}}")
        if act == "press" and not (isinstance(arg, dict) and "key" in arg):
            raise ScenarioError(f"step {i}: press expects {{selector, key}}")
    return {"title": data.get("title") or path.stem, "config": cfg, "raw_config": data.get("config") or {},
            "steps": steps, "path": path, "dir": path.parent}


def resolve_url(cfg: dict, target: str) -> str:
    if target.startswith(("http://", "https://", "file://", "about:")):
        return target
    base = cfg.get("base_url") or ""
    if not base:
        raise ScenarioError(f"relative URL \"{target}\" without base_url in config")
    if base.endswith("#"):
        return base + target
    return base.rstrip("/") + "/" + target.lstrip("/")


def relative_to_base(cfg: dict, url: str) -> str:
    base = cfg.get("base_url") or ""
    if base and url.startswith(base):
        return "/" + url[len(base):].lstrip("/")
    return url


def write(path: str | Path, title: str, config: dict, steps: list[dict]) -> None:
    head = (
        "# Demo scenario: each step = one sentence (say) + at most one action.\n"
        "# Actions: goto, slide, click, fill, press, hover, highlight, scroll, wait.\n"
        "# Selectors are Playwright selectors (text=\"…\", [data-testid=\"…\"], css…).\n"
    )
    body = yaml.safe_dump({"title": title, "config": config, "steps": steps},
                          allow_unicode=True, sort_keys=False, width=110)
    Path(path).write_text(head + body, encoding="utf-8")
