"""Rendering: plays the scenario in the browser at the pace of the voice and captures the screen.

Capture uses the Chromium/Edge CDP screencast: every frame comes with its exact timestamp,
so audio lines up without guesswork, and Playwright's extra video binary is not needed
(one download fewer behind a corporate proxy).
"""
from __future__ import annotations

import base64
import html
import json
import re
import time
from pathlib import Path

from . import scenario, tts
from .browser import launch

HERE = Path(__file__).parent


AVATAR_IDS = ("headG", "lidL", "lidR", "lashL", "lashR", "mF", "mClip", "mT", "mTo", "mL", "mU", "dL", "dR")


def load_avatar(cfg: dict, root: Path | None = None) -> str:
    """Default avatar, or the one from config.avatar_svg. Ids are prefixed so they never clash with the page."""
    custom = cfg.get("avatar_svg")
    path = ((root or Path.cwd()) / custom).resolve() if custom else HERE / "avatar.svg"
    if not path.exists():
        raise scenario.ScenarioError(f"avatar introuvable : {path}")
    svg = path.read_text(encoding="utf-8")
    if "dsav-" not in svg:
        for i in set(re.findall(r'id="([A-Za-z][\w-]*)"', svg)):
            svg = svg.replace(f'id="{i}"', f'id="dsav-{i}"').replace(f"url(#{i})", f"url(#dsav-{i})").replace(f'href="#{i}"', f'href="#dsav-{i}"')
    return svg


def overlay_script(cfg: dict, root: Path | None = None) -> str:
    js = (HERE / "overlay.js").read_text(encoding="utf-8")
    svg = load_avatar(cfg, root)
    opts = {"avatar": bool(cfg["avatar"]), "avatarSize": int(cfg["avatar_size"]),
            "subtitles": bool(cfg["subtitles"]), "notice": cfg.get("notice") or ""}
    return js.replace("__AVATAR_SVG__", json.dumps(svg)).replace("__OPTS__", json.dumps(opts))


def slide_url(scn: dict, target: str, work: Path) -> str:
    path = (scn["dir"] / target).resolve()
    if not path.exists():
        raise scenario.ScenarioError(f"slide introuvable : {path}")
    if path.suffix.lower() in (".html", ".htm"):
        return path.as_uri()
    page = work / f"slide-{path.stem}.html"
    page.write_text(
        "<!doctype html><meta charset=utf-8><style>html,body{margin:0;height:100%;background:#111;display:grid;place-items:center}"
        f"img{{max-width:100%;max-height:100%}}</style><img src=\"{html.escape(path.as_uri())}\">", encoding="utf-8")
    return page.as_uri()


