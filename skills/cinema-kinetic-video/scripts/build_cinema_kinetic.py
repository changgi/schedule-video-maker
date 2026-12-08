#!/usr/bin/env python3
"""cinema-kinetic v2.2 — JSON 스토리보드 → 1280×720 30fps 시네마 키네틱 MP4.

v2.2 추가 (2026-12-08)
  · --export-srt 뒤에 자막 품질 게이트 R1~R7 자동 실행(scripts/subtitle_qa.py)
    · 위반은 기본적으로 경고(빌드는 계속), --qa-strict 면 빌드 실패(종료코드 1)
    · 결과는 <srt>.qa.json 에 남는다 — 납품 근거
  · --no-qa-srt          자막 QA 생략
  · --srt-bom            BOM 있는 UTF-8(구형 Windows 메모장). 기본은 BOM 없음(R7)

v2.0 추가
  · --beat-sync          카드 컷을 BGM 온셋에 ±0.35초로 스냅 (scripts/beat_snap.py)
  · spec.look            필름룩 프리셋 4종 (cinematic-navy · golden-archive ·
                         noir-editorial · warm-documentary)
  · card.motion          모션 프리셋 4종 (slideUp · easeOutExpo · punchScale · fadeSmooth)
  · --assets-root        스펙 안 상대 경로(clips·bgm)를 찾을 기준 폴더
  · 한글 폰트 탐색       환경변수 → 키트 fonts/ → OS 기본(리눅스·macOS·윈도우)
"""
import argparse
import asyncio
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont
import edge_tts

try:
    from beat_snap import detect_onsets, snap_time
    from srt_export import write_srt
    from subtitle_qa import audit as subtitle_audit
except ImportError:  # 다른 폴더에서 불러올 때도 같은 키트의 beat_snap 을 찾는다
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from beat_snap import detect_onsets, snap_time
    from srt_export import write_srt
    from subtitle_qa import audit as subtitle_audit

W, H, FPS = 1280, 720, 30

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)            # cinema-kinetic-harness/ (또는 tools/cinema-kinetic-harness/)
FONT_DIR = os.path.join(KIT, "fonts")

# lemo-opuscar 영감 — 필름룩(색보정 + 비네트). spec.look 으로 고른다.
LOOK_FILTERS = {
    "cinematic-navy": "eq=contrast=1.04:saturation=1.05,vignette=PI/7",
    "golden-archive": "colorbalance=rs=0.04:gs=0.02:bs=-0.04,eq=contrast=1.05:saturation=1.08,vignette=PI/6",
    "noir-editorial": "hue=s=0.15,eq=contrast=1.16:brightness=-0.02,vignette=PI/5",
    "warm-documentary": "colorbalance=rs=0.03:bs=-0.02,eq=contrast=1.03:saturation=1.02,vignette=PI/7",
}
MOTION_PRESETS = ("slideUp", "easeOutExpo", "punchScale", "fadeSmooth")


def find_font(bold=True):
    """한글 폰트 찾기 — ① 환경변수 ② 이 키트의 fonts/ ③ OS 기본 한글 폰트."""
    env = os.environ.get("CINEMA_KINETIC_FONT_BOLD" if bold else "CINEMA_KINETIC_FONT_REGULAR")
    candidates = [env] if env else []
    for name in (("NotoSansKR-700.ttf", "NotoSansKR-Bold.otf") if bold else ("NotoSansKR-500.ttf", "NotoSansKR-Regular.otf")):
        candidates.append(os.path.join(FONT_DIR, name))
    candidates += [
        "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
        "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Bold.otf" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Regular.otf",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf" if bold else "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",                       # macOS
        "C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf",   # Windows
    ]
    for p in [c for c in candidates if c]:
        if os.path.exists(p):
            return p
    raise FileNotFoundError(
        "한글 폰트를 찾지 못했습니다. cinema-kinetic-harness/fonts/에 NotoSansKR-700.ttf·NotoSansKR-500.ttf를 두거나 "
        "CINEMA_KINETIC_FONT_BOLD / CINEMA_KINETIC_FONT_REGULAR 환경변수로 경로를 지정하세요."
    )


def resolve_asset(path, root):
    """스펙의 상대 경로를 --assets-root 기준으로 푼다(절대경로·root 모두 없으면 그대로)."""
    if os.path.isabs(path) and os.path.exists(path):
        return path
    cand = os.path.join(root, path)
    return cand if os.path.exists(cand) else path


