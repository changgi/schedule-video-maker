#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reels_split916.py — 9:16 2분할 리캡·홍보 릴스 템플릿 (cinema-kinetic-harness v2.2)

상단: 16:9 하이라이트 프레임(켄번즈 + 글로우) — 비트에 맞춰 컷
하단: 캡컷 스타일 타임라인 UI — 룰러 · V1 썸네일 · A1 파형 · BEAT 트랙 · 재생헤드 고정

2026-12-07~08 실전에서 두 번 만든 릴스(성과 리캡 26초 · MCP 3종 홍보)를
한 장의 스펙 JSON 으로 다시 만들 수 있게 일반화한 것이다.

    python3 scripts/reels_split916.py --spec presets/recap-916.json --out out.mp4
    python3 scripts/reels_split916.py --spec spec.json --stills 1.5,6.0    # 스틸만(빠른 확인)
    python3 scripts/reels_split916.py --spec spec.json --dry-run           # 검수시트+리포트만
    python3 scripts/reels_split916.py --spec spec.json --scale 0.25        # 미리보기(270×480)

스펙 필드
  width/height/fps      기본 1080×1920 · 30
  brand                 {kicker, title, accent, subtitle, footer_left, footer_right}
  clips[]               {image, title, sub, tag}  — 상단 16:9 컷. 없으면 단색 카드
  clip_sec              컷 길이(초, 기본 2.0)
  preroll/outro_sec     타이틀·아웃트로 길이(기본 2.5/2.0)
  outro                 {title, subtitle, stat, url}
  bgm                   오디오 파일(없으면 무음 트랙)
  target_lufs           기본 -16.0 (SNS 표준)
  review_cuts           검수시트 컷 수 6~9 (기본 8)
  beat                  {bpm, snap} — bpm 없으면 오디오 온셋에서 추정