class Player:
    def __init__(self, scn: dict, page, log=print):
        self.scn, self.cfg, self.page, self.log = scn, scn["config"], page, log
        self.navs = 0
        page.on("framenavigated", lambda f: self._nav(f))
        self.say = None  # {text, env, t}
        self.shown_navs = 0

    def _nav(self, f):
        if f == self.page.main_frame:
            self.navs += 1

    def ensure_overlay(self):
        self.page.wait_for_load_state("domcontentloaded")
        self.page.wait_for_function("window.__demo && window.__demo.ready()", timeout=10000)

    def show_speech(self):
        """(Re)apply subtitle and mouth animation, offset by the time already elapsed (needed after a navigation)."""
        if not self.say:
            return
        off = (time.time() - self.say["t"]) * 1000
        self.shown_navs = self.navs
        self.page.evaluate("([t,e,f,o]) => { __demo.subtitle(t); __demo.speak(e,f,o) }",
                           [self.say["text"], self.say["env"], tts.ENV_FPS, off])

    def locate(self, sel: str, i: int):
        loc = self.page.locator(sel).first
        try:
            loc.wait_for(state="visible")
        except Exception:
            raise scenario.ScenarioError(f"étape {i} : élément introuvable « {sel} »") from None
        loc.scroll_into_view_if_needed()
        box = loc.bounding_box()
        return loc, box

    def point(self, box, click=False):
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.page.evaluate("([x,y]) => __demo.moveTo(x,y,650)", [x, y])
        if click:
            self.page.evaluate("([x,y]) => __demo.click(x,y)", [x, y])
            self.page.wait_for_timeout(120)

    def act(self, act: str, arg, i: int):
        p = self.page
        if act == "click":
            loc, box = self.locate(arg, i); self.point(box, click=True); loc.click()
        elif act == "hover":
            loc, box = self.locate(arg, i); self.point(box); loc.hover()
        elif act == "highlight":
            loc, box = self.locate(arg, i)
            p.evaluate("r => __demo.highlight(r)", box)   # box first, right when the sentence mentions it
            self.point(box)
        elif act == "fill":
            loc, box = self.locate(arg["selector"], i); self.point(box, click=True)
            loc.click(); loc.fill(""); loc.press_sequentially(str(arg["text"]), delay=45)
        elif act == "press":
            if arg.get("selector"):
                loc, _ = self.locate(arg["selector"], i); loc.press(arg["key"])
            else:
                p.keyboard.press(arg["key"])
        elif act == "scroll":
            dy = int(arg); steps = max(1, abs(dy) // 60)
            for _ in range(steps):
                p.mouse.wheel(0, dy / steps); p.wait_for_timeout(16)

    def wait_until(self, t_end: float):
        while True:
            # new page since last display (click, reload): restore subtitle and mouth
            if self.say and self.navs != self.shown_navs:
                try:
                    self.ensure_overlay(); self.show_speech()
                except Exception:
                    pass
            left = t_end - time.time()
            if left <= 0:
                return
            self.page.wait_for_timeout(min(200, left * 1000))

    def run(self, voices, work: Path, timeline: list):
        steps = self.scn["steps"]
        for i, (step, v) in enumerate(zip(steps, voices), 1):
            act, arg = scenario.action_of(step)
            self.log(f"  étape {i:>2}/{len(steps)} {act or 'say'} {'' if arg is None else str(arg)[:60]}")
            self.page.evaluate("() => { __demo.highlight(null); __demo.subtitle('') }")
            if act in ("goto", "slide"):
                url = scenario.resolve_url(self.cfg, arg) if act == "goto" else slide_url(self.scn, arg, work)
                self.page.goto(url, wait_until="load")
                self.ensure_overlay()
                self.page.wait_for_timeout(350)
            t0 = time.time()
            self.say = {"text": v["text"], "env": v["env"], "t": t0} if v else None
            if v:
                timeline.append({"t": t0, "wav": v["wav"], "dur": v["dur"], "text": v["text"]})
                self.show_speech()
            if act == "wait":
                self.page.wait_for_timeout(float(arg) * 1000)
            t_hold = 0.0
            if act not in (None, "goto", "slide", "wait"):
                self.page.wait_for_timeout(self.cfg["action_at"] * 1000)
                self.act(act, arg, i)
                t_hold = time.time() + float(self.cfg["hold"])   # keep the action's effect on screen for a minimum time
            dur = v["dur"] if v else 0.6
            self.wait_until(max(t0 + dur + float(step.get("pause", self.cfg["pause"])), t_hold))
            self.say = None
            self.page.evaluate("() => __demo.silence()")


def render(scn: dict, headless: bool | None = None, log=print) -> dict:
    from playwright.sync_api import sync_playwright

    from . import mux

    cfg = scn["config"]
    out_dir = (scn["dir"] / cfg["output"]).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
    work = (scn["dir"] / ".demo-cache" / "render").resolve()
    frames_dir = work / "frames"
    if frames_dir.exists():
        for f in frames_dir.iterdir():
            f.unlink()
    frames_dir.mkdir(parents=True, exist_ok=True)

    log("1/3 voix")
    voices = tts.synth_steps(scn, log)
    log("2/3 capture")
    frames, timeline = [], []
    with sync_playwright() as p:
        browser, ctx = launch(p, scn, headless=headless)
        ctx.add_init_script(overlay_script(cfg, scn["dir"]))
        page = ctx.new_page()
        page.goto("about:blank")
        cdp = ctx.new_cdp_session(page)

        def on_frame(prm):
            path = frames_dir / f"{len(frames):06d}.jpg"
            path.write_bytes(base64.b64decode(prm["data"]))
            frames.append((prm["metadata"]["timestamp"], path))
            try:
                cdp.send("Page.screencastFrameAck", {"sessionId": prm["sessionId"]})
            except Exception:
                pass

        cdp.on("Page.screencastFrame", on_frame)
        vp = cfg["viewport"]
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85,
                                          "maxWidth": vp["width"], "maxHeight": vp["height"], "everyNthFrame": 2})
        try:
            Player(scn, page, log).run(voices, work, timeline)
            page.wait_for_timeout(800)
        finally:
            try:
                cdp.send("Page.stopScreencast")
            except Exception:
                pass
            browser.close()
    if not frames:
        raise RuntimeError("aucune image capturée")
    log(f"3/3 montage ({len(frames)} images)")
    name = scn["path"].stem
    return mux.build(frames, timeline, out_dir / f"{name}.mp4", out_dir / f"{name}.srt", work, log)
