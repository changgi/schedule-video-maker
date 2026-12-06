#!/usr/bin/env python3
import argparse, json, subprocess, sys

ap = argparse.ArgumentParser()
ap.add_argument("--video", required=True)
ap.add_argument("--spec", required=True)
args = ap.parse_args()

with open(args.spec, encoding="utf-8") as f:
    spec = json.load(f)

info = json.loads(subprocess.check_output([
    "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", args.video
]).decode())

streams = info["streams"]
v = next((s for s in streams if s["codec_type"] == "video"), None)
a = next((s for s in streams if s["codec_type"] == "audio"), None)
dur = float(info["format"]["duration"])

checks = [
    ("video_stream_present", v is not None),
    ("audio_stream_present", a is not None),
    ("resolution_1280x720", v and v["width"] == 1280 and v["height"] == 720),
    ("codec_h264", v and v["codec_name"] == "h264"),
    ("codec_aac_stereo", a and a["codec_name"] == "aac" and int(a["channels"]) == 2),
    ("duration_matches_spec", abs(dur - float(spec["total_duration"])) < 0.5),
]
ok = True
for name, passed in checks:
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")
    if not passed:
        ok = False
sys.exit(0 if ok else 1)
