#!/usr/bin/env python3
"""Generate exact-timed Korean/English .srt captions from narration segments.

v2.2 (2026-12-08)
  · 줄바꿈 — 한 자막을 최대 2줄 · 줄당 42자로 접는다(R3). 낭독이 길면 3줄째가 생기고,
    그 사실은 subtitle_qa.py 가 R3 위반으로 잡아 준다(조용히 넘기지 않는다).
  · BOM 기본 없음 — R7(BOM 없는 UTF-8)을 지킨다. 구형 Windows 메모장에서 첫 글자가
    깨질 때만 write_srt(..., bom=True) 또는 --srt-bom 으로 BOM 을 붙인다.
"""
import subprocess

MAX_CHARS = 42
MAX_LINES = 2


def probe_duration(audio_path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", audio_path
    ]).decode().strip()
    return float(out)


def fmt_ts(sec):
    ms = int(round(max(0.0, sec) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def wrap_text(text, max_chars=MAX_CHARS, max_lines=MAX_LINES):
    """자막 본문을 줄당 max_chars, 최대 max_lines 줄로 접는다.

    남는 말이 있으면 마지막 줄에 붙인다 — 글자를 잃는 것보다 길어서 QA 에 걸리는 편이 낫다.
    """
    words = str(text or "").split()
    if not words:
        return ""
    lines, current = [], ""
    for word in words:
        candidate = word if not current else current + " " + word
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        # 남는 줄은 마지막 줄에 합친다(정보 손실 0)
        lines = lines[: max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    return "\n".join(lines)


def write_srt(narrations, vo_paths, out_srt, bom=False, max_chars=MAX_CHARS, max_lines=MAX_LINES):
    lines = []
    for idx, (nb, vp) in enumerate(zip(narrations, vo_paths), 1):
        start = float(nb["at"])
        dur = probe_duration(vp)
        body = wrap_text(nb["narration"], max_chars, max_lines)
        lines.append(f"{idx}\n{fmt_ts(start)} --> {fmt_ts(start + dur)}\n{body}\n")
    with open(out_srt, "w", encoding="utf-8-sig" if bom else "utf-8") as f:
        f.write("\n".join(lines))
    return out_srt
