"""Muxing: timestamped frames + speech clips placed on the same clock → MP4 + SRT subtitles."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf


def _srt_time(s: float) -> str:
    ms = int(round(s * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); sec, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


def build(frames, timeline, mp4: Path, srt: Path, work: Path, log=print) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg introuvable dans le PATH")
    frames = sorted(frames)
    t0, t_last = frames[0][0], frames[-1][0]
    total = (t_last - t0) + 0.6

    # video track: each frame lasts until the next one
    lst = work / "frames.txt"
    with lst.open("w") as f:
        for (t, p), (t2, _) in zip(frames, frames[1:] + [(t_last + 0.6, None)]):
            f.write(f"file '{p.as_posix()}'\nduration {max(t2 - t, 1 / 120):.4f}\n")
        f.write(f"file '{frames[-1][1].as_posix()}'\n")

    # audio track: each sentence placed at its start time
    sr = None
    for item in timeline:
        sr = sr or sf.info(item["wav"]).samplerate
    sr = sr or 24000
    track = np.zeros(int(total * sr) + sr, dtype=np.float32)
    for item in timeline:
        data, r = sf.read(item["wav"], dtype="float32", always_2d=False)
        if data.ndim > 1:
            data = data.mean(axis=1)
        if r != sr:
            data = np.interp(np.linspace(0, len(data), int(len(data) * sr / r), endpoint=False), np.arange(len(data)), data).astype(np.float32)
        start = max(0, int((item["t"] - t0) * sr))
        end = min(len(track), start + len(data))
        track[start:end] += data[: end - start]
    np.clip(track, -1, 1, out=track)
    narration = work / "narration.wav"
    sf.write(narration, track, sr)

    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(narration),
           "-fps_mode", "cfr", "-r", "30", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-c:a", "aac", "-b:a", "160k",
           "-shortest", "-movflags", "+faststart", str(mp4)]
    subprocess.run(cmd, check=True)

    with srt.open("w", encoding="utf-8") as f:
        for n, item in enumerate(timeline, 1):
            a = item["t"] - t0
            f.write(f"{n}\n{_srt_time(a)} --> {_srt_time(a + item['dur'])}\n{item['text']}\n\n")
    log(f"  vidéo : {mp4}\n  sous-titres : {srt}\n  durée : {total:.1f} s")
    return {"mp4": mp4, "srt": srt, "duration": total}
