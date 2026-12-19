"""Browser launch: Playwright's Chromium, or the Edge / Chrome already installed on the machine."""
from __future__ import annotations

from pathlib import Path


def launch(p, scn: dict, headless: bool | None = None):
    cfg = scn["config"]
    b = cfg["browser"]
    opts = {"headless": b.get("headless", True) if headless is None else headless}
    if b.get("executable"):
        opts["executable_path"] = b["executable"]
    elif b.get("channel") and b["channel"] != "chromium":
        opts["channel"] = b["channel"]          # "msedge" or "chrome": no browser to download
    browser = p.chromium.launch(**opts)
    state = auth_path(scn)
    ctx = browser.new_context(
        viewport=cfg["viewport"],
        device_scale_factor=1,
        storage_state=str(state) if state.exists() else None,
        ignore_https_errors=bool(b.get("ignore_https_errors")),
        locale=cfg.get("locale", "en-US"),
    )
    ctx.set_default_timeout(cfg["timeout"] * 1000)
    return browser, ctx


def auth_path(scn: dict) -> Path:
    return (scn["dir"] / scn["config"]["auth_state"]).resolve()


def save_auth(ctx, scn: dict) -> Path:
    path = auth_path(scn)
    path.parent.mkdir(parents=True, exist_ok=True)
    ctx.storage_state(path=str(path))
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path
