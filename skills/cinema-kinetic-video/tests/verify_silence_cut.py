#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_silence_cut.py — 무음 자동 컷 모듈 자체 검증 (2026-12-09)

네트워크·외부 자산 없이, 합성 오디오(사인파 + 침묵)로 탐지 → 렌더 → 검증까지 실제로 돌린다.

  A. 탐지   : 2.2초·2.5초 침묵은 컷, 1.0초 침묵은 컷 아님(기본 1.5초)
  B. 산술   : 유지 + 제거 = 원본 길이, 예상 길이 = keeps 합
  C. 컷 리스트: JSON 스키마·컷/유지 구간이 겹치지 않고 시간순
  D. EDL    : V/A 이벤트 2줄/구간, 레코드 타임코드가 끊김 없이 이어짐
  E. 렌더   : 결과 길이 = 계산값 ±0.30 → 영상·음성 스트림 유지, verify 통과
  F. 설정   : --min-silence 0.8 이면 더 많이 자른다 / --pad 를 줄이면 더 많이 남긴다
  G. 오디오만: wav 입력도 오디오 전용으로 렌더
  H. 컷 없음 : 연속음 원본은 재인코딩 없이 복사, 길이 그대로
  I. 검증   : 엉뚱한 파일을 주면 verify 가 실패(조용히 통과하지 않는다)
  J. 드라이런: --dry-run 은 파일을 만들지 않는다

  python3 tests/verify_silence_cut.py            # 전체(약 30~60초)
  python3 tests/verify_silence_cut.py --keep     # 산출물 보존
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
import silence_cut as S  # noqa: E402

failures: list[str] = []
CHECKS: list[str] = []


def check(cond, msg: str) -> None:
    CHECKS.append(msg)
    if not cond:
        failures.append(msg)
    print(f"[{chr(80) if cond else chr(70)}{'ASS' if cond else 'AIL'}] {msg}")


def sh(cmd: list[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)}\n{p.stderr[-400:]}")