산출물
  <out>.mp4      H.264 + AAC 192k 48kHz · faststart
  <out>.json     렌더 리포트(해상도·길이·실측 LUFS·온셋·검수시트 경로)
  review/*.png   6~9컷 검수시트(자동)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:  # 온셋 검출은 같은 하네스의 beat_snap 을 그대로 쓴다(librosa → numpy 폴백).
    from beat_snap import detect_onsets
except Exception:  # pragma: no cover
    detect_onsets = None

DEFAULT_SPEC = {
    "width": 1080, "height": 1920, "fps": 30,
    "clip_sec": 2.0, "preroll": 2.5, "outro_sec": 2.0,
    "target_lufs": -16.0,
    "review_cuts": 8,
    "brand": {
        "kicker": "RECAP", "title": "RECAP",
        "subtitle": "",
        "accent": "#F5C169", "accent2": "#38E0C4",
        "footer_left": "", "footer_right": "",
    },
    "outro": {"title": "", "subtitle": "", "stat": "", "url": ""},
    "clips": [],
}

AMBER = (245, 193, 105)
TEAL = (56, 224, 196)
WHITE = (247, 247, 250)
INK = (14, 14, 19)

FONT_CANDIDATES = {
    "kr_bold": ["{root}/.fonts/NotoSansKR-700.ttf", "fonts/NotoSansKR-700.ttf",
                "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.otf",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"],
    "kr_med": ["{root}/.fonts/NotoSansKR-500.ttf", "fonts/NotoSansKR-500.ttf",
               "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
               "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"],
    "kr_reg": ["{root}/.fonts/NotoSansKR-400.ttf", "fonts/NotoSansKR-400.ttf",
               "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
               "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"],
    "lat_bold": ["fonts/LiberationSans-Bold.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "mono": ["fonts/LiberationMono-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"],
    "mono_reg": ["fonts/LiberationMono-Regular.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"],
}


def find_font(kind: str, root: str = ".") -> str | None:
    for cand in FONT_CANDIDATES.get(kind, []):
        p = cand.format(root=root)
        if os.path.isabs(p) and os.path.exists(p):
            return p
        if not os.path.isabs(p) and os.path.exists(os.path.join(root, p)):
            return os.path.join(root, p)
    return None


# ────────────────────────────────────────────────────────────────
# 오디오 — -16 LUFS 정규화(2패스) + 실측
# ────────────────────────────────────────────────────────────────
def measure_loudness(path: str, target: float = -16.0) -> dict:
    """ffmpeg loudnorm 측정 패스. 실패해도 예외를 올리지 않고 {} 를 돌려준다."""
    try:
        out = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", path,
             "-af", f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=180,
        )
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", out.stderr, re.S)
        return json.loads(m.group(0)) if m else {}
    except Exception:
        return {}


def normalize_audio(src: str, dst: str, target: float = -16.0) -> dict:
    """2패스 loudnorm(linear) → 실측 검증. 반환: {input_i, measured_i, mode, ok}"""
    meas = measure_loudness(src, target)
    af = f"loudnorm=I={target}:TP=-1.5:LRA=11"
    mode = "single"
    if meas.get("input_i"):
        af = (f"loudnorm=I={target}:TP=-1.5:LRA=11"
              f":measured_I={meas['input_i']}:measured_TP={meas['input_tp']}"
              f":measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}"
              f":offset={meas.get('target_offset', 0)}:linear=true")
        mode = "two-pass"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", src,
                    "-af", af, "-ar", "48000", "-ac", "2", dst], check=True, timeout=600)
    out = measure_loudness(dst, target)
    return {"input_i": meas.get("input_i"), "measured_i": out.get("input_i"),
            "mode": mode, "ok": bool(out.get("input_i"))}


def load_audio_env(path: str, hz: int = 110):
    """파형 스트립용 엔벨로프(모노, 110샘플/초)."""
    w = wave.open(path)
    sr, ch = w.getframerate(), w.getnchannels()
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    if ch == 2:
        x = x.reshape(-1, 2).mean(1)
    step = max(1, int(sr / hz))
    n = len(x) // step
    return np.array([np.max(np.abs(x[i * step:(i + 1) * step])) for i in range(n)], dtype=np.float32), hz


def estimate_bpm(onsets: list[float]) -> float:
    if len(onsets) < 4:
        return 120.0
    gaps = np.diff(onsets)
    gaps = gaps[(gaps > 0.2) & (gaps < 1.5)]
    if not len(gaps):
        return 120.0
    bpm = 60.0 / float(np.median(gaps))
    while bpm < 70:
        bpm *= 2
    while bpm > 180:
        bpm /= 2
    return round(bpm)


# ────────────────────────────────────────────────────────────────
# 렌더러
# ────────────────────────────────────────────────────────────────
class Split916Renderer:
    def __init__(self, spec: dict, assets_root: str = "."):
        merged = dict(DEFAULT_SPEC)
        merged.update(spec or {})
        for key in ("brand", "outro", "beat"):
            base = dict(DEFAULT_SPEC.get(key) or {})
            base.update((spec or {}).get(key) or {})
            merged[key] = base
        self.spec = merged
        s = self.spec
        self.root = assets_root
        self.S = float(s.get("scale", 1.0))
        self.W = int(round(int(s["width"]) * self.S / 2) * 2)
        self.H = int(round(int(s["height"]) * self.S / 2) * 2)
        self.fps = int(s["fps"])

        clips = s.get("clips") or []
        self.clip_sec = float(s["clip_sec"])
        self.preroll = float(s["preroll"])
        self.outro_sec = float(s["outro_sec"])
        self.n_clips = len(clips) if clips else 1
        self.video_total = self.n_clips * self.clip_sec
        self.total = self.preroll + self.video_total + self.outro_sec

        def p(path):
            if not path:
                return None
            return path if os.path.isabs(path) else os.path.join(self.root, path)
        self.clip_paths = [p(c.get("image")) for c in clips]
        self.bgm_src = p(s.get("bgm"))

        S_ = self.S
        self.FRAME = (int(48 * S_), int(330 * S_), int(984 * S_), int(554 * S_))
        self.PANEL = (int(48 * S_), int(1000 * S_), int(984 * S_), int(720 * S_))
        self.PLAYHEAD_X = self.PANEL[0] + int(492 * S_)
        self.PPS = 110.0 * S_
        self.OFF = {k: int(v * S_) for k, v in
                    dict(tool=52, ruler=66, vy0=120, vy1=318, ay0=330, ay1=508,
                         by0=520, by1=576, info=600).items()}

        self.accent = self._hex(s["brand"].get("accent", "#F5C169"), AMBER)
        self.accent2 = self._hex(s["brand"].get("accent2", "#38E0C4"), TEAL)
        self.f_kr_b = find_font("kr_bold", self.root)
        self.f_kr_m = find_font("kr_med", self.root)
        self.f_kr_r = find_font("kr_reg", self.root)
        self.f_lat_b = find_font("lat_bold", self.root)
        self.f_mono = find_font("mono", self.root)
        self.f_mono_r = find_font("mono_reg", self.root)

        self.srcs = []
        for path in self.clip_paths:
            if path and os.path.exists(path):
                self.srcs.append(Image.open(path).convert("RGB"))
            else:
                self.srcs.append(self._placeholder(len(self.srcs)))
        if not self.srcs:
            self.srcs = [self._placeholder(0)]

        self.items = [{"kind": "title", "t0": 0.0, "t1": self.preroll, "label": "TITLE"}]
        for i in range(self.n_clips):
            self.items.append({"kind": "clip", "i": i,
                               "t0": self.preroll + i * self.clip_sec,
                               "t1": self.preroll + (i + 1) * self.clip_sec})
        self.items.append({"kind": "outro", "label": "OUTRO",
                           "t0": self.preroll + self.video_total, "t1": self.total})

        self.glows, self.thumbs = self._thumbs_and_glows()
        self.base = self._background()
        self._draw_header()
        self.outro_card = self._outro_card()

        # 오디오·비트
        self.onsets = []
        self.bpm = float((s.get("beat") or {}).get("bpm") or 0) or 120.0
        self.wave = None
        self.audio_path = None
        self.audio_info = {}
        self.wav_tmp = os.path.join(self.root, ".reels-916-bgm.wav") if self.bgm_src else None
        if self.bgm_src:
            os.makedirs(os.path.dirname(self.wav_tmp) or ".", exist_ok=True)
            self.audio_info = normalize_audio(self.bgm_src, self.wav_tmp, float(s["target_lufs"]))
            self.audio_path = self.wav_tmp
        if self.audio_path and os.path.exists(self.audio_path):
            env, hz = load_audio_env(self.audio_path)
            self.wave = self._wave_strip(env, hz, int(160 * S_))
            if not (s.get("beat") or {}).get("bpm") and detect_onsets:
                try:
                    self.onsets = detect_onsets(self.audio_path)
                except Exception:
                    self.onsets = []
                if self.onsets:
                    self.bpm = estimate_bpm(self.onsets)

    # ── helpers ──────────────────────────────────────────────
    @staticmethod
    def _hex(v: str, fallback):
        try:
            v = v.lstrip("#")
            return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
        except Exception:
            return fallback

    def _placeholder(self, i: int):
        w, h = self.FRAME[2], self.FRAME[3]
        g = np.zeros((h, w, 3), dtype=np.float32)
        t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        top = np.array((22, 26, 34), dtype=np.float32)
        bot = np.array((9, 10, 14), dtype=np.float32)
        g[:] = top * (1 - t) + bot * t
        return Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "RGB")

    def _background(self):
        h, w = self.H, self.W
        g = np.zeros((h, w, 3), dtype=np.float32)
        t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        g[:] = np.array((8, 8, 11), np.float32) * (1 - t) + np.array((17, 17, 23), np.float32) * t
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        cy, cx = h * 0.33, w / 2
        rad = np.sqrt(((yy - cy) / (h * 0.47)) ** 2 + ((xx - cx) / (w * 0.66)) ** 2)
        g += (np.clip(1.0 - rad, 0, 1) ** 2 * 24)[:, :, None]
        vig = np.clip(1.28 - np.sqrt(((yy - h / 2) / (h * 0.80)) ** 2 + ((xx - w / 2) / (w * 0.88)) ** 2), 0.52, 1.0)
        g *= vig[:, :, None]
        return Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    def _thumbs_and_glows(self):
        fx, fy, fw, fh = self.FRAME
        glows, thumbs = [], []
        for idx, s in enumerate(self.srcs):
            luma = ImageStat.Stat(s.convert("L")).mean[0] / 255.0
            mean = ImageStat.Stat(s.resize((8, 5), Image.BILINEAR)).mean
            k = 0.55 if luma < 0.45 else 0.30
            col = tuple(int(c * k) for c in mean)
            gw, gh = fw + int(200 * self.S), fh + int(200 * self.S)
            mask = Image.new("L", (gw, gh), 0)
            pad = int(34 * self.S)
            ImageDraw.Draw(mask).rounded_rectangle((pad, pad, gw - pad - 1, gh - pad - 1),
                                                  radius=int(60 * self.S),
                                                  fill=int(26 + 44 * (1 - luma)))
            mask = mask.filter(ImageFilter.GaussianBlur(48 * self.S))
            halo = Image.new("RGBA", (gw, gh), col + (255,))
            halo.putalpha(mask)
            glows.append(halo)

            tw = int(self.clip_sec * self.PPS / 3)
            th = int(190 * self.S)
            tset = []
            for k2 in range(3):
                cx = s.width * (0.30 + 0.20 * k2)
                hw = s.height * (tw / max(1, th)) / 2
                l = max(0, int(cx - hw))
                r = min(s.width, int(cx + hw))
                tset.append(s.crop((l, 0, r, s.height)).resize((max(1, tw), max(1, th)), Image.LANCZOS))
            thumbs.append(tset)
        return glows, thumbs

    def _wave_strip(self, env, hz, height):
        width = int(len(env) / hz * self.PPS) + 2
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        mid = height / 2
        for x in range(width):
            i = int(x / self.PPS * hz)
            if i >= len(env):
                break
            a = float(env[i]) ** 0.85
            hh = max(1.0, a * (height * 0.46))
            d.line([(x, mid - hh), (x, mid + hh)], fill=self.accent2 + (235,))
        return img

    # ── typography ───────────────────────────────────────────
    @lru_cache(maxsize=4096)
    def _text_img(self, text, path, size, color, spacing, alpha):
        if len(color) == 4:
            alpha = color[3]
            color = color[:3]
        f = ImageFont.truetype(path, size)
        h = int(size * 1.6)
        if spacing == 0:
            w = int(f.getlength(text)) + 6
        else:
            w = int(sum(f.getlength(c) for c in text) + spacing * max(0, len(text) - 1)) + 6
        img = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        x = 3
        if spacing == 0:
            d.text((x, h / 2), text, font=f, fill=color + (alpha,), anchor="lm")
        else:
            for c in text:
                d.text((x, h / 2), c, font=f, fill=color + (alpha,), anchor="lm")
                x += f.getlength(c) + spacing
        return img

    def text(self, canvas, s, kind, size, color, xy, spacing=0.0, alpha=255, anchor="l"):
        path = {"b": self.f_kr_b, "m": self.f_kr_m, "r": self.f_kr_r,
                "lat": self.f_lat_b, "mono": self.f_mono, "monor": self.f_mono_r}.get(kind)
        if not s or not path:
            return
        img = self._text_img(s, path, max(6, int(round(size))), color, round(spacing, 2), alpha)
        x, y = xy
        if anchor == "r":
            x -= img.width - 6
        elif anchor == "c":
            x -= (img.width - 6) / 2
        canvas.alpha_composite(img, (int(round(x)), int(round(y - img.height / 2))))

    # ── chrome ───────────────────────────────────────────────
    def _draw_header(self):
        S = self.S
        b = self.spec["brand"]
        header = Image.new("RGBA", (self.W, int(330 * S)), (0, 0, 0, 0))
        self.text(header, b.get("kicker", ""), "monor", 19 * S, (140, 140, 156), (48 * S, 104 * S), spacing=2.6 * S)
        right = f"{self.n_clips} CLIPS · {self.total:.0f} SEC"
        self.text(header, right, "monor", 19 * S, (140, 140, 156),
                  (self.W - 48 * S, 104 * S), spacing=1.4 * S, anchor="r")
        title = b.get("title", "")
        self.text(header, title.split(" ")[0] if " " in title else title, "lat", 72 * S, self.accent, (45 * S, 168 * S))
        head = title.split(" ", 1)[1] if " " in title else ""
        if head:
            w0 = ImageFont.truetype(self.f_lat_b, max(6, int(72 * S))).getlength(title.split(" ")[0])
            self.text(header, head, "lat", 72 * S, WHITE, (48 * S + w0 + 18 * S, 168 * S), spacing=-0.6 * S)
        self.text(header, b.get("subtitle", ""), "m", 22 * S, (156, 156, 172), (48 * S, 240 * S))
        ImageDraw.Draw(header).rounded_rectangle(
            (48 * S, 276 * S, 112 * S, 279 * S), radius=1.5 * S, fill=self.accent + (235,))
        self.base = self.base.copy()
        self.base.alpha_composite(header)

    def _outro_card(self):
        fx, fy, fw, fh = self.FRAME
        S = self.S
        o = self.spec.get("outro") or {}
        card = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        d = ImageDraw.Draw(card)
        d.rounded_rectangle((0, 0, fw - 1, fh - 1), radius=int(26 * S), fill=INK + (255,))
        d.rounded_rectangle((0, 0, fw - 1, fh - 1), radius=int(26 * S), outline=self.accent + (110,), width=max(1, int(2 * S)))
        self.text(card, o.get("title", ""), "lat", 116 * S, self.accent, (fw / 2, fh * 0.30), anchor="c")
        self.text(card, o.get("subtitle", ""), "lat", 44 * S, WHITE, (fw / 2, fh * 0.47), spacing=-0.2 * S, anchor="c")
        self.text(card, o.get("stat", ""), "m", 24 * S, (188, 188, 204), (fw / 2, fh * 0.57), anchor="c")
        d.line([(fw / 2 - 64 * S, fh * 0.63), (fw / 2 + 64 * S, fh * 0.63)], fill=(255, 255, 255, 40), width=1)
        self.text(card, o.get("url", ""), "monor", 21 * S, self.accent, (fw / 2, fh * 0.72), spacing=1.2 * S, anchor="c")
        return card

    def _kenburns(self, src, t_local, dur, zoom_in=True, seed=0):
        fx, fy, fw, fh = self.FRAME
        p = min(1.0, max(0.0, t_local / max(0.001, dur)))
        e = p * p * (3 - 2 * p)
        z0, z1 = (1.0, 1.055) if zoom_in else (1.055, 1.0)
        z = z0 + (z1 - z0) * e
        bw, bh = src.width / z, src.height / z
        maxdx, maxdy = (src.width - bw) / 2, (src.height - bh) / 2
        dx = maxdx * 0.5 * math.sin(seed * 2.1 + 0.4) * (0.35 + 0.65 * e) * (1 if seed % 2 else -1)
        dy = maxdy * 0.5 * math.cos(seed * 1.7 + 0.9) * (0.35 + 0.65 * e)
        cx, cy = src.width / 2 + dx, src.height / 2 + dy
        box = (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)
        return src.crop(tuple(int(round(v)) for v in box)).resize((fw, fh), Image.LANCZOS)

    @lru_cache(maxsize=16)
    def _rrect(self, w, h, r):
        ss = 3
        m = Image.new("L", (w * ss, h * ss), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius=r * ss, fill=255)
        return m.resize((w, h), Image.LANCZOS)

    # ── frame ────────────────────────────────────────────────
    def frame(self, t: float) -> Image.Image:
        S = self.S
        canvas = self.base.copy()
        dr = ImageDraw.Draw(canvas)
        fx, fy, fw, fh = self.FRAME
        clips = self.spec.get("clips") or [{}]
        in_video = self.preroll <= t < self.preroll + self.video_total
        in_outro = t >= self.preroll + self.video_total
        idx = min(self.n_clips - 1, max(0, int((t - self.preroll) // self.clip_sec))) if in_video else (
            self.n_clips - 1 if in_outro else 0)

        if not in_outro:
            local = t - self.preroll - idx * self.clip_sec if in_video else t
            fr = self._kenburns(self.srcs[idx], max(0.0, local), self.clip_sec, zoom_in=(idx % 2 == 0), seed=idx)
            pad = int(100 * S)
            canvas.alpha_composite(self.glows[idx], (fx - pad, fy - pad))
            canvas.paste(fr, (fx, fy), self._rrect(fw, fh, int(26 * S)))
            dr.rounded_rectangle((fx, fy, fx + fw - 1, fy + fh - 1), radius=int(26 * S),
                                 outline=(255, 255, 255, 46), width=max(1, int(2 * S)))
        else:
            a = min(1.0, (t - (self.preroll + self.video_total)) / 0.30)
            if a < 1.0:
                fr = self._kenburns(self.srcs[-1], self.clip_sec, self.clip_sec, seed=self.n_clips - 1)
                canvas.paste(fr, (fx, fy), self._rrect(fw, fh, int(26 * S)))
            card = self.outro_card.copy()
            card.putalpha(card.getchannel("A").point(lambda v: int(v * a)))
            canvas.alpha_composite(card, (fx, fy))
            dr.rounded_rectangle((fx, fy, fx + fw - 1, fy + fh - 1), radius=int(26 * S),
                                 outline=(255, 255, 255, 36), width=max(1, int(2 * S)))

        # 캡션
        cy = fy + fh + int(34 * S)
        if t < self.preroll:
            b = self.spec["brand"]
            dr.rounded_rectangle((fx, cy - int(20 * S), fx + int(60 * S), cy + int(18 * S)),
                                 radius=int(9 * S), fill=self.accent + (255,))
            self.text(canvas, "00", "mono", 21 * S, (16, 16, 20), (fx + int(30 * S), cy))
            self.text(canvas, b.get("kicker", "").title(), "b", 32 * S, WHITE, (fx + int(78 * S), cy))
            self.text(canvas, b.get("subtitle", ""), "r", 20 * S, (138, 138, 156),
                      (fx + int(78 * S), cy + int(44 * S)))
            self.text(canvas, "INTRO", "monor", 18 * S, (118, 118, 136), (fx + fw, cy),
                      spacing=1.0 * S, anchor="r")
        elif not in_outro:
            c = clips[idx] if idx < len(clips) else {}
            dr.rounded_rectangle((fx, cy - int(20 * S), fx + int(60 * S), cy + int(18 * S)),
                                 radius=int(9 * S), fill=self.accent + (255,))
            self.text(canvas, f"{idx + 1:02d}", "mono", 21 * S, (16, 16, 20), (fx + int(30 * S), cy))
            self.text(canvas, c.get("title", ""), "b", 32 * S, WHITE, (fx + int(78 * S), cy))
            self.text(canvas, c.get("sub", ""), "r", 20 * S, (138, 138, 156), (fx + int(78 * S), cy + int(44 * S)))
            self.text(canvas, c.get("tag", ""), "monor", 18 * S, (118, 118, 136),
                      (fx + fw, cy), spacing=1.0 * S, anchor="r")
        else:
            self.text(canvas, (self.spec.get("outro") or {}).get("closing", "끝까지 봐주셔서 고맙습니다"),
                      "b", 29 * S, WHITE, (fx, cy))
            self.text(canvas, (self.spec.get("outro") or {}).get("url", ""), "r", 19 * S,
                      (138, 138, 156), (fx, cy + int(44 * S)))
            self.text(canvas, "END", "mono", 18 * S, self.accent, (fx + fw, cy), spacing=1.0 * S, anchor="r")

        # 타임라인 패널
        px, py, pw, ph = self.PANEL
        dr.rounded_rectangle((px, py, px + pw - 1, py + ph - 1), radius=int(24 * S), fill=(14, 14, 19, 255))
        dr.rounded_rectangle((px, py, px + pw - 1, py + ph - 1), radius=int(24 * S),
                             outline=(255, 255, 255, 26), width=1)
        tl = t + self.preroll
        tc = f"{int(t // 60):02d}:{t % 60:04.1f}"
        self.text(canvas, tc, "mono", 24 * S, WHITE, (px + int(26 * S), py + int(28 * S)))
        tw = ImageFont.truetype(self.f_mono, max(6, int(24 * S))).getlength(tc)
        self.text(canvas, f"/ 00:{self.total:04.1f}", "monor", 16 * S, (118, 118, 134),
                  (px + int(32 * S) + tw, py + int(31 * S)))
        self.text(canvas, "TIMELINE  ·  30 FPS  ·  1×", "monor", 15 * S, (118, 118, 134),
                  (px + pw - int(26 * S), py + int(29 * S)), spacing=1.2 * S, anchor="r")
        dr.line([(px + int(24 * S), py + self.OFF["tool"]), (px + pw - int(24 * S), py + self.OFF["tool"])],
                fill=(255, 255, 255, 20), width=1)

        rx0, rx1 = px + int(20 * S), px + pw - int(20 * S)

        def x_of(world):
            return self.PLAYHEAD_X + (world - tl) * self.PPS

        # 룰러
        ry = py + self.OFF["ruler"]
        base_y = ry + int(34 * S)
        dr.line([(rx0, base_y), (rx1, base_y)], fill=(255, 255, 255, 18), width=1)
        wv = math.floor((tl - (self.PLAYHEAD_X - rx0) / self.PPS) / 0.5) * 0.5
        w_end = min(tl + (rx1 - self.PLAYHEAD_X) / self.PPS, self.total + 1.0)
        while wv <= w_end:
            x = x_of(wv)
            if rx0 - 2 <= x <= rx1 + 2:
                major = abs((wv * 2) % 4) < 1e-9
                hgt = int((12 if major else 5) * S)
                dr.line([(x, base_y - hgt), (x, base_y)],
                        fill=(215, 215, 230, 160) if major else (110, 110, 126, 140), width=1)
                if major and x + 52 * S <= rx1:
                    self.text(canvas, f"00:{int(round(wv)):02d}", "monor", 13 * S,
                              (140, 140, 158), (x + 5 * S, ry + int(22 * S)))
            wv += 0.5

        # V1 트랙
        vy0, vy1 = py + self.OFF["vy0"], py + self.OFF["vy1"]
        dr.rounded_rectangle((rx0, vy0, rx1, vy1), radius=int(8 * S), fill=(9, 9, 13, 255))
        for it in self.items:
            x0, x1 = x_of(it["t0"]), x_of(it["t1"])
            if x1 <= rx0 or x0 >= rx1:
                continue
            bx0, bx1 = max(x0, rx0), max(min(x1, rx1), max(x0, rx0) + 1)
            active = it["t0"] <= tl < it["t1"]
            if it["kind"] == "clip":
                i = it["i"]
                dr.rectangle((bx0, vy0 + 4, bx1, vy1 - 4), fill=(22, 22, 28, 255))
                for k in range(3):
                    sx0 = x0 + k * (self.clip_sec * self.PPS / 3)
                    cx0, cx1 = max(sx0, rx0), min(sx0 + self.clip_sec * self.PPS / 3, rx1)
                    if cx1 <= cx0:
                        continue
                    im = self.thumbs[i][k]
                    off = int(cx0 - sx0)
                    canvas.paste(im.crop((off, 0, off + int(cx1 - cx0), im.height)), (int(cx0), vy0 + 4))
                dr.line([(bx0, vy0 + 4), (bx1, vy0 + 4)],
                        fill=(255, 255, 255, 70 if active else 28), width=1)
                if bx1 - bx0 > 96 * S and max(bx0, x0) + 68 * S <= rx1:
                    dr.rectangle((max(bx0, x0) + int(5 * S), vy0 + int(10 * S),
                                  max(bx0, x0) + int(63 * S), vy0 + int(28 * S)), fill=(8, 8, 11, 200))
                    self.text(canvas, f"{i + 1:02d}", "mono", 13 * S, (240, 240, 245),
                              (max(bx0, x0) + int(11 * S), vy0 + int(19 * S)))
            else:
                fill = (34, 28, 16, 255) if it["kind"] == "title" else (16, 24, 28, 255)
                dr.rectangle((bx0, vy0 + 4, bx1, vy1 - 4), fill=fill)
                lw = ImageFont.truetype(self.f_mono_r, max(6, int(13 * S))).getlength(it["label"])
                if bx0 + int(16 * S) + lw <= rx1:
                    self.text(canvas, it["label"], "monor", 13 * S,
                              self.accent if it["kind"] == "title" else (140, 180, 200),
                              (bx0 + int(8 * S), vy0 + int(20 * S)))
            if active:
                dr.rectangle((max(bx0, rx0), vy0, min(bx1, rx1), vy1),
                             outline=(255, 255, 255, 190), width=max(1, int(2 * S)))
            dr.line([(x0, vy0), (x0, vy1)], fill=(6, 6, 9, 255), width=max(1, int(2 * S)))
        dr.rounded_rectangle((rx0, vy0, rx1, vy1), radius=int(8 * S), outline=(255, 255, 255, 14), width=1)
        self.text(canvas, "V1", "mono", 14 * S, (200, 200, 215), (px + int(6 * S), vy0 + int(14 * S)), alpha=110)

        # A1 트랙
        ay0, ay1 = py + self.OFF["ay0"], py + self.OFF["ay1"]
        dr.rounded_rectangle((rx0, ay0, rx1, ay1), radius=int(8 * S), fill=(8, 24, 23, 255))
        if self.wave:
            a_start = x_of(self.preroll)
            wx0 = max(rx0, a_start)
            wx1 = min(rx1, a_start + self.wave.width)
            if wx1 > wx0:
                crop = self.wave.crop((int(wx0 - a_start), 0, int(wx1 - a_start), self.wave.height))
                canvas.paste(crop, (int(wx0), ay0 + 4), crop)
                dr.rectangle((wx0, ay0 + 4, wx1, ay1 - 4), outline=self.accent2 + (90,), width=1)
                lufs = self.audio_info.get("measured_i") or self.spec.get("target_lufs")
                self.text(canvas, f"BGM · {float(lufs):+.1f} LUFS", "monor", 12 * S,
                          (150, 250, 235), (wx0 + int(8 * S), ay0 + int(20 * S)), alpha=225)
        self.text(canvas, "A1", "mono", 14 * S, (150, 250, 235), (px + int(6 * S), ay0 + int(14 * S)), alpha=110)

        # BEAT 트랙
        by0, by1 = py + self.OFF["by0"], py + self.OFF["by1"]
        dr.rounded_rectangle((rx0, by0, rx1, by1), radius=int(6 * S), fill=(16, 13, 10, 255))
        for bs in self._beat_spans():
            x = x_of(bs["t"])
            if rx0 <= x <= rx1:
                dr.line([(x, by0 + int((14 if bs["bar"] else 23) * S)), (x, by1 - int(8 * S))],
                        fill=self.accent + (215 if bs["bar"] else 85,),
                        width=max(1, int((2 if bs["bar"] else 1) * S)))
        for o in self.onsets[:400]:
            x = x_of(self.preroll + o)
            if rx0 <= x <= rx1:
                dr.line([(x, by0 + int(9 * S)), (x, by1 - int(5 * S))], fill=(255, 236, 190, 150), width=1)
        self.text(canvas, f"BEAT {self.bpm:.0f}", "mono", 12 * S, self.accent,
                  (px + int(6 * S), by0 + int(11 * S)), alpha=130)

        # 인포 바
        iy = py + self.OFF["info"]
        dr.line([(px + int(24 * S), iy - int(10 * S)), (px + pw - int(24 * S), iy - int(10 * S))],
                fill=(255, 255, 255, 16), width=1)
        name = os.path.basename(self.spec.get("output", "reel_916.mp4"))
        self.text(canvas, name, "mono", 17 * S, (222, 222, 232), (px + int(26 * S), iy + int(18 * S)))
        self.text(canvas, f"{self.W}×{self.H} · H.264 · {self.total:.1f}s · {self.fps}fps · AAC 192k",
                  "monor", 14 * S, (122, 122, 140), (px + int(26 * S), iy + int(48 * S)))
        dr.ellipse((px + pw - int(150 * S), iy + int(12 * S), px + pw - int(142 * S), iy + int(20 * S)),
                   fill=(90, 230, 160, 255))
        self.text(canvas, "READY", "mono", 15 * S, (90, 230, 160), (px + pw - int(132 * S), iy + int(16 * S)),
                  spacing=1.0 * S)
        pct = int(round(100 * t / max(0.001, self.total)))
        self.text(canvas, f"{pct:3d}%", "monor", 14 * S, (122, 122, 140),
                  (px + pw - int(26 * S), iy + int(48 * S)), anchor="r")

        # 재생헤드
        ph_top, ph_bot = py + self.OFF["tool"] + 4, by1 + int(6 * S)
        dr.line([(self.PLAYHEAD_X, ph_top), (self.PLAYHEAD_X, ph_bot)], fill=(255, 255, 255, 42),
                width=int(9 * S))
        dr.line([(self.PLAYHEAD_X, ph_top), (self.PLAYHEAD_X, ph_bot)], fill=(255, 255, 255, 120),
                width=int(4 * S))
        dr.line([(self.PLAYHEAD_X, ph_top), (self.PLAYHEAD_X, ph_bot)], fill=(255, 255, 255, 255),
                width=int(2 * S))
        dr.polygon([(self.PLAYHEAD_X - int(7 * S), ph_top - int(9 * S)),
                    (self.PLAYHEAD_X + int(7 * S), ph_top - int(9 * S)),
                    (self.PLAYHEAD_X, ph_top + 1)], fill=(255, 255, 255, 255))

        # 푸터
        b = self.spec["brand"]
        dr.line([(48 * S, 1772 * S), (self.W - 48 * S, 1772 * S)], fill=(255, 255, 255, 18), width=1)
        self.text(canvas, b.get("footer_left", ""), "monor", 17 * S, (148, 148, 164),
                  (48 * S, 1802 * S), spacing=1.0 * S)
        self.text(canvas, b.get("footer_right", ""), "monor", 17 * S, (148, 148, 164),
                  (self.W - 48 * S, 1802 * S), spacing=1.0 * S, anchor="r")

        # 페이드
        if t > self.total - 0.45:
            k = (t - (self.total - 0.45)) / 0.45
            canvas.alpha_composite(Image.new("RGBA", (self.W, self.H), (0, 0, 0, int(255 * min(1, k)))))
        elif t < 0.22:
            k = 1 - t / 0.22
            canvas.alpha_composite(Image.new("RGBA", (self.W, self.H), (0, 0, 0, int(255 * k * 0.9))))
        return canvas

    def _beat_spans(self):
        """비트 트랙 격자 — 0.5초 눈금(2초마다 굵은 마디). 오디오는 preroll 뒤에 시작한다.

        실제 온셋은 frame() 에서 별도 밝은 눈금으로 덧그린다(격자와 온셋을 함께 보여 준다).
        """
        off = self.preroll
        step = 0.5
        n = int(self.total / step) + 2
        return [{"t": off + i * step, "bar": (i % 4 == 0)} for i in range(n)]


# ────────────────────────────────────────────────────────────────
# 검수시트 · 렌더 · 리포트
# ────────────────────────────────────────────────────────────────
def review_sheet(renderer: Split916Renderer, out_png: str, cuts: int = 8) -> dict:
    """대표 컷 6~9장을 캡션과 함께 한 장으로 — 사람이 5초에 훑는 검수용."""
    cuts = max(6, min(9, int(cuts)))
    total = renderer.total
    # 첫 컷은 타이틀 직후, 마지막 컷은 아웃트로 직전. 균등 분배.
    times = [round(0.35 + i * (total - 0.9) / (cuts - 1), 2) for i in range(cuts)]
    cols = 3
    rows = int(math.ceil(cuts / cols))
    S = renderer.S
    tw, th = int(320 * S), int(568 * S)
    pad, label_h = int(16 * S), int(46 * S)
    W = cols * tw + pad * (cols + 1)
    H = rows * (th + label_h) + pad * (rows + 1) + int(64 * S)
    sheet = Image.new("RGB", (W, H), (10, 10, 13))
    d = ImageDraw.Draw(sheet)
    f_b = ImageFont.truetype(renderer.f_kr_b or renderer.f_lat_b, max(8, int(22 * S)))
    # 캡션에는 한국어 컷 제목이 들어가므로 한글 글꼴을 쓴다(모노는 한글 글리프가 없다).
    f_s = ImageFont.truetype(renderer.f_kr_r or renderer.f_kr_m or renderer.f_lat_b, max(7, int(16 * S)))
    d.text((pad, pad), f"REVIEW SHEET · {cuts} CUTS · {total:.1f}s", font=f_b, fill=(240, 240, 246))
    d.text((pad, pad + int(30 * S)), "타임라인 UI·캡션·아웃트로를 한 장에서 확인",
           font=f_s, fill=(140, 140, 156))
    clips = renderer.spec.get("clips") or [{}]
    for i, t in enumerate(times):
        fr = renderer.frame(t).convert("RGB").resize((tw, th), Image.LANCZOS)
        cx = pad + (i % cols) * (tw + pad)
        cy = int(64 * S) + pad + (i // cols) * (th + label_h + pad)
        sheet.paste(fr, (cx, cy))
        idx = min(renderer.n_clips - 1, max(0, int((t - renderer.preroll) // renderer.clip_sec)))
        if t < renderer.preroll:
            cap = f"{t:5.2f}s · TITLE"
        elif t >= renderer.preroll + renderer.video_total:
            cap = f"{t:5.2f}s · OUTRO"
        else:
            c = clips[idx] if idx < len(clips) else {}
            cap = f"{t:5.2f}s · {idx + 1:02d} {c.get('title', '')[:18]}"
        d.text((cx, cy + th + int(8 * S)), cap, font=f_s, fill=(200, 200, 214))
    os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
    sheet.save(out_png)
    return {"path": out_png, "cuts": cuts, "times": times, "size": [W, H]}


def render_video(renderer: Split916Renderer, out_mp4: str, quiet: bool = True) -> None:
    n = int(round(renderer.total * renderer.fps))
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{renderer.W}x{renderer.H}", "-r", str(renderer.fps), "-i", "-"]
    if renderer.audio_path:
        cmd += ["-i", renderer.audio_path]
    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-level", "4.2", "-g", str(renderer.fps),
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    if renderer.audio_path:
        # BGM 이 영상보다 짧으면 무음으로 늘린다(apad). `-shortest` 만 쓰면 영상이 BGM 길이에 잘렸다(2026-12-08 발견).
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-af", "apad", "-t", f"{renderer.total:.3f}"]
    else:
        cmd += ["-an"]
    cmd += ["-movflags", "+faststart", out_mp4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for f in range(n):
            proc.stdin.write(renderer.frame(f / renderer.fps).convert("RGB").tobytes())
            if not quiet and f % 90 == 0:
                print(f"  frame {f}/{n}", flush=True)
    finally:
        proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg 렌더 실패")


def probe(path: str) -> dict:
    info = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]).decode())
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    return {
        "duration": round(float(info["format"]["duration"]), 3),
        "width": v and v.get("width"), "height": v and v.get("height"),
        "video_codec": v and v.get("codec_name"),
        "fps": v and v.get("r_frame_rate"),
        "audio_codec": a and a.get("codec_name"),
        "audio_rate": a and a.get("sample_rate"),
        "audio_channels": a and a.get("channels"),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="9:16 2분할 리캡·홍보 릴스 템플릿 v1.0")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", default=None, help="출력 mp4 (기본 <spec-dir>/<title>.mp4)")
    ap.add_argument("--assets-root", default=None)
    ap.add_argument("--scale", type=float, default=None, help="1.0=1080×1920, 0.25=270×480 미리보기")
    ap.add_argument("--stills", default=None, help="쉼표 구분 시각 — 스틸만 저장")
    ap.add_argument("--dry-run", action="store_true", help="영상 없이 검수시트·리포트만")
    ap.add_argument("--cuts", type=int, default=None, help="검수시트 컷 수 6~9")
    ap.add_argument("--no-review", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    with open(args.spec, encoding="utf-8") as f:
        spec = json.load(f)
    root = args.assets_root or os.path.dirname(os.path.abspath(args.spec)) or "."
    if args.scale:
        spec["scale"] = args.scale
    base = os.path.splitext(os.path.abspath(args.out or args.spec))[0]
    out_mp4 = args.out or (base + ".mp4")
    spec["output"] = os.path.basename(out_mp4)

    r = Split916Renderer(spec, assets_root=root)
    if not args.quiet:
        print(f"[reels916] {r.W}×{r.H} · {r.total:.1f}s · {r.fps}fps · {r.n_clips}컷 · BPM {r.bpm:.0f}"
              f" · LUFS {r.audio_info.get('measured_i') or '-'}")

    stills_dir = os.path.join(os.path.dirname(out_mp4), "stills")
    if args.stills:
        os.makedirs(stills_dir, exist_ok=True)
        for s in args.stills.split(","):
            t = float(s)
            p = os.path.join(stills_dir, f"still_{t:05.2f}.png")
            r.frame(t).convert("RGB").save(p)
            print("still", p)
        return 0

    review = None
    if not args.no_review:
        review = review_sheet(r, os.path.join(os.path.dirname(out_mp4), "review", "contact_sheet.png"),
                              args.cuts or int(spec.get("review_cuts", 8)))
        if not args.quiet:
            print(f"[reels916] 검수시트 {review['cuts']}컷 → {review['path']}")

    report = {"spec": os.path.abspath(args.spec), "output": out_mp4,
              "width": r.W, "height": r.H, "fps": r.fps, "duration": round(r.total, 3),
              "clips": r.n_clips, "bpm": round(r.bpm), "onsets": len(r.onsets),
              "audio": r.audio_info, "review_sheet": review}
    if not args.dry_run:
        os.makedirs(os.path.dirname(out_mp4) or ".", exist_ok=True)
        render_video(r, out_mp4, quiet=args.quiet)
        report["probe"] = probe(out_mp4)
        if not args.quiet:
            print(f"[reels916] 완성 → {out_mp4} ({os.path.getsize(out_mp4) / 1e6:.1f}MB)")
    with open(os.path.splitext(out_mp4)[0] + ".json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    if r.wav_tmp and os.path.exists(r.wav_tmp):
        try:
            os.remove(r.wav_tmp)
        except OSError:
            pass
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
