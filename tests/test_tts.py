import numpy as np

from demostudio import scenario, tts


def test_envelope_silence_is_closed():
    assert set(tts.envelope(np.zeros(24000, dtype=np.float32), 24000)) == {0.0}


def test_envelope_follows_energy():
    sr = 24000
    sig = np.concatenate([np.zeros(sr // 2), 0.6 * np.sin(np.arange(sr // 2) / 5)]).astype(np.float32)
    env = tts.envelope(sig, sr)
    assert len(env) == 30                      # 1 s at 30 fps
    assert max(env[:14]) == 0 and min(env[16:]) > 0.5
    assert all(0 <= x <= 1 for x in env)


def test_envelope_empty():
    assert tts.envelope(np.zeros(0, dtype=np.float32), 24000) == []


def test_synth_steps_cache_and_skip(write_scn, fake_tts):
    p = write_scn({}, [{"say": "Première phrase."}, {"click": "a"}, {"say": "Deuxième phrase, plus longue."}])
    scn = scenario.load(p)
    out = tts.synth_steps(scn, log=lambda *a: None)
    assert out[1] is None
    assert [v["text"] for v in (out[0], out[2])] == ["Première phrase.", "Deuxième phrase, plus longue."]
    assert out[2]["dur"] > out[0]["dur"] > 0
    assert len(out[0]["env"]) == pytest_approx_frames(out[0]["dur"])
    assert len(fake_tts.calls) == 2
    tts.synth_steps(scn, log=lambda *a: None)                    # second pass: everything comes from cache
    assert len(fake_tts.calls) == 2


def test_cache_invalidated_by_voice_change(write_scn, fake_tts):
    scn = scenario.load(write_scn({}, [{"say": "Même texte."}]))
    tts.synth_steps(scn, log=lambda *a: None)
    scn["config"]["voice"]["speed"] = 1.2
    tts.synth_steps(scn, log=lambda *a: None)
    assert len(fake_tts.calls) == 2


def test_kokoro_missing_model_message(tmp_path):
    try:
        tts.make_engine({"engine": "kokoro", "model_dir": "nulle-part"}, tmp_path)
    except tts.TTSError as e:
        assert "demo.py models" in str(e) or "kokoro-onnx" in str(e)
    else:
        raise AssertionError("aurait dû échouer")


def test_unknown_engine(tmp_path):
    import pytest
    with pytest.raises(tts.TTSError):
        tts.make_engine({"engine": "inconnu"}, tmp_path)


def pytest_approx_frames(dur):
    return int(np.ceil(dur * 24000 / (24000 // tts.ENV_FPS)))
