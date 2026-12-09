#!/usr/bin/env python3
"""silence_cut.py — 1.5초 이상 무음 자동 컷 (비파괴 컷 리스트 + 자동 점프컷 렌더)

강의·회의·인터뷰 원본에서 "숨 고르는 침묵"만 걷어내 리듬을 압축한다.
편집의 판단(어떤 말을 살릴지)은 사람 몫이고, 여기서는 **기계적으로 정해도 되는 것**
— 임계값 이상의 무음 — 만 자른다.

세 가지 산출물

  1) 컷 리스트(plan.json) — 원본은 그대로 두고 "어디를 자를지"만 적는다.
     Premiere·Resolve 로 넘길 EDL(CMX3600)도 같이 쓸 수 있다.
  2) 자동 점프컷 편집본(mp4) — 컷 리스트대로 이어 붙인 결과(비파괴 원본 보존).
  3) 검증(verify) — 결과 길이가 계산값과 맞는지, 영상·음성이 같이 잘렸는지.

왜 ffmpeg 한 줄이 아니라 세 단계인가

  · `-af silenceremove` 는 오디오만 손대고 영상과의 동기를 스스로 맞추지 못한다.
  · 컷 리스트가 있으면 **같은 판단을 프리미어에서 다시 할 수 있다**(편집자가 손보기 좋다).
  · 렌더 뒤 길이를 계산값과 대조하지 않으면 "조용히 어긋난" 영상을 납품하게 된다.

    python3 scripts/silence_cut.py detect 강의.mp4 --json plan.json --edl cut.edl
    python3 scripts/silence_cut.py render --plan plan.json --out 강의_컷.mp4
    python3 scripts/silence_cut.py verify --plan plan.json --out 강의_컷.mp4
    python3 scripts/silence_cut.py run 강의.mp4 --out 강의_컷.mp4 --json plan.json --edl cut.edl

  옵션(기본값)
    --min-silence 1.5   이 길이 이상의 무음만 자른다(초)
    --noise -30dB       이 크기보다 조용하면 무음으로 본다
    --pad 0.12          컷 양쪽에 남기는 숨(초) — 말끝이 잘리지 않게
    --min-keep 0.35     이보다 짧게 남는 구간은 잘라서 붙인다(깜빡임 방지)
    --merge-gap 0.15    이보다 가까운 컷은 하나로 합친다
    --max-removed 0.6   전체의 60% 넘게 잘리면 경고(임계값이 틀렸을 수 있다)

종료 코드 0 = 성공, 1 = 검증 실패, 2 = 사용법/입력 오류
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict, field
from pathlib import Path

SCHEMA_PLAN = "silence-cut-plan/1"
SCHEMA_VERIFY = "silence-cut-verify/1"
SILENCE_LINE = re.compile(r"silence_(start|end):\s*(-?\d+(?:\.\d+)?)")
DURATION_LINE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


# --------------------------------------------------------------------------
# 공통
# --------------------------------------------------------------------------

def run(cmd: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe(source: str | Path) -> dict:
    """ffprobe 로 길이·스트림·fps 를 읽는다."""
    src = str(source)
    p = run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
             "-of", "json", src])
    if p.returncode != 0:
        raise RuntimeError(f"ffprobe 실패: {p.stderr.strip()[:300]}")
    data = json.loads(p.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration") or 0.0)
    if not duration:
        duration = max(float(s.get("duration") or 0) for s in streams) if streams else 0.0
    fps = None
    if video:
        num, _, den = str(video.get("r_frame_rate", "30/1")).partition("/")
        try:
            fps = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            fps = 30.0
        if not fps or fps <= 0 or fps > 240:
            fps = 30.0
    return {
        "duration": round(duration, 3),
        "has_video": video is not None,
        "has_audio": audio is not None,
        "width": int(video.get("width") or 0) if video else 0,
        "height": int(video.get("height") or 0) if video else 0,
        "fps": round(fps, 3) if fps else None,
        "video_codec": (video or {}).get("codec_name", ""),
        "audio_codec": (audio or {}).get("codec_name", ""),
    }


def _fps_int(fps: float) -> int:
    return max(1, int(round(fps or 30.0)))


def fmt_frames(frames: int, fps: float) -> str:
    """프레임 번호 → HH:MM:SS:FF (non-drop). EDL 은 프레임 단위가 기준이다."""
    fi = _fps_int(fps)
    frames = max(0, int(frames))
    s, f = divmod(frames, fi)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{sec:02d}:{f:02d}"


def fmt_tc(seconds: float, fps: float) -> str:
    """초 → HH:MM:SS:FF (non-drop)."""
    return fmt_frames(int(round(max(0.0, seconds) * _fps_int(fps))), fps)


# --------------------------------------------------------------------------
# 1) 탐지
# --------------------------------------------------------------------------

def detect_silences(source: str | Path, min_silence: float, noise: str,
                    timeout: int = 1800) -> tuple[list[dict], float]:
    """ffmpeg silencedetect 로 무음 구간을 찾는다. (무음 목록, 원본 길이)"""
    info = probe(source)
    if not info["has_audio"]:
        raise RuntimeError("오디오 스트림이 없습니다 — 무음 컷 대상이 아닙니다")
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(source),
           "-map", "0:a:0", "-vn",
           "-af", f"silencedetect=noise={noise}:d={min_silence}",
           "-f", "null", "-"]
    proc = run(cmd, timeout=timeout)
    text = proc.stderr or ""
    if proc.returncode != 0 and "silence" not in text:
        raise RuntimeError(f"ffmpeg silencedetect 실패: {text.strip()[-400:]}")

    silences: list[dict] = []
    current = None
    for line in text.splitlines():
        m = SILENCE_LINE.search(line)
        if not m:
            continue
        kind, value = m.group(1), float(m.group(2))
        if kind == "start":
            current = max(0.0, value)
        else:                                   # silence_end
            end = max(0.0, value)
            if current is not None and end > current:
                silences.append({"start": round(current, 3), "end": round(end, 3)})
            current = None
    if current is not None:                     # 파일 끝까지 무음
        silences.append({"start": round(current, 3), "end": round(info["duration"], 3)})
    return silences, info["duration"]


def build_plan(source: str | Path, *, min_silence: float = 1.5, noise: str = "-30dB",
               pad: float = 0.12, min_keep: float = 0.35, merge_gap: float = 0.15,
               max_removed: float = 0.6, fps: float | None = None,
               timeout: int = 1800) -> dict:
    """무음 → 컷 리스트(plan). 원본은 건드리지 않는다."""
    info = probe(source)
    silences, duration = detect_silences(source, min_silence, noise, timeout)
    rate = float(fps or info.get("fps") or 30.0)

    cuts: list[dict] = []
    for s in silences:
        a = s["start"] + pad
        b = s["end"] - pad
        if b - a < 0.10:                        # 숨만 남기면 자를 것이 없다
            continue
        # 원본 끝·시작은 넘지 않게
        a, b = max(0.0, min(a, duration)), max(0.0, min(b, duration))
        cuts.append({"start": round(a, 3), "end": round(b, 3)})

    # 가까운 컷은 하나로(합치면 남는 구간이 사라지므로 min_keep 을 지킨다)
    merged: list[dict] = []
    for c in cuts:
        if merged and c["start"] - merged[-1]["end"] < merge_gap:
            merged[-1]["end"] = c["end"]
        else:
            merged.append(dict(c))
    cuts = merged

    # 너무 짧게 남는 구간은 컷에 흡수한다
    changed = True
    while changed and len(cuts) > 1:
        changed = False
        for i in range(len(cuts) - 1):
            gap = cuts[i + 1]["start"] - cuts[i]["end"]
            if 0 < gap < min_keep:
                cuts[i]["end"] = cuts[i + 1]["end"]
                del cuts[i + 1]
                changed = True
                break

    # 남는 구간(keeps) 계산 — min_keep 보다 짧은 구간은 이웃 컷에 흡수한다
    def _keeps(cuts: list[dict]) -> list[dict]:
        out: list[dict] = []
        cursor = 0.0
        for c in cuts:
            if c["start"] - cursor > 0.001:
                out.append({"start": round(cursor, 3), "end": round(c["start"], 3)})
            cursor = max(cursor, c["end"])
        if duration - cursor > 0.001:
            out.append({"start": round(cursor, 3), "end": round(duration, 3)})
        return out

    for _ in range(len(cuts) + 2):
        keeps = _keeps(cuts)
        tiny = next((i for i, k in enumerate(keeps)
                     if k["end"] - k["start"] < min_keep), None)
        if tiny is None or not cuts:
            break
        if tiny == 0:                       # 맨 앞 0.1초 호흡 — 첫 컷에 흡수
            cuts[0]["start"] = keeps[0]["start"]
        elif tiny == len(keeps) - 1:        # 맨 뒤에 남은 토막
            cuts[-1]["end"] = keeps[-1]["end"]
        else:                               # 가운데 토막 — 양쪽 컷을 합친다
            cuts[tiny - 1]["end"] = cuts[tiny]["end"]
            del cuts[tiny]

    keeps = _keeps(cuts)
    if not cuts:                                # 자를 것이 없으면 원본 전체가 한 구간
        keeps = [{"start": 0.0, "end": round(duration, 3)}]

    kept = sum(k["end"] - k["start"] for k in keeps)
    removed = duration - kept
    return {
        "schema": SCHEMA_PLAN,
        "source": str(Path(source).resolve()),
        "duration": round(duration, 3),
        "fps": round(rate, 3),
        "has_video": info["has_video"],
        "has_audio": info["has_audio"],
        "params": {"min_silence": min_silence, "noise": noise, "pad": pad,
                   "min_keep": min_keep, "merge_gap": merge_gap,
                   "max_removed": max_removed},
        "silences": [{"start": s["start"], "end": s["end"],
                      "dur": round(s["end"] - s["start"], 3)} for s in silences],
        "cuts": [{"index": i, "start": c["start"], "end": c["end"],
                  "dur": round(c["end"] - c["start"], 3)}
                 for i, c in enumerate(cuts, 1)],
        "keeps": [{"index": i, "start": k["start"], "end": k["end"],
                   "dur": round(k["end"] - k["start"], 3)}
                  for i, k in enumerate(keeps, 1)],
        "summary": {
            "n_silences": len(silences),
            "n_cuts": len(cuts),
            "n_keeps": len(keeps),
            "removed_sec": round(removed, 3),
            "kept_sec": round(kept, 3),
            "removed_ratio": round(removed / duration, 4) if duration else 0.0,
            "estimated_out_sec": round(kept, 3),
            "estimated_out_frames": int(round(kept * rate)),
        },
        "warnings": _warnings(removed / duration if duration else 0, max_removed,
                              cuts, silences, duration),
    }


def _warnings(ratio: float, max_removed: float, cuts: list[dict],
              silences: list[dict], duration: float) -> list[str]:
    out = []
    if ratio > max_removed:
        out.append(f"전체의 {ratio * 100:.1f}%가 잘립니다(경고 기준 {max_removed * 100:.0f}%). "
                   f"노이즈 임계값이 높거나 원본이 대부분 무음일 수 있습니다 — "
                   f"--noise -35dB 처럼 낮추거나 --min-silence 를 늘려 확인하세요")
    if cuts and silences and silences[0]["start"] <= 0.05 and cuts[0]["start"] <= 0.2:
        out.append("영상 맨 앞이 잘립니다 — 오프닝 인사가 있으면 --pad 를 늘리세요")
    if cuts and silences and duration - silences[-1]["end"] <= 0.35 \
            and cuts[-1]["end"] >= duration - 0.2:
        out.append("영상 맨 뒤가 잘립니다 — 마무리 여운이 필요하면 --pad 를 늘리세요")
    return out


# --------------------------------------------------------------------------
# 2) 컷 리스트(EDL)
# --------------------------------------------------------------------------

def write_edl(plan: dict, path: str | Path, audio: bool = True) -> Path:
    """keeps → CMX3600 EDL (Premiere·Resolve 가 읽는 비파괴 컷 리스트).

    레코드 타임코드는 **프레임 정수로 누적**한다 — 실수 누적+반올림을 반복하면
    1프레임씩 어긋나 NLE 에서 검은 프레임이 생긴다.
    """
    path = Path(path)
    fps = float(plan.get("fps") or 30.0)
    lines = [f"TITLE: SILENCE CUT {Path(plan['source']).stem}",
             "FCM: NON-DROP FRAME", ""]
    n = 1
    rec = 0
    for keep in plan["keeps"]:
        src_in_f = int(round(keep["start"] * _fps_int(fps)))
        src_out_f = int(round(keep["end"] * _fps_int(fps)))
        rec_in, rec_out = rec, rec + max(1, src_out_f - src_in_f)
        src_in, src_out = fmt_frames(src_in_f, fps), fmt_frames(src_out_f, fps)
        rec_in_s, rec_out_s = fmt_frames(rec_in, fps), fmt_frames(rec_out, fps)
        lines.append(f"{n:03d}  AX       V     C        "
                     f"{src_in} {src_out} {rec_in_s} {rec_out_s}")
        n += 1
        if audio:
            lines.append(f"{n:03d}  AX       A     C        "
                         f"{src_in} {src_out} {rec_in_s} {rec_out_s}")
            n += 1
        rec = rec_out
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


# --------------------------------------------------------------------------
# 3) 렌더 (자동 점프컷)
# --------------------------------------------------------------------------

def _filter_script(plan: dict, want_video: bool, want_audio: bool) -> str:
    parts: list[str] = []
    labels: list[str] = []
    for i, keep in enumerate(plan["keeps"]):
        s, e = keep["start"], keep["end"]
        if want_video:
            parts.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[v{i}]")
            labels.append(f"[v{i}]")
        if want_audio:
            parts.append(f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[a{i}]")
            labels.append(f"[a{i}]")
    n = len(plan["keeps"])
    if want_video and want_audio:
        parts.append("".join(labels) + f"concat=n={n}:v=1:a=1[vout][aout]")
    elif want_video:
        parts.append("".join(labels) + f"concat=n={n}:v=1:a=0[vout]")
    else:
        parts.append("".join(labels) + f"concat=n={n}:v=0:a=1[aout]")
    return ";\n".join(parts)


def _ffmpeg_major() -> int:
    try:
        out = subprocess.check_output(["ffmpeg", "-version"], text=True)
        return int(out.split()[2].split(".")[0])
    except Exception:  # noqa: BLE001
        return 0


def render(plan: dict, out: str | Path, *, crf: int = 20, preset: str = "veryfast",
           audio_kbps: int = 192, timeout: int = 3600, dry_run: bool = False) -> dict:
    """컷 리스트대로 이어 붙인 편집본을 만든다. 원본은 그대로 둔다."""
    out = Path(out)
    src = plan["source"]
    want_video = bool(plan.get("has_video"))
    want_audio = bool(plan.get("has_audio"))
    if not plan.get("cuts"):
        # 자를 것이 없으면 재인코딩하지 않고 복사한다(무손실·무낭비)
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src,
               "-c", "copy", str(out)]
        if dry_run:
            return {"mode": "copy", "cmd": cmd}
        out.parent.mkdir(parents=True, exist_ok=True)
        p = run(cmd, timeout=timeout)
        if p.returncode != 0:
            raise RuntimeError(f"복사 실패: {p.stderr.strip()[:300]}")
        return {"mode": "copy", "cmd": cmd}

    script = _filter_script(plan, want_video, want_audio)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".filter", delete=False,
                                     encoding="utf-8") as f:
        f.write(script)
        filter_path = f.name

    # ffmpeg 8+ 에서는 -filter_complex_script 가 없어졌다 → -/filter_complex <파일>
    # (구버전은 -filter_complex_script). 둘 다 시도해 어느 쪽이든 렌더되게 한다.
    variants = ([["-/filter_complex", filter_path]]
                if _ffmpeg_major() >= 8 else
                [["-filter_complex_script", filter_path]])
    variants.append(["-filter_complex_script", filter_path]
                    if _ffmpeg_major() >= 8 else
                    ["-/filter_complex", filter_path])

    base = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src]
    tail: list[str] = []
    if want_video:
        tail += ["-map", "[vout]", "-c:v", "libx264", "-preset", preset,
                 "-crf", str(crf), "-pix_fmt", "yuv420p",
                 "-r", str(plan.get("fps") or 30)]
    if want_audio:
        tail += ["-map", "[aout]", "-c:a", "aac", "-b:a", f"{audio_kbps}k"]
    tail += ["-movflags", "+faststart", str(out)]

    if dry_run:
        Path(filter_path).unlink(missing_ok=True)
        return {"mode": "filter", "cmd": base + variants[0] + tail, "filter": script}

    errors = []
    try:
        for opt in variants:
            cmd = base + opt + tail
            p = run(cmd, timeout=timeout)
            if p.returncode == 0:
                return {"mode": "filter", "cmd": cmd}
            errors.append(p.stderr.strip())
            if "Unrecognized option" not in p.stderr and "Option not found" not in p.stderr:
                break        # 옵션 문제가 아니면 재시도해도 같다
    finally:
        Path(filter_path).unlink(missing_ok=True)
    raise RuntimeError(f"렌더 실패: {errors[-1][-500:] if errors else '알 수 없음'}")


# --------------------------------------------------------------------------
# 4) 검증
# --------------------------------------------------------------------------

def verify(plan: dict, out: str | Path, tolerance: float = 0.30) -> dict:
    """결과가 계산값과 맞는지 확인한다. 다르면 조용히 넘어가지 않는다."""
    out = Path(out)
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    if not out.exists():
        return {"schema": SCHEMA_VERIFY, "ok": False,
                "checks": [{"check": "파일 존재", "ok": False, "detail": str(out)}]}

    info = probe(out)
    expected = float(plan["summary"]["estimated_out_sec"])
    got = info["duration"]
    fps = float(plan.get("fps") or 30.0)
    tol = max(tolerance, 2.0 / fps + 0.1)
    check("결과 길이 = 컷 리스트 계산값", abs(got - expected) <= tol,
          f"{got:.3f}s vs {expected:.3f}s (허용 ±{tol:.2f}s)")
    check("영상 스트림", info["has_video"] == plan["has_video"],
          f"video={info['has_video']} (원본 {plan['has_video']})")
    check("음성 스트림", info["has_audio"] == plan["has_audio"],
          f"audio={info['has_audio']} (원본 {plan['has_audio']})")
    check("길이가 줄었다" if plan["summary"]["n_cuts"] else "컷 없음 = 길이 유지",
          info["duration"] <= plan["duration"] + 0.05,
          f"{info['duration']:.2f}s ≤ 원본 {plan['duration']:.2f}s")
    if plan["has_video"] and plan["has_audio"]:
        # A/V 길이 차이가 1프레임 이내인지(동기 어긋남 조기 발견)
        p = run(["ffprobe", "-v", "error", "-show_entries",
                 "stream=codec_type,duration", "-of", "json", str(out)])
        try:
            s = json.loads(p.stdout)["streams"]
            vd = next((float(x["duration"]) for x in s if x["codec_type"] == "video"), 0.0)
            ad = next((float(x["duration"]) for x in s if x["codec_type"] == "audio"), 0.0)
            check("영상·음성 길이 동기", abs(vd - ad) <= max(0.15, 2.0 / fps),
                  f"video {vd:.3f}s · audio {ad:.3f}s")
        except Exception as exc:  # noqa: BLE001
            check("영상·음성 길이 동기", False, f"ffprobe 파싱 실패: {exc}")

    ok = all(c["ok"] for c in checks)
    return {"schema": SCHEMA_VERIFY, "ok": ok, "output": str(out),
            "duration": info["duration"], "expected": expected,
            "fps": info["fps"], "checks": checks}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _load_plan(path: str | Path) -> dict:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    if plan.get("schema") != SCHEMA_PLAN:
        raise ValueError(f"컷 리스트 스키마가 아닙니다: {plan.get('schema')!r}")
    return plan


def _print_plan(plan: dict) -> None:
    s = plan["summary"]
    print(f"원본 {plan['duration']:.2f}s · 무음 {s['n_silences']}곳 · 컷 {s['n_cuts']}개 "
          f"→ {s['estimated_out_sec']:.2f}s ({(1 - s['removed_ratio']) * 100:.1f}% 유지, "
          f"{s['removed_sec']:.2f}s 제거)")
    for c in plan["cuts"][:12]:
        print(f"  cut {c['index']:>2}: {c['start']:7.2f}s → {c['end']:7.2f}s ({c['dur']:.2f}s)")
    if len(plan["cuts"]) > 12:
        print(f"  … 외 {len(plan['cuts']) - 12}개")
    for w in plan.get("warnings", []):
        print(f"경고: {w}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="silence_cut",
        description="1.5초 이상 무음 자동 컷 — 컷 리스트(JSON/EDL)와 자동 점프컷 편집본")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_detect(p):
        p.add_argument("source", help="원본 미디어(mp4·mov·wav·mp3)")
        p.add_argument("--json", dest="json_path", default=None, help="컷 리스트 JSON 출력")
        p.add_argument("--edl", default=None, help="Premiere/Resolve 용 EDL 출력")
        p.add_argument("--no-edl-audio", action="store_true", help="EDL 에 A 트랙을 넣지 않는다")
        p.add_argument("--min-silence", type=float, default=1.5, help="무음 최소 길이(초) 기본 1.5")
        p.add_argument("--noise", default="-30dB", help="무음 임계값(dB) 기본 -30dB")
        p.add_argument("--pad", type=float, default=0.12, help="컷 양쪽에 남기는 숨(초) 기본 0.12")
        p.add_argument("--min-keep", type=float, default=0.35, help="남길 최소 구간(초) 기본 0.35")
        p.add_argument("--merge-gap", type=float, default=0.15, help="가까운 컷 합치기(초)")
        p.add_argument("--max-removed", type=float, default=0.6, help="경고 기준 제거 비율")
        p.add_argument("--fps", type=float, default=None, help="EDL 프레임레이트(기본 원본)")
        p.add_argument("--timeout", type=int, default=1800)
        p.add_argument("--quiet", action="store_true")

    p_det = sub.add_parser("detect", help="무음 탐지 → 컷 리스트")
    add_detect(p_det)

    p_run = sub.add_parser("run", help="탐지 → 렌더 → 검증 한 번에")
    add_detect(p_run)
    p_run.add_argument("--out", required=True, help="점프컷 편집본 경로")
    p_run.add_argument("--crf", type=int, default=20)
    p_run.add_argument("--preset", default="veryfast")
    p_run.add_argument("--audio-kbps", type=int, default=192)
    p_run.add_argument("--tolerance", type=float, default=0.30)
    p_run.add_argument("--render-timeout", type=int, default=3600)

    p_ren = sub.add_parser("render", help="컷 리스트 → 점프컷 편집본")
    p_ren.add_argument("--plan", required=True)
    p_ren.add_argument("--out", required=True)
    p_ren.add_argument("--crf", type=int, default=20)
    p_ren.add_argument("--preset", default="veryfast")
    p_ren.add_argument("--audio-kbps", type=int, default=192)
    p_ren.add_argument("--timeout", type=int, default=3600)
    p_ren.add_argument("--dry-run", action="store_true", help="ffmpeg 명령만 보여준다")

    p_ver = sub.add_parser("verify", help="편집본이 컷 리스트와 맞는지 검증")
    p_ver.add_argument("--plan", required=True)
    p_ver.add_argument("--out", required=True)
    p_ver.add_argument("--tolerance", type=float, default=0.30)
    p_ver.add_argument("--json", dest="json_path", default=None)

    p_edl = sub.add_parser("edl", help="컷 리스트 → EDL 만 다시 쓰기")
    p_edl.add_argument("--plan", required=True)
    p_edl.add_argument("--edl", required=True)
    p_edl.add_argument("--no-edl-audio", action="store_true")

    args = ap.parse_args(argv)

    try:
        if args.cmd in ("detect", "run"):
            plan = build_plan(args.source, min_silence=args.min_silence, noise=args.noise,
                              pad=args.pad, min_keep=args.min_keep,
                              merge_gap=args.merge_gap, max_removed=args.max_removed,
                              fps=args.fps, timeout=args.timeout)
            if args.json_path:
                Path(args.json_path).parent.mkdir(parents=True, exist_ok=True)
                Path(args.json_path).write_text(
                    json.dumps(plan, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
            if args.edl:
                write_edl(plan, args.edl, audio=not args.no_edl_audio)
            if not args.quiet:
                _print_plan(plan)
            if args.cmd == "run":
                res = render(plan, args.out, crf=args.crf, preset=args.preset,
                             audio_kbps=args.audio_kbps, timeout=args.render_timeout)
                print(f"렌더({'복사' if res['mode'] == 'copy' else '재인코딩'}): {args.out}")
                rep = verify(plan, args.out, args.tolerance)
                out_json = Path(str(args.out) + ".verify.json")
                out_json.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n",
                                    encoding="utf-8", newline="\n")
                for c in rep["checks"]:
                    print(f"  [{'PASS' if c['ok'] else 'FAIL'}] {c['check']} · {c['detail']}")
                print(f"검증 {'통과' if rep['ok'] else '실패'} → {out_json}")
                return 0 if rep["ok"] else 1
            return 0

        if args.cmd == "edl":
            plan = _load_plan(args.plan)
            write_edl(plan, args.edl, audio=not args.no_edl_audio)
            print(f"EDL: {args.edl} (이벤트 {len(plan['keeps'])}구간)")
            return 0

        if args.cmd == "render":
            plan = _load_plan(args.plan)
            res = render(plan, args.out, crf=args.crf, preset=args.preset,
                         audio_kbps=args.audio_kbps, timeout=args.timeout,
                         dry_run=args.dry_run)
            if args.dry_run:
                print(" ".join(res["cmd"]))
                print("\n--- filter_complex ---\n" + res.get("filter", ""))
            else:
                print(f"렌더 완료: {args.out} ({res['mode']})")
            return 0

        if args.cmd == "verify":
            plan = _load_plan(args.plan)
            rep = verify(plan, args.out, args.tolerance)
            for c in rep["checks"]:
                print(f"[{'PASS' if c['ok'] else 'FAIL'}] {c['check']} · {c['detail']}")
            print("검증 통과" if rep["ok"] else "검증 실패")
            if args.json_path:
                Path(args.json_path).write_text(
                    json.dumps(rep, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
            return 0 if rep["ok"] else 1
    except (RuntimeError, ValueError, FileNotFoundError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
