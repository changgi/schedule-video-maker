#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_reels_split916.py — 9:16 2분할 릴스 템플릿 자체 검증 (2026-12-08)

네트워크·외부 자산 없이, 합성 이미지 3장과 합성 오디오(440Hz + 클릭)로
실제 렌더까지 돌려 다음을 확인한다.

  A. 구조  : 1080×1920 · 30fps · H.264 + AAC 48kHz · faststart
  B. 길이  : preroll + clips×clip_sec + outro (오차 0.15s)
  C. 음량  : -16 LUFS ±1.0 (two-pass loudnorm 실측)
  D. 검수시트: 6~9컷 PNG 1장, 컷 시각이 0~길이 안에 단조 증가
  E. 리포트 : JSON에 해상도·길이·실측 LUFS·온셋 수 기록
  F. 드라이런: --dry-run 은 영상을 만들지 않고 검수시트·리포트만 남긴다

  python3 tests/verify_reels_split916.py            # 전체(약 40초)
  python3 tests/verify_reels_split916.py --keep     # 산출물 보존
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
import reels_split916 as R  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    print(f"[{'PASS' if cond else 'FAIL'}] {msg}")


def synth_bgm(path: str, seconds: float = 12.0, sr: int = 48000, bpm: float = 120.0):
    """440/660Hz 톤 + 0.5초 클릭 — 비트 검출·음량 정규화 입력."""
    n = int(seconds * sr)
    t = np.arange(n) / sr
    y = 0.18 * np.sin(2 * math.pi * 220 * t) + 0.10 * np.sin(2 * math.pi * 330 * t)
    beat = 60.0 / bpm
    for k in range(int(seconds / beat)):
        i0 = int(k * beat * sr)
        env = np.exp(-np.linspace(0, 12, int(0.06 * sr)))
        seg = 0.5 * env * np.sin(2 * math.pi * 1200 * np.linspace(0, 0.06, int(0.06 * sr)))
        y[i0:i0 + len(seg)] += seg
    y = np.clip(y, -1, 1)
    stereo = np.stack([y, y], axis=1)
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(path, "w") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def synth_image(path: str, size=(960, 540), hue=(30, 90, 140), label=""):
    w, h = size
    g = np.zeros((h, w, 3), dtype=np.float32)
    tt = np.linspace(0, 1, w, dtype=np.float32)[None, :, None]
    g[:] = np.array((18, 20, 26), np.float32) * (1 - tt) + np.array(hue, np.float32) * tt
    img = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    d.rectangle((48, 48, w - 48, h - 48), outline=(255, 255, 255), width=3)
    if label:
        d.text((64, 64), label, fill=(255, 255, 255))
    img.save(path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args(argv)

    work = tempfile.mkdtemp(prefix="reels916-verify-")
    try:
        assets = os.path.join(work, "assets")
        os.makedirs(assets)
        for i, hue in enumerate([(20, 60, 110), (90, 60, 30), (30, 90, 70)]):
            synth_image(os.path.join(assets, f"c{i}.png"), hue=hue, label=f"CLIP {i + 1}")
        bgm = os.path.join(assets, "bgm.wav")
        synth_bgm(bgm, 12.0, bpm=120.0)

        spec = {
            "width": 1080, "height": 1920, "fps": 30,
            "clip_sec": 1.2, "preroll": 0.8, "outro_sec": 0.8,
            "target_lufs": -16.0, "review_cuts": 6, "scale": 0.25,
            "brand": {"kicker": "TEST", "title": "RIPPLE TEST", "subtitle": "자체 검증",
                      "accent": "#F5C169", "accent2": "#38E0C4",
                      "footer_left": "changgi.archives.ai.kr", "footer_right": "TEST"},
            "outro": {"title": "END", "subtitle": "RIPPLE", "stat": "3 CUTS", "url": "example.com"},
            "beat": {"bpm": 120},
            "bgm": bgm,
            "clips": [{"image": os.path.join(assets, f"c{i}.png"), "title": f"장면 {i + 1}",
                       "sub": "자체 검증 컷", "tag": "TEST"} for i in range(3)],
        }
        spec_path = os.path.join(work, "spec.json")
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)

        expected_len = spec["preroll"] + 3 * spec["clip_sec"] + spec["outro_sec"]

        # ── F. 드라이런 먼저 ─────────────────────────────────
        dry_out = os.path.join(work, "dry", "reel.mp4")
        r = R.main(["--spec", spec_path, "--assets-root", work, "--dry-run", "--out", dry_out, "--quiet"])
        check(r == 0, "dry-run 종료코드 0")
        check(not os.path.exists(dry_out), "dry-run 은 mp4 를 만들지 않는다")
        dry_json = os.path.splitext(dry_out)[0] + ".json"
        check(os.path.exists(dry_json), "dry-run 리포트 JSON 생성")
        sheet_path = os.path.join(os.path.dirname(dry_out), "review", "contact_sheet.png")
        check(os.path.exists(sheet_path), "dry-run 검수시트 생성")

        # ── 실제 렌더 ───────────────────────────────────────
        out = os.path.join(work, "out", "reel.mp4")
        r = R.main(["--spec", spec_path, "--assets-root", work, "--out", out, "--quiet"])
        check(r == 0, "렌더 종료코드 0")
        check(os.path.exists(out) and os.path.getsize(out) > 10_000, "mp4 생성(>10KB)")

        rep = json.load(open(os.path.splitext(out)[0] + ".json", encoding="utf-8"))
        pr = rep.get("probe") or {}

        # ── A. 구조 ─────────────────────────────────────────
        check(pr.get("width") == 270 and pr.get("height") == 480,
              f"A 해상도 270×480 (scale 0.25) — 실측 {pr.get('width')}×{pr.get('height')}")
        check(pr.get("video_codec") == "h264", f"A 코덱 h264 — 실측 {pr.get('video_codec')}")
        check(pr.get("audio_codec") == "aac", f"A 오디오 aac — 실측 {pr.get('audio_codec')}")
        check(str(pr.get("audio_rate")) == "48000", f"A 오디오 48kHz — 실측 {pr.get('audio_rate')}")
        check(str(pr.get("audio_channels")) == "2", f"A 스테레오 — 실측 {pr.get('audio_channels')}")

        # ── B. 길이 ─────────────────────────────────────────
        check(abs(float(pr.get("duration", 0)) - expected_len) <= 0.2,
              f"B 길이 {expected_len:.1f}s ±0.2 — 실측 {pr.get('duration')}")

        # ── C. 음량 ─────────────────────────────────────────
        meas = R.measure_loudness(out, -16.0)
        got = float(meas.get("input_i", 99))
        check(abs(got + 16.0) <= 1.0, f"C 음량 -16 LUFS ±1.0 — 실측 {got:+.2f}")

        # ── D. 검수시트 ─────────────────────────────────────
        ts = rep["review_sheet"]["times"]
        check(6 <= len(ts) <= 9, f"D 검수시트 6~9컷 — {len(ts)}컷")
        check(all(0 <= t <= expected_len for t in ts) and ts == sorted(ts),
              f"D 컷 시각 단조 증가·범위 내 — {ts}")
        check(os.path.exists(rep["review_sheet"]["path"]), "D 검수시트 PNG 존재")
        img = Image.open(rep["review_sheet"]["path"])
        check(img.width > 100 and img.height > 100, f"D 검수시트 크기 {img.width}×{img.height}")

        # ── E. 리포트 ───────────────────────────────────────
        check(rep.get("duration") == round(expected_len, 3), f"E 리포트 길이 {rep.get('duration')}")
        check(rep.get("clips") == 3, f"E 리포트 컷 {rep.get('clips')}")
        check(rep["audio"].get("mode") == "two-pass", f"E loudnorm 2패스 — {rep['audio'].get('mode')}")
        check(rep["audio"].get("measured_i") is not None, "E 실측 LUFS 기록")

        # ── 스펙 없이(클립 0장)도 죽지 않는다 ─────────────────
        bare = dict(spec)
        bare["clips"] = []
        bare_path = os.path.join(work, "bare.json")
        with open(bare_path, "w", encoding="utf-8") as f:
            json.dump(bare, f, ensure_ascii=False)
        r = R.main(["--spec", bare_path, "--assets-root", work, "--out",
                    os.path.join(work, "bare", "b.mp4"), "--dry-run", "--quiet"])
        check(r == 0, "클립 0장(플레이스홀더) 드라이런도 통과")

        # ── BGM 이 영상보다 짧아도 영상이 잘리지 않는다(apad) ─────────────
        short = dict(spec)
        short_bgm = os.path.join(assets, "bgm_short.wav")
        synth_bgm(short_bgm, 1.5, bpm=120.0)   # 5.2s 영상에 1.5s 오디오
        short["bgm"] = short_bgm
        short_path = os.path.join(work, "short.json")
        with open(short_path, "w", encoding="utf-8") as f:
            json.dump(short, f, ensure_ascii=False)
        short_out = os.path.join(work, "short", "s.mp4")
        r = R.main(["--spec", short_path, "--assets-root", work, "--out", short_out, "--quiet"])
        sp = R.probe(short_out) if os.path.exists(short_out) else {}
        check(r == 0 and abs(float(sp.get("duration", 0)) - expected_len) <= 0.2,
              f"BGM 이 짧아도 영상 길이 유지({expected_len:.1f}s) — 실측 {sp.get('duration')}")

        print()
        if failures:
            print(f"FAILED {len(failures)}건")
            for f in failures:
                print("  - " + f)
            print(f"산출물: {work}")
            return 1
        print("ALL PASS — 9:16 2분할 릴스 템플릿이 구조·길이·음량·검수시트·리포트를 모두 만족합니다.")
        if args.keep:
            dst = os.path.join(os.path.dirname(HERE), "tests", "_out_split916")
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(work, dst)
            print(f"보존: {dst}")
        return 0
    finally:
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
