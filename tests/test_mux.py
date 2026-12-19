import json
import subprocess

import numpy as np
import pytest
import soundfile as sf
from PIL import Image

from demostudio import mux


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return {s["codec_type"]: s for s in json.loads(out)["streams"]}


def test_build_aligns_audio_and_video(tmp_path):
    t0 = 1_700_000_000.0
    frames = []
    for i in range(20):                                   # 2 s of irregular frames
        p = tmp_path / f"{i:03d}.jpg"
        Image.new("RGB", (321, 201), (i * 12, 80, 160)).save(p)   # odd size: muxing must make it even
        frames.append((t0 + i * 0.1 + (0.03 if i % 3 else 0), p))
    sr = 24000
    wav = tmp_path / "a.wav"
    sf.write(wav, (0.3 * np.sin(np.arange(sr // 2) / 4)).astype(np.float32), sr)   # 0.5 s
    timeline = [{"t": t0 + 1.0, "wav": wav, "dur": 0.5, "text": "Bonjour, l'équipe"}]
    res = mux.build(frames, timeline, tmp_path / "o.mp4", tmp_path / "o.srt", tmp_path, log=lambda *a: None)

    s = probe(res["mp4"])
    assert s["video"]["width"] % 2 == 0 and s["video"]["height"] % 2 == 0
    assert float(s["video"]["duration"]) == pytest.approx(2.5, abs=0.15)

    nar, r = sf.read(tmp_path / "narration.wav")
    first = np.argmax(np.abs(nar) > 0.01) / r              # audio starts at t0 + 1 s
    assert first == pytest.approx(1.0, abs=0.02)

    srt = res["srt"].read_text(encoding="utf-8")
    assert "00:00:01,000 --> 00:00:01,500" in srt and "Bonjour, l'équipe" in srt


def test_srt_time_format():
    assert mux._srt_time(3725.0426) == "01:02:05,043"
