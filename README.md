# demo-studio

**Replayable** demo videos for any web application, and for slides: a version-controlled YAML scenario, a local text-to-speech voice, a driven browser, an MP4 at the end. When the application changes, run it again and the video regenerates.

```
scenario.yaml ──► voice (Kokoro, local) ──► browser driven at the pace of the speech ──► MP4 + SRT
                     │ duration + audio envelope     │ cursor, highlight, subtitles, avatar
                     └──────────── avatar lip-sync driven by the real audio signal ┘
```

Everything is free, open source, and runs offline once installed. Nothing is sent to the cloud.

## Install (once)

Requirements: Python 3.10+, ffmpeg on the PATH, Edge or Chrome installed.

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python demo.py models                                   # ~350 MB: Kokoro model + voices
```

Behind a corporate proxy:

- **pip**: use your PyPI mirror (`pip install -i https://<mirror>/simple -r requirements.txt`).
- **Kokoro model**: upload the two files (`kokoro-v1.0.onnx`, `voices-v1.0.bin`) to your artifact repository, then run `python demo.py models --mirror https://<artifacts>/kokoro`.
- **Browser**: nothing to download with `browser: {channel: msedge}` (or `chrome`). Capture uses the Chromium/Edge screencast, not Playwright's video binary.

## The 4 commands

| Command | What it does |
|---|---|
| `python demo.py login demo.yaml` | Opens the browser, you sign in (SSO), the session is kept in `.auth/state.json` |
| `python demo.py record demo.yaml --start /catalog` | You browse the application; every click, input or page change becomes a step. **Alt+click** = highlight without clicking |
| `python demo.py voice demo.yaml` | Synthesizes the voice only, to check pronunciation (`out/demo-voice.wav`) |
| `python demo.py render demo.yaml` | Produces `out/demo.mp4` and `out/demo.srt`. Add `--headed` to watch the run live |

Typical flow: `login` → `record` → write the sentences (`say`) in the YAML → `voice` → `render`.

## The scenario

```yaml
title: Discover the catalog
config:
  base_url: https://app.example.com
  browser: {channel: msedge}
  voice: {engine: kokoro, voice: af_heart, lang: en-us, speed: 1.0}
  notice: Synthetic voice
steps:
  - slide: slides/intro.html            # or an image: slides/architecture.png
    say: Welcome…
  - goto: /catalog
    say: Here is the catalog…
  - fill: {selector: 'input[placeholder="Filter"]', text: checkout}
    say: Let's look for everything related to checkout.
  - highlight: '[data-testid="about-card"]'
    say: This is the component's identity card.
  - click: text="CI/CD"
    say: And the status of the latest pipelines.
    pause: 1.2                          # silence after the sentence (default 0.5 s)
```

Actions: `goto`, `slide`, `click`, `fill`, `press` (`{selector, key}`), `hover`, `highlight`, `scroll` (pixels), `wait` (seconds). At most one action per step. The action starts 0.4 s after the sentence begins (`action_at`), and the step lasts as long as the sentence.

Useful `config` options: `viewport`, `locale`, `avatar` (true/false), `avatar_size`, `avatar_svg`, `subtitles`, `notice`, `pause`, `action_at`, `hold` (minimum on-screen time after an action, 0.8 s), `timeout`, `output`.

### Voices

| Engine | Config | Notes |
|---|---|---|
| Kokoro (default) | `{engine: kokoro, voice: af_heart, lang: en-us}` | Natural, fast on CPU. Other voices: `af_bella`, `am_adam`, `bf_emma`… |
| Kokoro, French | `{engine: kokoro, voice: ff_siwis, lang: fr-fr}` | |
| Piper | `{engine: piper, model: voices/en_US-xxx.onnx}` | Very light |
| espeak-ng | `{engine: espeak, voice: en}` | Robotic, handy for testing |

## Your own avatar

The default avatar is a generic character. To use your own: `avatar_svg: my-avatar.svg` in `config` (path relative to the scenario), or `avatar: false` for none.

For the mouth and eyes to move, the SVG must reuse the ids of `demostudio/avatar.svg`: `headG` (head), `lidL`/`lidR` and `lashL`/`lashR` (eyelids), `mF`, `mClip`, `mT`, `mTo`, `mL`, `mU`, `dL`, `dR` (mouth). The easiest way is to copy the default avatar and redraw the rest. Without these ids the avatar is still shown, just static. Ids are prefixed automatically so they never clash with the page.

## Try it on the mock app

```bash
cd examples/mock-app && python -m http.server 8765 &
cd .. && python ../demo.py render catalog.yaml
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest                    # ~40 s, no voice model or real application needed
python -m pytest -m "not browser"   # fast tests only, no browser
```

What the suite covers:

- **Scenario**: step validation, config merging, URL building and inversion, YAML round trip.
- **Voice**: lip-sync envelope, cache (a sentence is synthesized once, then again only if the voice changes), error messages. A fake voice replaces Kokoro.
- **Muxing**: audio starts at the right time (within 20 ms), even dimensions for H.264, SRT subtitles.
- **Overlay**: no JS errors, page clicks not captured, mouth follows the audio then returns to rest, subtitles as plain text, cursor kept and sentence restored after a page reload, custom avatars.
- **Recorder**: full navigation, Alt+click has no effect on the page, unique selectors, Enter recorded once, passwords never recorded.
- **End-to-end render** on the mock app: consistent MP4 and SRT, highlight box visible on screen, clear error with the step number when a selector matches nothing, image slides.

GitHub Actions (`.github/workflows/tests.yml`) runs the suite on every push.

## Things to watch

- **`.auth/state.json` holds your SSO session**: never commit it (already in `.gitignore`); regenerate it with `login` when it expires.
- **Videos show your application**: treat them with the same confidentiality as the application itself.
- **"Synthetic voice" notice** shown bottom left: keep it, for transparency.
- **Selectors**: the recorder prefers `data-testid`, then visible text, then `aria-label`, then a CSS path. A CSS path breaks at the first UI change: replace it by hand with a stable selector.
- **New tabs**: capture follows a single tab. A link that opens a new tab won't show up: use `goto` to its URL.
- **Password fields**: never recorded.

## Licenses

- Code: MIT (see `LICENSE`).
- Kokoro-82M: Apache 2.0. kokoro-onnx: MIT.
- French voice `ff_siwis`: derived from the SIWIS database (Idiap), CC BY 4.0. Credit "Voice: SIWIS French Speech Synthesis Database, Idiap" at the end of the video or in its description.
- Playwright: Apache 2.0. ffmpeg: LGPL/GPL depending on the build, used as an external tool.
