#!/usr/bin/env python3
"""BGM 온셋/비트 검출 — librosa 우선, numpy+ffmpeg 무의존 폴백.

`build_cinema_kinetic.py --beat-sync` 가 카드 컷 시각을 가장 가까운 음악 온셋에
±0.35초 안에서 맞출 때 쓴다.

    python3 scripts/beat_snap.py <audio>            # 검출 결과 JSON
    python3 scripts/beat_snap.py --self-test        # 클릭 트랙 자가 검증

librosa 가 없거나 로드에 실패해도 numpy + ffmpeg 만으로 동작한다.
numpy 는 필수(비트 검출·폴백 모두 사용), librosa 는 선택(정밀 검출).
"""
import json
import os
import subprocess
import sys

import numpy as np


def _librosa_onsets(audio_path, sr=22050, hop=512):
    import librosa  # 선택 의존성 — 없으면 ImportError 로 폴백
    y, s = librosa.load(audio_path, sr=sr, mono=True)
    frames = librosa.onset.onset_detect(y=y, sr=s, hop_length=hop)
    return librosa.frames_to_time(frames, sr=s, hop_length=hop).tolist()


def _numpy_onsets(audio_path, sr=22050, hop=512):
    """ffmpeg 디코드 → 프레임 RMS 증가량의 이상치를 온셋으로 본다."""
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", audio_path,
        "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"
    ])
    y = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    n_frames = len(y) // hop
    if n_frames < 4:
        return []
    frames = y[:n_frames * hop].reshape(n_frames, hop)
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-9)
    diff = np.maximum(0.0, np.diff(rms, prepend=rms[0]))
    thresh = float(np.mean(diff) + 1.2 * np.std(diff))
    onsets = []
    last_t = -1.0
    for i, d in enumerate(diff):
        t = i * hop / sr
        if d > thresh and (t - last_t) >= 0.4:
            onsets.append(round(t, 3))
            last_t = t
    return onsets


def detect_onsets(audio_path, sr=22050, hop=512):
    """온셋 시각(초) 목록. librosa → 실패 시 numpy+ffmpeg 폴백."""
    try:
        return _librosa_onsets(audio_path, sr=sr, hop=hop)
    except Exception:
        return _numpy_onsets(audio_path, sr=sr, hop=hop)


def snap_time(target, onsets, max_shift=0.35):
    """target 에서 ±max_shift 안의 가장 가까운 온셋. 없으면 target 그대로."""
    if not onsets:
        return target
    best = min(onsets, key=lambda o: abs(o - target))
    return best if abs(best - target) <= max_shift else target


def _synth_click_track(path, sr=22050, seconds=8.0, interval=0.5):
    """0.5초 간격 클릭 트랙(1kHz 40ms)을 WAV 로 만든다 — 자가 검증용."""
    import wave
    n = int(sr * seconds)
    y = np.zeros(n, dtype=np.float32)
    burst = int(sr * 0.04)
    tone = np.sin(2 * np.pi * 1000 * np.arange(burst) / sr) * 0.9
    t = 0.0
    while t < seconds:
        i = int(t * sr)
        seg = min(burst, n - i)
        y[i:i + seg] += tone[:seg]
        t += interval
    pcm = (np.clip(y, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def _self_test():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="beatsnap_")
    wav = os.path.join(tmp, "clicks-0.5s.wav")
    _synth_click_track(wav)
    onsets = detect_onsets(wav)
    gaps = [round(b - a, 3) for a, b in zip(onsets, onsets[1:])]
    median_gap = sorted(gaps)[len(gaps) // 2] if gaps else 0.0
    snapped = snap_time(1.31, onsets, 0.35)
    ok = len(onsets) >= 8 and abs(median_gap - 0.5) <= 0.12 and abs(snapped - 1.5) <= 0.12
    print(json.dumps({
        "self_test": "PASS" if ok else "FAIL",
        "onsets": len(onsets),
        "first": onsets[:6],
        "median_gap_s": median_gap,
        "snap_1.31s_to": snapped,
    }, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        sys.exit(_self_test())
    if len(sys.argv) < 2:
        print("usage: beat_snap.py <audio> | --self-test", file=sys.stderr)
        sys.exit(2)
    detected = detect_onsets(sys.argv[1])
    print(json.dumps({"count": len(detected), "sample": detected[:15]}, ensure_ascii=False))