def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def ease_motion(t, mode="slideUp"):
    """video-shotcraft 영감 — 카드 진입 이징 4종."""
    t = clamp(t)
    if mode == "easeOutExpo":
        return 1.0 if t >= 1.0 else 1.0 - math.pow(2.0, -10.0 * t)
    if mode == "punchScale":
        return 1.0 - (1.0 - t) ** 4
    if mode == "fadeSmooth":
        return t * t * (3.0 - 2.0 * t)
    return 1.0 - (1.0 - t) ** 3


def center_shadow(draw, y, text, font, fill, shadow):
    bb = draw.textbbox((0, 0), text, font=font)
    x = (W - (bb[2] - bb[0])) // 2 - bb[0]
    yy = y - bb[1]
    draw.text((x + 3, yy + 4), text, font=font, fill=shadow)
    draw.text((x, yy), text, font=font, fill=fill)


def pill_top(draw, text, font, alpha):
    bb = draw.textbbox((0, 0), text, font=font)
    pw, ph = (bb[2] - bb[0]) + 44, (bb[3] - bb[1]) + 20
    x0, y0 = (W - pw) // 2, 52
    draw.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=999,
                           fill=(10, 16, 30, int(alpha * 0.85)),
                           outline=(255, 255, 255, int(alpha * 0.28)), width=1)
    draw.text((x0 + 22 - bb[0], y0 + 10 - bb[1]), text, font=font, fill=(248, 250, 252, alpha))


async def gen_tts(beats, voice, work_dir):
    paths = []
    for idx, b in enumerate(beats):
        out = os.path.join(work_dir, f"vo_{idx:02d}.mp3")
        for attempt in range(3):
            try:
                await edge_tts.Communicate(b["narration"], voice).save(out)
                break
            except Exception:
                if attempt == 2:
                    raise
                await asyncio.sleep(1)
        paths.append(out)
    return paths


def render_overlays(spec, work_dir):
    f_bold = find_font(True)
    f_med = find_font(False)
    _fc = {}
    def ft(sz, b=True):
        k = (sz, b)
        if k not in _fc:
            _fc[k] = ImageFont.truetype(f_bold if b else f_med, sz)
        return _fc[k]

    ov_dir = os.path.join(work_dir, "ov")
    os.makedirs(ov_dir, exist_ok=True)
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    sd.rectangle([0, 0, W, H], fill=(7, 12, 24, 158))
    sd.rounded_rectangle([120, 125, W - 120, H - 95], radius=36, fill=(7, 12, 24, 96), outline=(255, 255, 255, 22), width=1)

    total_sec = float(spec["total_duration"])
    ov_start = float(spec["overlay_window"]["start"])
    ov_dur = float(spec["overlay_window"]["duration"])
    cards = spec["cards"]
    n_frames = int(round(ov_dur * FPS))

    WHITE, GOLD, SKY, SLATE = (255, 255, 255), (251, 191, 36), (125, 211, 252), (226, 232, 240)
    palette = {"white": WHITE, "gold": GOLD, "sky": SKY, "slate": SLATE}

    for i in range(n_frames):
        t = i / FPS
        ov = scrim.copy()
        d = ImageDraw.Draw(ov)
        master_a = min(clamp(t / 0.5), clamp((ov_dur - t) / 0.5))
        al = int(255 * master_a)
        sh = (0, 0, 0, int(190 * master_a))

        active = cards[-1]
        for c in cards:
            if c["start"] <= t < c["end"]:
                active = c
                break

        pill_top(d, active["pill"], ft(18, True), int(245 * master_a))
        lt = t - active["start"]
        motion = active.get("motion", "slideUp")
        p = ease_motion(lt / 0.45, motion)
        yo = 0 if motion == "fadeSmooth" else int((1 - p) * 24)
        card_al = int(al * (p if motion == "fadeSmooth" else 1.0))

        if active.get("top_label"):
            center_shadow(d, 210 + yo, active["top_label"], ft(38, False), (*SLATE, card_al), sh)

        main_txt = active["main_text"]
        if "count_from" in active and "count_to" in active:
            cf, ct = active["count_from"], active["count_to"]
            val = int(round(cf + (ct - cf) * ease_motion(lt / active.get("count_sec", 1.5), "easeOutExpo")))
            main_txt = active.get("count_fmt", "{val:,}").format(val=val)

        m_col = palette.get(active.get("main_color", "gold"), GOLD)
        m_size = active.get("main_size", 136)
        if motion == "punchScale":
            m_size = max(24, int(round(m_size * (0.90 + 0.10 * p))))
        center_shadow(d, 282 + yo, main_txt, ft(m_size, True), (*m_col, card_al), sh)

        if active.get("sub_label"):
            s_col = palette.get(active.get("sub_color", "white"), WHITE)
            center_shadow(d, 462 + yo, active["sub_label"], ft(34, True), (*s_col, card_al), sh)

        d.rectangle([0, H - 5, int(W * clamp((ov_start + t) / total_sec)), H], fill=(*GOLD, al))
        ov.save(os.path.join(ov_dir, f"o_{i:04d}.png"), compress_level=1)
    return ov_dir


