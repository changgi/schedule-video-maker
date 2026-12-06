#!/usr/bin/env python3
"""Generate exact-timed Korean/English .srt captions from narration segments."""
import json, subprocess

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

def write_srt(narrations, vo_paths, out_srt):
    lines = []
    for idx, (nb, vp) in enumerate(zip(narrations, vo_paths), 1):
        start = float(nb["at"])
        dur = probe_duration(vp)
        lines.append(f"{idx}\n{fmt_ts(start)} --> {fmt_ts(start + dur)}\n{nb['narration']}\n")
    with open(out_srt, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines))
    return out_srt