def build_av(path: str, spec: list[tuple[str, float]], with_video: bool = True) -> None:
    """spec = [('tone', 2.0), ('silence', 2.2), ...] → mp4(또는 wav)"""
    parts, labels = [], []
    for i, (kind, dur) in enumerate(spec):
        if kind == "tone":
            src = f"sine=frequency=300:duration={dur}:sample_rate=48000"
            p = os.path.join(os.path.dirname(path), f"p{i}.wav")
            sh(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                "-i", src, "-af", "volume=2.0", "-ac", "2", p])
        else:
            p = os.path.join(os.path.dirname(path), f"p{i}.wav")
            sh(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{dur}", p])
        parts.append(p)
        labels.append(f"[{i}:a]")
    listing = os.path.join(os.path.dirname(path), "list.txt")
    with open(listing, "w", encoding="utf-8") as f:
        f.write("".join(f"file '{p}'\n" for p in parts))
    audio = os.path.join(os.path.dirname(path), "audio.wav")
    sh(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat",
        "-safe", "0", "-i", listing, "-c", "copy", audio])
    if not with_video:
        shutil.copyfile(audio, path)
        return
    dur = S.probe(audio)["duration"]
    sh(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30:duration={dur:.3f}",
        "-i", audio, "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
        "-crf", "28", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", path])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="silence_cut_")
    try:
        # ---------- 원본: 2.0 음 / 2.2 침묵 / 2.0 음 / 1.0 침묵 / 2.0 음 / 2.5 침묵 ----------
        src = os.path.join(tmp, "src.mp4")
        spec = [("tone", 2.0), ("silence", 2.2), ("tone", 2.0),
                ("silence", 1.0), ("tone", 2.0), ("silence", 2.5)]
        build_av(src, spec)
        total = S.probe(src)["duration"]
        check(abs(total - sum(d for _, d in spec)) < 0.2, f"원본 길이 {total:.2f}s")

        # ---------- A. 탐지 ----------
        plan = S.build_plan(src)
        cuts = plan["cuts"]
        check(len(cuts) == 2, f"1.5초 기준 컷 {len(cuts)}개 (2.2s·2.5s 침묵만)")
        check(all(c["dur"] > 1.4 for c in cuts), "자른 길이 > 1.4초(패드 제외분)")
        starts = [round(c["start"], 1) for c in cuts]
        check(starts == [2.1, 9.3],
              f"컷 시작 위치 {starts} (2.0s 음성 끝+pad 0.12 → 2.1s, 1.0s 침묵은 통과)")

        # ---------- B. 산술 ----------
        sm = plan["summary"]
        check(abs(sm["kept_sec"] + sm["removed_sec"] - plan["duration"]) < 0.01,
              f"유지 {sm['kept_sec']:.2f} + 제거 {sm['removed_sec']:.2f} = 원본 {plan['duration']:.2f}")
        check(abs(sm["estimated_out_sec"] - sum(k["dur"] for k in plan["keeps"])) < 0.01,
              "예상 길이 = keeps 합")
        check(0 < sm["removed_ratio"] < 0.6, f"제거 비율 {sm['removed_ratio'] * 100:.1f}%")

        # ---------- C. 컷 리스트 ----------
        check(plan["schema"] == S.SCHEMA_PLAN, "컷 리스트 스키마")
        seq = sorted(plan["cuts"] + plan["keeps"], key=lambda x: x["start"])
        ok = all(abs(a["end"] - b["start"]) < 0.01 for a, b in zip(seq, seq[1:]))
        check(ok, "컷·유지 구간이 겹침 없이 시간순으로 이어짐")
        check(plan["has_video"] and plan["has_audio"], "원본 스트림 탐지")

        # ---------- D. EDL ----------
        edl_path = os.path.join(tmp, "cut.edl")
        S.write_edl(plan, edl_path)
        edl = open(edl_path, encoding="utf-8").read().splitlines()
        events = [ln for ln in edl if ln[:3].isdigit()]
        check(len(events) == len(plan["keeps"]) * 2, f"EDL 이벤트 {len(events)}줄 (V/A 각 {len(plan['keeps'])})")
        check(edl[0].startswith("TITLE:") and any(ln.startswith("FCM:") for ln in edl), "EDL 헤더")
        recs = [ln.split()[-2:] for ln in events[::2]]
        check(all(q[0] == r[1] for r, q in zip(recs, recs[1:])), "EDL 레코드 타임코드 연속")

        # ---------- E. 렌더 + 검증 ----------
        out = os.path.join(tmp, "cut.mp4")
        S.render(plan, out)
        rep = S.verify(plan, out)
        check(rep["ok"], "렌더 결과 검증 통과")
        info = S.probe(out)
        check(abs(info["duration"] - sm["estimated_out_sec"]) <= 0.30,
              f"결과 {info['duration']:.2f}s ≈ 계산 {sm['estimated_out_sec']:.2f}s")
        check(info["has_video"] and info["has_audio"], "결과에 영상·음성 스트림")
        check(info["duration"] < plan["duration"] - 1.0, "결과가 원본보다 짧다")
        # 남은 무음이 1.5초 이상이면 실패
        plan2 = S.build_plan(out)
        check(plan2["summary"]["n_cuts"] == 0, "결과에 1.5초 이상 무음이 남지 않음")

        # ---------- F. 설정 ----------
        loose = S.build_plan(src, min_silence=0.8)
        check(len(loose["cuts"]) == 3, f"min-silence 0.8 → 컷 {len(loose['cuts'])}개(1.0s 침묵 포함)")
        tight = S.build_plan(src, pad=0.4)
        check(tight["summary"]["removed_sec"] < sm["removed_sec"],
              f"pad 0.4 → 덜 자름({tight['summary']['removed_sec']:.2f}s < {sm['removed_sec']:.2f}s)")

        # ---------- G. 오디오만 ----------
        wav = os.path.join(tmp, "src.wav")
        build_av(wav, spec, with_video=False)
        p_wav = S.build_plan(wav)
        out_wav = os.path.join(tmp, "cut.m4a")
        S.render(p_wav, out_wav)
        w_info = S.probe(out_wav)
        check(w_info["has_audio"] and not w_info["has_video"], "오디오 전용 렌더")
        check(S.verify(p_wav, out_wav)["ok"], "오디오 전용 검증 통과")

        # ---------- H. 컷 없음 ----------
        cont = os.path.join(tmp, "cont.mp4")
        build_av(cont, [("tone", 3.0), ("tone", 3.0)])
        p_cont = S.build_plan(cont)
        check(p_cont["summary"]["n_cuts"] == 0, "연속음 원본은 컷 0개")
        out_cont = os.path.join(tmp, "cont_out.mp4")
        res = S.render(p_cont, out_cont)
        check(res["mode"] == "copy", "컷 없으면 재인코딩 없이 복사")
        check(abs(S.probe(out_cont)["duration"] - p_cont["duration"]) < 0.1, "복사본 길이 유지")

        # ---------- I. 검증이 실패를 잡는가 ----------
        short = os.path.join(tmp, "short.mp4")
        build_av(short, [("tone", 2.0)])
        bad = S.verify(plan, short)        # 2초짜리를 결과라고 주면 길이가 한참 다르다
        check(not bad["ok"], "엉뚱한 파일은 검증 실패(조용히 통과하지 않음)")

        # ---------- J. 드라이런 ----------
        dry_out = os.path.join(tmp, "dry.mp4")
        S.render(plan, dry_out, dry_run=True)
        check(not os.path.exists(dry_out), "--dry-run 은 파일을 만들지 않음")

        if args.keep:
            keep_dir = os.path.join(os.path.dirname(HERE), "tmp-verify-silence-cut")
            os.makedirs(keep_dir, exist_ok=True)
            for f in (src, out, edl_path):
                shutil.copyfile(f, os.path.join(keep_dir, os.path.basename(f)))
            print(f"\n산출물 보존: {keep_dir}")
    finally:
        if not args.keep:
            shutil.rmtree(tmp, ignore_errors=True)

    total_checks = len(CHECKS)
    print("\n" + "=" * 60)
    if failures:
        print(f"FAIL — {len(failures)}건")
        for f in failures:
            print(f"  · {f}")
        return 1
    print(f"PASS — 무음 자동 컷 검증 {total_checks}항목 전부 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