def apply_beat_sync(spec, root):
    """카드 컷(overlay 시작 기준 상대 초)을 BGM 온셋에 스냅한다. 바뀐 표를 돌려준다."""
    bgm = resolve_asset(spec["bgm"], root)
    if not os.path.exists(bgm):
        print(f"[beat-sync] BGM 없음 — 건너뜀: {bgm}", file=sys.stderr)
        return []
    onsets = detect_onsets(bgm)
    if not onsets:
        print("[beat-sync] 온셋 검출 0건 — 건너뜀", file=sys.stderr)
        return []
    ov_s = float(spec["overlay_window"]["start"])
    ov_dur = float(spec["overlay_window"]["duration"])
    cards = spec["cards"]
    starts = [float(cards[0]["start"])]
    changes = []
    for idx in range(1, len(cards)):
        old = float(cards[idx]["start"])
        snapped = round(snap_time(ov_s + old, onsets) - ov_s, 2)
        # 앞 카드와 최소 0.8초, 오버레이 끝 0.3초 여유를 지킨다
        snapped = min(snapped, round(ov_dur - 0.3, 2))
        if snapped <= starts[-1] + 0.8:
            snapped = old
        starts.append(snapped)
        if abs(snapped - old) >= 0.005:
            changes.append((idx + 1, old, snapped))
    for i, c in enumerate(cards):
        c["start"] = starts[i]
        c["end"] = starts[i + 1] if i + 1 < len(cards) else round(ov_dur, 2)
    print(f"[beat-sync] onsets={len(onsets)} cards={len(cards)} moved={len(changes)} "
          + " ".join(f"#{n}:{o}→{s}" for n, o, s in changes[:8]))
    return changes


