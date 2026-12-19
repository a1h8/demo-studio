"""Shared fixtures: mock developer portal served locally, fake voice, temporary scenarios."""
import functools
import http.server
import socketserver
import sys
import threading
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from demostudio import tts  # noqa: E402

MOCK = ROOT / "examples" / "mock-app"


class FakeEngine:
    """Fake voice: sine "syllables", duration proportional to the text. Counts its calls."""
    sr = 24000

    def __init__(self):
        self.calls = []

    def synth(self, text):
        self.calls.append(text)
        n_syl = max(1, len(text) // 4)
        syl = int(self.sr * 0.07)
        t = np.arange(syl) / self.sr
        burst = (0.5 * np.sin(2 * np.pi * 220 * t) * np.hanning(syl)).astype(np.float32)
        gap = np.zeros(int(self.sr * 0.02), dtype=np.float32)
        return np.concatenate([np.concatenate([burst, gap]) for _ in range(n_syl)]), self.sr


@pytest.fixture
def fake_tts(monkeypatch):
    eng = FakeEngine()
    monkeypatch.setattr(tts, "make_engine", lambda vcfg, root: eng)
    return eng


@pytest.fixture(scope="session")
def mock_url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(MOCK))
    handler.log_message = lambda *a: None
    srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/index.html#"
    srv.shutdown()


@pytest.fixture(scope="session")
def chromium_ok():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch(headless=True).close()
    except Exception as e:  # no browser installed: skip integration tests
        pytest.skip(f"Chromium indisponible : {e}")
    return True


@pytest.fixture
def write_scn(tmp_path):
    def _w(config, steps, title="test"):
        p = tmp_path / "demo.yaml"
        p.write_text(yaml.safe_dump({"title": title, "config": config, "steps": steps}, allow_unicode=True), encoding="utf-8")
        return p
    return _w
