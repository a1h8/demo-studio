#!/usr/bin/env python3
"""demo-studio — replayable demo videos for web apps and slides.

  python demo.py models                      download the Kokoro voice model (once)
  python demo.py login  demo.yaml            open the browser, sign in (SSO), the session is kept
  python demo.py record demo.yaml [--start /catalog]
                                             browse; your actions are appended as steps
  python demo.py voice  demo.yaml            synthesize the voice only (listen to out/<name>-voix.wav)
  python demo.py render demo.yaml [--headed] produce out/<name>.mp4 and out/<name>.srt
"""
import argparse
import sys
from pathlib import Path

from demostudio import scenario, tts


def cmd_models(a):
    tts.download_models(Path(a.dir), a.mirror)


def cmd_login(a):
    from playwright.sync_api import sync_playwright
    from demostudio.browser import launch, save_auth
    scn = scenario.load(a.scenario)
    with sync_playwright() as p:
        browser, ctx = launch(p, scn, headless=False)
        page = ctx.new_page()
        page.goto(scenario.resolve_url(scn["config"], a.start or "/"))
        input("Connecte-toi dans le navigateur, puis appuie sur Entrée ici… ")
        path = save_auth(ctx, scn)
        browser.close()
    print(f"Session enregistrée : {path} (à ne jamais committer)")


def cmd_record(a):
    from demostudio.recorder import record
    path = Path(a.scenario)
    if not path.exists():
        if not a.base_url:
            sys.exit("Nouveau scénario : précise --base-url (ex. https://app.example.com)")
        scenario.write(path, path.stem, {"base_url": a.base_url}, [])
    scn = scenario.load(path)
    n = record(scn, a.start, path)
    print(f"{n} étape(s) ajoutée(s) à {path}. Écris maintenant les phrases (say) puis lance render.")


def cmd_voice(a):
    import numpy as np, soundfile as sf
    scn = scenario.load(a.scenario)
    voices = [v for v in tts.synth_steps(scn) if v]
    if not voices:
        sys.exit("Aucune phrase (say) dans le scénario.")
    sr = voices[0]["sr"]; gap = np.zeros(int(sr * 0.5), dtype=np.float32)
    parts = []
    for v in voices:
        parts += [sf.read(v["wav"], dtype="float32")[0], gap]
    out = (scn["dir"] / scn["config"]["output"]); out.mkdir(parents=True, exist_ok=True)
    f = out / f"{scn['path'].stem}-voix.wav"; sf.write(f, np.concatenate(parts), sr)
    total = sum(v["dur"] for v in voices)
    print(f"{len(voices)} phrases, {total:.1f} s de voix → {f}")


def cmd_render(a):
    from demostudio.render import render
    scn = scenario.load(a.scenario)
    render(scn, headless=False if a.headed else None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("models"); s.add_argument("--dir", default="models"); s.add_argument("--mirror", help="miroir interne (dépôt d'artefacts)"); s.set_defaults(f=cmd_models)
    s = sub.add_parser("login"); s.add_argument("scenario"); s.add_argument("--start"); s.set_defaults(f=cmd_login)
    s = sub.add_parser("record"); s.add_argument("scenario"); s.add_argument("--start"); s.add_argument("--base-url"); s.set_defaults(f=cmd_record)
    s = sub.add_parser("voice"); s.add_argument("scenario"); s.set_defaults(f=cmd_voice)
    s = sub.add_parser("render"); s.add_argument("scenario"); s.add_argument("--headed", action="store_true"); s.set_defaults(f=cmd_render)
    a = ap.parse_args()
    try:
        a.f(a)
    except (scenario.ScenarioError, tts.TTSError) as e:
        sys.exit(f"Erreur : {e}")


if __name__ == "__main__":
    main()
