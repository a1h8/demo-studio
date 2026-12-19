"""Local text-to-speech (no cloud) and amplitude envelope for lip-sync.

Engines:
  kokoro: Kokoro-82M as ONNX (Apache 2.0), French voice ff_siwis, runs on CPU.
  piper:  piper binary + a .onnx voice model.
  espeak: espeak-ng, very robotic, handy to test the pipeline.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
ENV_FPS = 30


class TTSError(RuntimeError):
    pass


class _Kokoro:
    def __init__(self, vcfg: dict, root: Path):
        try:
            from kokoro_onnx import Kokoro
        except ImportError:
            raise TTSError("kokoro-onnx absent : pip install kokoro-onnx") from None
        d = (root / vcfg.get("model_dir", "models")).resolve()
        missing = [f for f in KOKORO_FILES if not (d / f).exists()]
        if missing:
            raise TTSError(f"modèle Kokoro manquant dans {d} ({', '.join(missing)}) : lance « python demo.py models »")
        self.k = Kokoro(str(d / "kokoro-v1.0.onnx"), str(d / "voices-v1.0.bin"))
        self.voice, self.speed = vcfg.get("voice", "ff_siwis"), float(vcfg.get("speed", 1.0))
        self.lang = vcfg.get("lang", "fr-fr")

    def synth(self, text: str):
        samples, sr = self.k.create(text, voice=self.voice, speed=self.speed, lang=self.lang)
        return np.asarray(samples, dtype=np.float32), sr


class _Cli:
    """piper or espeak-ng, run as a subprocess."""

    def __init__(self, vcfg: dict, root: Path, engine: str):
        self.engine, self.v = engine, vcfg
        exe = vcfg.get("binary") or ("piper" if engine == "piper" else "espeak-ng")
        if not shutil.which(exe) and not Path(exe).exists():
            raise TTSError(f"{exe} introuvable dans le PATH")
        self.exe, self.root = exe, root

    def synth(self, text: str):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "o.wav"
            if self.engine == "piper":
                model = str((self.root / self.v["model"]).resolve())
                length = 1.0 / float(self.v.get("speed", 1.0))
                subprocess.run([self.exe, "--model", model, "--length_scale", str(length), "--output_file", str(out)],
                               input=text.encode("utf-8"), check=True, capture_output=True)
            else:
                rate = int(160 * float(self.v.get("speed", 1.0)))
                subprocess.run([self.exe, "-v", self.v.get("voice", "fr"), "-s", str(rate), "-w", str(out), text],
                               check=True, capture_output=True)
            data, sr = sf.read(out, dtype="float32", always_2d=False)
            if data.ndim > 1:
                data = data.mean(axis=1)
            return data, sr


def make_engine(vcfg: dict, root: Path):
    eng = vcfg.get("engine", "kokoro")
    if eng == "kokoro":
        return _Kokoro(vcfg, root)
    if eng in ("piper", "espeak"):
        return _Cli(vcfg, root, eng)
    raise TTSError(f"moteur inconnu : {eng}")


def envelope(samples: np.ndarray, sr: int, fps: int = ENV_FPS) -> list[float]:
    """Mouth opening 0..1 per frame, derived from signal energy."""
    hop = max(1, sr // fps)
    n = int(np.ceil(len(samples) / hop))
    if n == 0:
        return []
    pad = np.zeros(n * hop, dtype=np.float32)
    pad[: len(samples)] = samples
    rms = np.sqrt((pad.reshape(n, hop) ** 2).mean(axis=1))
    ref = np.percentile(rms, 95) or 1.0
    env = np.clip(rms / ref, 0, 1) ** 0.7
    env[env < 0.08] = 0
    return [round(float(x), 2) for x in env]


def synth_steps(scn: dict, log=print) -> list[dict | None]:
    """Synthesize (with cache) each sentence. Returns, per step, {wav, sr, dur, env} or None."""
    cfg, root = scn["config"], scn["dir"]
    vcfg = cfg["voice"]
    cache = root / ".demo-cache" / "voice"
    cache.mkdir(parents=True, exist_ok=True)
    engine = None
    out: list[dict | None] = []
    for i, step in enumerate(scn["steps"], 1):
        text = (step.get("say") or "").strip()
        if not text:
            out.append(None)
            continue
        key = hashlib.sha1(json.dumps([vcfg, text], sort_keys=True).encode()).hexdigest()[:16]
        wav = cache / f"{key}.wav"
        if not wav.exists():
            engine = engine or make_engine(vcfg, root)
            log(f"  voix {i:>2} : {text[:70]}{'…' if len(text) > 70 else ''}")
            samples, sr = engine.synth(text)
            sf.write(wav, samples, sr)
        data, sr = sf.read(wav, dtype="float32", always_2d=False)
        out.append({"wav": wav, "sr": sr, "dur": len(data) / sr, "env": envelope(data, sr), "text": text})
    return out


def download_models(dest: Path, mirror: str | None = None, log=print) -> None:
    import urllib.request

    dest.mkdir(parents=True, exist_ok=True)
    for name, url in KOKORO_FILES.items():
        target = dest / name
        if target.exists():
            log(f"  déjà présent : {target}")
            continue
        src = f"{mirror.rstrip('/')}/{name}" if mirror else url
        log(f"  téléchargement : {src}")
        tmp = target.with_suffix(".part")
        urllib.request.urlretrieve(src, tmp)
        tmp.rename(target)
