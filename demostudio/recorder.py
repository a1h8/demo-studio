"""Navigation recorder: you browse the app, it writes the scenario steps.

Click → click; Alt+click → highlight (the element is not activated); typing → fill;
Enter → press; URL change not caused by a click → goto.
Password fields are never recorded.
"""
from __future__ import annotations

import time

from . import scenario

RECORD_JS = r"""
(() => {
  if (window.__dsrec) return; window.__dsrec = 1;
  const q = s => JSON.stringify(s);
  const txt = el => (el.innerText || el.value || '').replace(/\s+/g, ' ').trim();
  const unique = s => { try { return document.querySelectorAll(s).length === 1 } catch { return false } };
  function cssPath(el) {
    const parts = [];
    while (el && el.nodeType === 1 && parts.length < 5) {
      let p = el.tagName.toLowerCase();
      if (el.id && !/\d{3,}|:/.test(el.id)) { parts.unshift('#' + CSS.escape(el.id)); break }
      const sib = el.parentElement ? [...el.parentElement.children].filter(c => c.tagName === el.tagName) : [];
      if (sib.length > 1) p += `:nth-of-type(${sib.indexOf(el) + 1})`;
      parts.unshift(p); el = el.parentElement;
    }
    return parts.join(' > ');
  }
  function selector(el) {
    const own = el.dataset && el.dataset.testid;
    if (own && unique(`[data-testid=${q(own)}]`)) return `[data-testid=${q(own)}]`;
    const interactive = el.matches('a,button,[role=button],[role=tab],[role=link],[role=menuitem],[role=option]');
    const tid = el.closest('[data-testid]');
    if (tid && !interactive && unique(`[data-testid=${q(tid.dataset.testid)}]`)) return `[data-testid=${q(tid.dataset.testid)}]`;
    if (el.matches('input,textarea,select')) {
      for (const a of ['name', 'placeholder', 'aria-label'])
        if (el.getAttribute(a)) { const s = `${el.tagName.toLowerCase()}[${a}=${q(el.getAttribute(a))}]`; if (unique(s)) return s }
    }
    const t = txt(el);
    if (t && t.length <= 60 && !t.includes('"')) {
      const n = [...document.querySelectorAll(el.tagName)].filter(x => txt(x) === t).length;
      if (n === 1) return `text=${q(t)}`;
    }
    const al = el.getAttribute('aria-label');
    if (al && unique(`[aria-label=${q(al)}]`)) return `[aria-label=${q(al)}]`;
    return cssPath(el);
  }
  const target = e => e.target.closest('a,button,[role=button],[role=tab],[role=link],[role=menuitem],[role=option],input,select,textarea,label,th,td,li,h1,h2,h3,[data-testid]') || e.target;
  const sent = new WeakMap();
  const emit = ev => window.__dsEvent && window.__dsEvent(ev);
  document.addEventListener('click', e => {
    const el = target(e);
    if (e.altKey) { e.preventDefault(); e.stopPropagation(); emit({ type: 'highlight', selector: selector(el) }); return }
    if (el.matches('input:not([type=checkbox]):not([type=radio]):not([type=submit]),textarea')) return; // the fill step will cover it
    emit({ type: 'click', selector: selector(el) });
  }, true);
  const fill = el => {
    if (el.type === 'password') { emit({ type: 'note', text: 'champ mot de passe ignoré' }); return }
    if (sent.get(el) === el.value) return;
    sent.set(el, el.value); emit({ type: 'fill', selector: selector(el), text: el.value });
  };
  document.addEventListener('change', e => { if (e.target.matches('input,textarea')) fill(e.target) }, true);
  document.addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.target.matches('input')) { fill(e.target); emit({ type: 'press', selector: selector(e.target), key: 'Enter' }) }
  }, true);
})();
"""


class Recorder:
    def __init__(self, scn: dict, log=print):
        self.scn, self.cfg, self.log = scn, scn["config"], log
        self.steps: list[dict] = []
        self.last_click = 0.0
        self.last_url = None

    def attach(self, ctx, page):
        ctx.expose_function("__dsEvent", self._on_event)
        ctx.add_init_script(RECORD_JS)
        page.on("framenavigated", lambda f: self._on_nav(page, f))

    def _add(self, step: dict, label: str):
        step["say"] = ""
        self.steps.append(step)
        self.log(f"  + {len(self.steps):>2} {label}")

    def _on_event(self, ev: dict):
        t = ev.get("type")
        if t == "click":
            self.last_click = time.time()
            self._add({"click": ev["selector"]}, f"click     {ev['selector']}")
        elif t == "highlight":
            self._add({"highlight": ev["selector"]}, f"highlight {ev['selector']}")
        elif t == "fill":
            self._add({"fill": {"selector": ev["selector"], "text": ev["text"]}}, f"fill      {ev['selector']}")
        elif t == "press":
            self.last_click = time.time()
            self._add({"press": {"selector": ev["selector"], "key": ev["key"]}}, f"press     {ev['key']}")
        elif t == "note":
            self.log(f"  ! {ev['text']}")

    def _on_nav(self, page, frame):
        if frame != page.main_frame:
            return
        url = frame.url
        if url == self.last_url or url.startswith(("about:", "data:")):
            return
        self.last_url = url
        if time.time() - self.last_click < 2.0:
            return  # navigation caused by the previous click
        self._add({"goto": scenario.relative_to_base(self.cfg, url)}, f"goto      {url}")


def record(scn: dict, start: str | None, out_path, log=print) -> int:
    from playwright.sync_api import sync_playwright

    from .browser import launch, save_auth

    rec = Recorder(scn, log)
    with sync_playwright() as p:
        browser, ctx = launch(p, scn, headless=False)
        page = ctx.new_page()
        rec.attach(ctx, page)
        page.goto(scenario.resolve_url(scn["config"], start or "/"))
        log("Enregistrement en cours. Navigue dans le navigateur ; Alt+clic pour surligner.\n"
            "Ferme la fenêtre ou fais Ctrl+C ici pour terminer.")
        try:
            while browser.is_connected() and not page.is_closed():
                page.wait_for_timeout(300)
        except KeyboardInterrupt:
            pass
        except Exception:
            pass  # window closed while waiting
        try:
            save_auth(ctx, scn)
            browser.close()
        except Exception:
            pass
    steps = scn["steps"] + rec.steps
    scenario.write(out_path, scn["title"], scn["raw_config"], steps)
    return len(rec.steps)