def main():
    ap = argparse.ArgumentParser(description="시네마 키네틱 v2.2 — JSON 스토리보드 → MP4")
    ap.add_argument("--spec", required=True, help="스토리보드 JSON 경로")
    ap.add_argument("--out", required=True, help="출력 MP4 경로")
    ap.add_argument("--assets-root", default=os.getcwd(),
                    help="스펙 안의 상대 경로(opening/mid/closing clips, bgm)를 찾을 기준 폴더 (기본: 현재 폴더)")
    ap.add_argument("--beat-sync", action="store_true", help="카드 컷을 BGM 온셋에 ±0.35초로 스냅")
    ap.add_argument("--export-srt", default="", help="선택: 한국어/영문 .srt 자막 파일 저장 경로")
    ap.add_argument("--no-qa-srt", dest="qa_srt", action="store_false",
                    help="--export-srt 뒤 자막 품질 게이트(R1~R7)를 생략한다")
    ap.add_argument("--qa-strict", action="store_true",
                    help="자막 QA 위반이 있으면 빌드를 실패시킨다(종료코드 1)")
    ap.add_argument("--srt-bom", action="store_true",
                    help="자막을 BOM 있는 UTF-8 로 저장(구형 Windows 메모장). 기본은 BOM 없음")
    ap.add_argument("--qa-max-chars", type=int, default=42, help="자막 QA R3 최대 글자 수(기본 42)")
    args = ap.parse_args()

    with open(args.spec, encoding="utf-8") as f:
        spec = json.load(f)
    root = os.path.abspath(args.assets_root)

    if args.beat_sync:
        apply_beat_sync(spec, root)

    out_abs = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    work_dir = tempfile.mkdtemp(prefix=".ck_build_", dir=os.path.dirname(out_abs))
    try:
        vo_paths = asyncio.run(gen_tts(spec["narrations"], spec.get("voice", "ko-KR-HyunsuMultilingualNeural"), work_dir))
        if args.export_srt:
            write_srt(spec["narrations"], vo_paths, args.export_srt, bom=args.srt_bom)
            print("Saved SRT:", args.export_srt)
            if args.qa_srt:
                report = subtitle_audit(args.export_srt, max_chars=args.qa_max_chars)
                stats = report.get("stats") or {}
                mark = "PASS" if report["ok"] else "FAIL"
                print(f"[subtitle-qa] {mark} R1~R7 · 자막 {report['cues']}개 · "
                      f"CPS 최대 {stats.get('cps_max')} · 최장 {stats.get('chars_max')}자 · "
                      f"위반 {len(report['violations'])}건")
                for item in report["violations"][:6]:
                    print(f"    - {item['rule']} #{item['cue']}: {item['msg']}")
                qa_json = os.path.splitext(args.export_srt)[0] + ".qa.json"
                with open(qa_json, "w", encoding="utf-8") as fh:
                    json.dump(report, fh, ensure_ascii=False, indent=1)
                print("    report:", qa_json)
                if not report["ok"] and args.qa_strict:
                    raise SystemExit(1)
        ov_dir = render_overlays(spec, work_dir)

        cmd = ["ffmpeg", "-y"]
        for c in spec["opening_clips"]:
            cmd += ["-ss", str(c["ss"]), "-t", str(c["dur"]), "-i", resolve_asset(c["path"], root)]
        for c in spec["mid_clips"]:
            cmd += ["-ss", str(c["ss"]), "-t", str(c["dur"]), "-i", resolve_asset(c["path"], root)]
        cmd += ["-framerate", str(FPS), "-i", os.path.join(ov_dir, "o_%04d.png")]
        for c in spec["closing_clips"]:
            cmd += ["-ss", str(c["ss"]), "-t", str(c["dur"]), "-i", resolve_asset(c["path"], root)]
        for vp in vo_paths:
            cmd += ["-i", vp]
        cmd += ["-i", resolve_asset(spec["bgm"], root)]

        n_open = len(spec["opening_clips"])
        n_mid = len(spec["mid_clips"])
        ov_idx = n_open + n_mid
        # 입력 순서: [오프닝…][미드…][오버레이 PNG][클로징…][낭독…][BGM]
        # 클로징 클립이 있으면 낭독 입력 번호가 그만큼 밀린다(v2.2 수정 — 이전에는 [n:a]가 클로징 영상의
        # 오디오를 가리켜 'Stream specifier :a matches no streams' 로 렌더가 실패했다).
        vo_start_idx = ov_idx + 1 + len(spec["closing_clips"])
        bgm_idx = vo_start_idx + len(vo_paths)
        look_vf = LOOK_FILTERS.get(spec.get("look", "cinematic-navy"), "")
        look_suffix = ("," + look_vf) if look_vf else ""

        fc = []
        v_segs = []
        for i in range(n_open):
            fc.append(f"[{i}:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30,format=yuv420p,setsar=1[vo_{i}]")
            v_segs.append(f"[vo_{i}]")
        mid_ins = []
        for j in range(n_mid):
            idx = n_open + j
            fc.append(f"[{idx}:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30,format=yuv420p,setsar=1[vm_{j}]")
            mid_ins.append(f"[vm_{j}]")
        fc.append(f"{''.join(mid_ins)}concat=n={n_mid}:v=1:a=0,format=rgba[mid_bg]")
        fc.append(f"[{ov_idx}:v]fps=30,format=rgba[mid_ov]")
        fc.append("[mid_bg][mid_ov]overlay=0:0:shortest=1,format=yuv420p,setsar=1[vmid]")
        v_segs.append("[vmid]")

        for k, cc in enumerate(spec["closing_clips"]):
            idx = ov_idx + 1 + k
            extra = cc.get("vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720")
            fc.append(f"[{idx}:v]{extra},fps=30,format=yuv420p,setsar=1[vc_{k}]")
            v_segs.append(f"[vc_{k}]")

        total_dur = float(spec["total_duration"])
        fc.append(f"{''.join(v_segs)}concat=n={len(v_segs)}:v=1:a=0{look_suffix},fade=t=out:st={total_dur-2.4:.2f}:d=2.4[vout]")

        vo_tags = []
        for k, nb in enumerate(spec["narrations"]):
            ms = int(round(nb["at"] * 1000))
            fc.append(f"[{vo_start_idx + k}:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay={ms}|{ms}[na_{k}]")
            vo_tags.append(f"[na_{k}]")
        fc.append(f"{''.join(vo_tags)}amix=inputs={len(vo_tags)}:normalize=0,bass=g=2.5:f=140,volume=1.38,asplit=2[vo1][vo2]")
        fc.append(f"[{bgm_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,atrim=0:{total_dur:.2f},asetpts=PTS-STARTPTS,volume=0.35,afade=t=in:st=0:d=1.0,afade=t=out:st={total_dur-3.5:.2f}:d=3.5[bgm]")
        fc.append("[bgm][vo1]sidechaincompress=threshold=0.02:ratio=4:attack=60:release=450[bgm_duck]")
        fc.append("[bgm_duck][vo2]amix=inputs=2:normalize=0,alimiter=limit=0.95[aout]")

        cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
                "-c:v", "libx264", "-threads", "2", "-preset", "fast", "-crf", "19",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-t", str(total_dur),
                "-movflags", "+faststart", args.out]
        subprocess.run(cmd, check=True)
        print("Built:", args.out)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
