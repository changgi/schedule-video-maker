#!/usr/bin/env python3
import argparse, asyncio, json, os, shutil, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont
import edge_tts

W, H, FPS = 1280, 720, 30

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)            # tools/cinema-kinetic-harness/
FONT_DIR = os.path.join(KIT, "fonts")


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
        "한글 폰트를 찾지 못했습니다. tools/cinema-kinetic-harness/fonts/에 NotoSansKR-700.ttf·NotoSansKR-500.ttf를 두거나 "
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

def ease(t):
    t = clamp(t)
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
    f_med  = find_font(False)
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

    WHITE, GOLD, SKY, SLATE = (255,255,255), (251,191,36), (125,211,252), (226,232,240)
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
        p = ease(lt / 0.45)
        yo = int((1 - p) * 22)

        if active.get("top_label"):
            center_shadow(d, 210 + yo, active["top_label"], ft(38, False), (*SLATE, al), sh)

        main_txt = active["main_text"]
        if "count_from" in active and "count_to" in active:
            cf, ct = active["count_from"], active["count_to"]
            val = int(round(cf + (ct - cf) * ease(lt / active.get("count_sec", 1.5))))
            main_txt = active.get("count_fmt", "{val:,}").format(val=val)

        m_col = palette.get(active.get("main_color", "gold"), GOLD)
        center_shadow(d, 282 + yo, main_txt, ft(active.get("main_size", 136), True), (*m_col, al), sh)

        if active.get("sub_label"):
            s_col = palette.get(active.get("sub_color", "white"), WHITE)
            center_shadow(d, 462 + yo, active["sub_label"], ft(34, True), (*s_col, al), sh)

        d.rectangle([0, H - 5, int(W * clamp((ov_start + t) / total_sec)), H], fill=(*GOLD, al))
        ov.save(os.path.join(ov_dir, f"o_{i:04d}.png"), compress_level=1)
    return ov_dir

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, help="스토리보드 JSON 경로")
    ap.add_argument("--out", required=True, help="출력 MP4 경로")
    ap.add_argument("--assets-root", default=os.getcwd(),
                    help="스펙 안의 상대 경로(opening/mid/closing clips, bgm)를 찾을 기준 폴더 (기본: 현재 폴더)")
    args = ap.parse_args()

    with open(args.spec, encoding="utf-8") as f:
        spec = json.load(f)
    root = os.path.abspath(args.assets_root)

    out_abs = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    work_dir = tempfile.mkdtemp(prefix=".ck_build_", dir=os.path.dirname(out_abs))
    try:
        vo_paths = asyncio.run(gen_tts(spec["narrations"], spec.get("voice", "ko-KR-HyunsuMultilingualNeural"), work_dir))
        ov_dir = render_overlays(spec, work_dir)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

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
        n_close = len(spec["closing_clips"])
        vo_start_idx = ov_idx + 1
        bgm_idx = vo_start_idx + len(vo_paths)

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
        fc.append(f"{''.join(v_segs)}concat=n={len(v_segs)}:v=1:a=0,fade=t=out:st={total_dur-2.4:.2f}:d=2.4[vout]")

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
