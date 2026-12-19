import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from demostudio import scenario
from demostudio.render import render

pytestmark = pytest.mark.browser
SLIDE = Path(__file__).resolve().parents[1] / "examples" / "slides" / "intro.html"


def duration(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(p)],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def frame_at(mp4, t, dest):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(t), "-i", str(mp4), "-frames:v", "1", str(dest)], check=True)
    return np.asarray(Image.open(dest).convert("RGB")).astype(int)


def test_end_to_end_on_mock(chromium_ok, mock_url, write_scn, fake_tts, tmp_path):
    shutil.copy(SLIDE, tmp_path / "intro.html")
    steps = [
        {"slide": "intro.html", "say": "Demo introduction."},
        {"goto": "/catalog", "say": "Here is the component catalog."},
        {"fill": {"selector": 'input[placeholder="Filter"]', "text": "check"}, "say": "Je filtre."},
        {"highlight": '[data-testid="row-checkout-api"]', "say": "This row is highlighted during the sentence."},
        {"click": 'text="checkout-api"', "say": "Opening the component."},
        {"scroll": 200},
        {"wait": 0.5},
    ]
    p = write_scn({"base_url": mock_url, "viewport": {"width": 960, "height": 600}}, steps)
    res = render(scenario.load(p), log=lambda *a: None)

    assert res["mp4"].exists() and res["srt"].exists()
    says = [s for s in steps if s.get("say")]
    assert res["srt"].read_text(encoding="utf-8").count("-->") == len(says)
    assert abs(duration(res["mp4"]) - res["duration"]) < 0.3

    # during the highlight sentence, the overlay's pink box is on screen
    lines = res["srt"].read_text(encoding="utf-8").split("\n\n")
    hl = next(b for b in lines if "highlighted" in b).split("\n")[1].split(" --> ")[1]
    h, m, s = hl.replace(",", ".").split(":"); t_end = int(h) * 3600 + int(m) * 60 + float(s)
    # even if the sentence is shorter than the action, the box stays visible right after (hold)
    img = frame_at(res["mp4"], t_end + 0.2, tmp_path / "f.png")
    pink = (abs(img[..., 0] - 0xE0) < 30) & (img[..., 1] < 60) & (abs(img[..., 2] - 0x5F) < 40)
    assert pink.sum() > 300


def test_missing_selector_fails_fast_with_step_number(chromium_ok, mock_url, write_scn, fake_tts):
    p = write_scn({"base_url": mock_url, "timeout": 2}, [{"goto": "/catalog"}, {"click": "text=does-not-exist", "say": "x"}])
    with pytest.raises(scenario.ScenarioError) as e:
        render(scenario.load(p), log=lambda *a: None)
    assert "step 2" in str(e.value) and "does-not-exist" in str(e.value)


def test_image_slide(chromium_ok, write_scn, fake_tts, tmp_path):
    Image.new("RGB", (800, 450), (11, 31, 75)).save(tmp_path / "architecture.png")
    p = write_scn({"avatar": False, "viewport": {"width": 800, "height": 500}}, [{"slide": "architecture.png", "say": "The diagram."}])
    res = render(scenario.load(p), log=lambda *a: None)
    img = frame_at(res["mp4"], 0.6, tmp_path / "s.png")
    assert (np.abs(img - [11, 31, 75]).sum(axis=2) < 40).mean() > 0.3
