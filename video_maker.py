#!/usr/bin/env python3
"""
📽️ 일정 기반 자동 영상 제작 도구 v2.1
- photo_folder / video_folder 분리 지원
- folder 하나로 통합도 여전히 지원 (하위호환)
- 자막 폰트 크기 / 위치 / 색상 / 전환 효과 설정
"""

import os, json, shutil, subprocess, tempfile, argparse
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SUPPORTED_IMAGE = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SUPPORTED_VIDEO = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
SUPPORTED_AUDIO = {".mp3", ".wav", ".aac", ".m4a", ".ogg"}

OUT_W = 1920
OUT_H = 1080
DEFAULT_PHOTO_DURATION = 4
FPS = 25
FONT_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc"

DEFAULT_CONFIG = {
    "font_size":        88,
    "font_color_lit":   "255,255,255",
    "font_color_unlit": "136,136,136",
    "font_border":      5,
    "subtitle_align":   "bottom",   # bottom / top / middle
    "subtitle_margin":  70,
    "fade_duration":    0.15,
    "transition":       "fade",     # fade / slide_left / slide_right / zoom / none
    "transition_dur":   0.5,
}

def parse_color(s):
    r,g,b = map(int, str(s).split(","))
    return (r,g,b)


# ─────────────────────────────────────────────
# 유틸
# ─────────────────────────────────────────────
def run(cmd, desc=""):
    print(f"  ▶ {desc}")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  ✗ 오류:\n{r.stderr[-600:]}")
        raise RuntimeError(desc)
    return r

def get_duration(path):
    r = subprocess.run(
        ["ffprobe","-v","quiet","-print_format","json","-show_format",path],
        capture_output=True, text=True)
    return float(json.loads(r.stdout)["format"].get("duration", 4.0))

def collect_folder(folder, types):
    files = []
    if not folder or not os.path.isdir(folder):
        return files
    for f in sorted(Path(folder).iterdir()):
        if f.suffix.lower() in types:
            files.append(str(f))
    return files

def collect_item_media(item):
    """
    photo_folder / video_folder 분리 또는 folder 통합 방식 모두 지원.
    반환: (이미지 리스트, 영상 리스트)
    """
    # 분리 방식
    if "photo_folder" in item or "video_folder" in item:
        imgs = collect_folder(item.get("photo_folder",""), SUPPORTED_IMAGE)
        vids = collect_folder(item.get("video_folder",""), SUPPORTED_VIDEO)
        return imgs, vids

    # 통합 방식 (하위호환)
    folder = item.get("folder","")
    imgs = collect_folder(folder, SUPPORTED_IMAGE)
    vids = collect_folder(folder, SUPPORTED_VIDEO)
    return imgs, vids


# ─────────────────────────────────────────────
# 클립 생성
# ─────────────────────────────────────────────
def image_to_clip(img, dur, out):
    frames = int(dur * FPS)
    vf = (
        f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease,"
        f"pad={OUT_W}:{OUT_H}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"zoompan=z='min(zoom+0.0008,1.3)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:s={OUT_W}x{OUT_H}:fps={FPS}"
    )
    run(["ffmpeg","-y","-loop","1","-i",img,"-vf",vf,"-t",str(dur),
         "-pix_fmt","yuv420p","-c:v","libx264","-preset","fast","-crf","20",out],
        f"사진→클립: {Path(img).name}")

def video_to_clip(vid, out):
    vf = (
        f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease,"
        f"pad={OUT_W}:{OUT_H}:(ow-iw)/2:(oh-ih)/2:color=black"
    )
    run(["ffmpeg","-y","-i",vid,"-vf",vf,"-pix_fmt","yuv420p",
         "-c:v","libx264","-preset","fast","-crf","20","-an",out],
        f"영상→클립: {Path(vid).name}")


# ─────────────────────────────────────────────
# 화면 전환
# ─────────────────────────────────────────────
def apply_transition(clip_a, clip_b, transition, dur, tmp_dir, idx):
    out = os.path.join(tmp_dir, f"trans_{idx:03d}.mp4")
    dur_a = get_duration(clip_a)

    if transition == "none" or dur <= 0:
        return None

    offset = max(dur_a - dur, 0.1)
    xfade_map = {
        "fade":        "fade",
        "slide_left":  "slideleft",
        "slide_right": "slideright",
        "zoom":        "zoomin",
    }
    xf = xfade_map.get(transition, "fade")
    vf = f"[0:v][1:v]xfade=transition={xf}:duration={dur}:offset={offset}[v]"

    run(["ffmpeg","-y","-i",clip_a,"-i",clip_b,
         "-filter_complex",vf,"-map","[v]",
         "-c:v","libx264","-preset","fast","-crf","20","-pix_fmt","yuv420p",out],
        f"전환[{transition}] {idx}")
    return out

def concat_with_transitions(clips, transition, trans_dur, tmp_dir):
    if transition == "none" or len(clips) == 1 or trans_dur <= 0:
        lst = os.path.join(tmp_dir,"master.txt")
        with open(lst,"w") as f:
            [f.write(f"file '{c}'\n") for c in clips]
        out = os.path.join(tmp_dir,"raw.mp4")
        run(["ffmpeg","-y","-f","concat","-safe","0","-i",lst,"-c","copy",out],
            "전체 연결")
        return out

    print(f"  🎞 전환 효과: {transition} ({trans_dur}s × {len(clips)-1}개)")
    current = clips[0]
    for i in range(1, len(clips)):
        out = apply_transition(current, clips[i], transition, trans_dur, tmp_dir, i)
        if out:
            current = out
        else:
            lst = os.path.join(tmp_dir, f"fb_{i}.txt")
            nxt = os.path.join(tmp_dir, f"fb_{i}.mp4")
            with open(lst,"w") as f:
                f.write(f"file '{current}'\nfile '{clips[i]}'\n")
            run(["ffmpeg","-y","-f","concat","-safe","0","-i",lst,"-c","copy",nxt],
                f"fallback {i}")
            current = nxt
    return current


# ─────────────────────────────────────────────
# SRT 파싱
# ─────────────────────────────────────────────
def parse_srt(path):
    subs = []
    with open(path, encoding="utf-8") as f:
        content = f.read()
    for block in content.strip().split("\n\n"):
        parts = block.strip().split("\n")
        if len(parts) < 3: continue
        times = parts[1].split(" --> ")
        if len(times) != 2: continue
        def t2s(t):
            t = t.strip().replace(",",".")
            h,m,s = t.split(":")
            return int(h)*3600+int(m)*60+float(s)
        subs.append({"start":t2s(times[0]),"end":t2s(times[1]),
                     "text":"\n".join(parts[2:])})
    return subs


# ─────────────────────────────────────────────
# 자막 타임라인
# ─────────────────────────────────────────────
def build_timeline(subtitles):
    segs = []
    for sub in sorted(subtitles, key=lambda x: x["start"]):
        start = sub["start"]
        end   = sub["end"]
        dur   = max(end - start, 0.1)
        lines = [l for l in sub["text"].split("\n") if l.strip()]
        if not lines: continue
        char_counts = [max(len(l.replace(" ","")),1) for l in lines]
        total = sum(char_counts)
        cursor = start
        for line_text, n in zip(lines, char_counts):
            line_dur = dur * (n / total)
            segs.append({"t_s":cursor,"t_e":cursor+line_dur,"text":line_text,"n_chars":n})
            cursor += line_dur
    return segs


# ─────────────────────────────────────────────
# Pillow 자막 렌더링
# ─────────────────────────────────────────────
_font = None
_char_w = {}
_canvas_h = None
_cfg = None

def init_font(cfg):
    global _font, _canvas_h, _char_w, _cfg
    _cfg = cfg
    _char_w = {}
    _font = ImageFont.truetype(FONT_PATH, cfg["font_size"])
    b = _font.getbbox("가")
    bw = cfg["font_border"]
    _canvas_h = (b[3]-b[1]) + (bw+8)*2

def cw(ch):
    if ch not in _char_w:
        b = _font.getbbox(ch)
        _char_w[ch] = b[2]-b[0]
    return _char_w[ch]

def lerp(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i]+(c2[i]-c1[i])*t) for i in range(3))

def char_color(ci, progress):
    fd = _cfg["fade_duration"]
    lit   = parse_color(_cfg["font_color_lit"])
    unlit = parse_color(_cfg["font_color_unlit"])
    if progress <= ci:       return unlit
    if progress >= ci + fd:  return lit
    return lerp(unlit, lit, (progress-ci)/fd)

def render_frame(text, progress, n):
    bw = _cfg["font_border"]
    chars = list(text)
    total_w = sum(cw(c) for c in chars)
    img  = Image.new("RGBA",(OUT_W, _canvas_h),(0,0,0,0))
    draw = ImageDraw.Draw(img)
    x = (OUT_W - total_w)//2
    b = _font.getbbox("가")
    y = (bw+8) - b[1]
    si = 0
    for ch in chars:
        w = cw(ch)
        if ch != " ":
            rgb = char_color(si, progress)
            fill = (*rgb, 255)
            blk  = (0,0,0,255)
            for dx in (-bw,-2,0,2,bw):
                for dy in (-bw,-2,0,2,bw):
                    if dx==0 and dy==0: continue
                    draw.text((x+dx,y+dy), ch, font=_font, fill=blk)
            draw.text((x,y), ch, font=_font, fill=fill)
            si += 1
        x += w
    return img.tobytes()

def build_subtitle_track(timeline, total_dur, out_path, cfg):
    init_font(cfg)
    blank = bytes(OUT_W * _canvas_h * 4)
    total_frames = int(total_dur * FPS) + 2
    print(f"  📝 자막 스트리밍: {total_frames}프레임...")

    seg_map = {}
    for seg in timeline:
        for fi in range(int(seg["t_s"]*FPS), min(int(seg["t_e"]*FPS)+1, total_frames)):
            seg_map[fi] = seg

    proc = subprocess.Popen([
        "ffmpeg","-y","-f","rawvideo","-vcodec","rawvideo",
        "-s",f"{OUT_W}x{_canvas_h}","-pix_fmt","rgba","-r",str(FPS),"-i","pipe:0",
        "-c:v","png","-pix_fmt","rgba", out_path
    ], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    cache = {}
    try:
        for fi in range(total_frames):
            seg = seg_map.get(fi)
            if seg is None:
                proc.stdin.write(blank); continue
            n   = seg["n_chars"]
            dur = max(seg["t_e"]-seg["t_s"], 0.001)
            prog = max(0.0, min(float(n), (fi/FPS - seg["t_s"])/dur*n))
            key  = (seg["text"], round(prog*20)/20)
            if key not in cache:
                cache[key] = render_frame(seg["text"], key[1], n)
            proc.stdin.write(cache[key])
            if fi % 100 == 0:
                print(f"\r    {fi/total_frames*100:.0f}%", end="", flush=True)
    finally:
        proc.stdin.close()
        proc.wait()
        print(f"\r    100% 완료   ")
    if proc.returncode != 0:
        raise RuntimeError("자막 트랙 생성 실패")
    return _canvas_h


# ─────────────────────────────────────────────
# 일정 아이템 처리
# ─────────────────────────────────────────────
def process_item(item, tmp_dir, idx):
    photo_dur = item.get("photo_duration", DEFAULT_PHOTO_DURATION)

    # 폴더 정보 출력
    pf = item.get("photo_folder", item.get("folder",""))
    vf = item.get("video_folder", "")
    print(f"\n📂 [{idx+1}] {item.get('title','?')}")
    if item.get("photo_folder") or item.get("video_folder"):
        print(f"   📸 사진폴더: {pf or '없음'}")
        print(f"   🎬 영상폴더: {vf or '없음'}")
    else:
        print(f"   📁 폴더: {pf or '없음'}")

    imgs, vids = collect_item_media(item)
    print(f"   사진 {len(imgs)}개 / 영상 {len(vids)}개")

    clips, total, ci = [], 0.0, 0
    for img in imgs:
        out = os.path.join(tmp_dir, f"c{idx:03d}_{ci:03d}.mp4")
        image_to_clip(img, photo_dur, out)
        clips.append(out); total += photo_dur; ci += 1
    for vid in vids:
        out = os.path.join(tmp_dir, f"c{idx:03d}_{ci:03d}.mp4")
        video_to_clip(vid, out)
        d = get_duration(vid)
        clips.append(out); total += d; ci += 1

    if not clips:
        out = os.path.join(tmp_dir, f"c{idx:03d}_black.mp4")
        run(["ffmpeg","-y","-f","lavfi",
             "-i",f"color=c=black:size={OUT_W}x{OUT_H}:rate={FPS}",
             "-t",str(photo_dur),"-pix_fmt","yuv420p","-c:v","libx264",out],
            "블랙 클립")
        clips.append(out); total = float(photo_dur)

    if len(clips) == 1:
        return clips[0], total

    lst = os.path.join(tmp_dir, f"list_{idx:03d}.txt")
    with open(lst,"w") as f:
        [f.write(f"file '{c}'\n") for c in clips]
    merged = os.path.join(tmp_dir, f"merged_{idx:03d}.mp4")
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",lst,"-c","copy",merged],
        f"병합 ({len(clips)}개)")
    return merged, total


# ─────────────────────────────────────────────
# 메인 파이프라인
# ─────────────────────────────────────────────
def make_video(schedule_path, audio_path=None, subtitle_path=None,
               output_path="output.mp4", cli_overrides=None):
    print("="*60)
    print("📽️  영상 제작 v2.1")
    print("="*60)

    with open(schedule_path, encoding="utf-8") as f:
        schedule = json.load(f)
    items = schedule.get("items",[])

    cfg = dict(DEFAULT_CONFIG)
    cfg.update(schedule.get("config",{}))
    if cli_overrides:
        cfg.update({k:v for k,v in cli_overrides.items() if v is not None})

    print(f"✅ 일정: {len(items)}개")
    print(f"🎨 설정: 폰트={cfg['font_size']}px | 위치={cfg['subtitle_align']}"
          f" | 전환={cfg['transition']}({cfg['transition_dur']}s)")
    print()
    for i, item in enumerate(items):
        pf = item.get("photo_folder", item.get("folder","(없음)"))
        vf = item.get("video_folder","(없음)")
        sep = "분리" if ("photo_folder" in item or "video_folder" in item) else "통합"
        print(f"  [{i+1:2d}] {item.get('title','?')} [{sep}]")
        if sep == "분리":
            print(f"       📸 {pf}")
            print(f"       🎬 {vf}")
        else:
            print(f"       📁 {pf}")

    tmp_dir = tempfile.mkdtemp(prefix="vm_")
    print(f"\n🗂️  임시폴더: {tmp_dir}")

    try:
        all_clips, all_subs, cursor = [], [], 0.0

        for idx, item in enumerate(items):
            clip, dur = process_item(item, tmp_dir, idx)
            all_clips.append(clip)
            for sub in item.get("subtitles",[]):
                all_subs.append({
                    "start": cursor + sub.get("offset",0),
                    "end":   cursor + sub.get("offset",0) + sub.get("duration",2.5),
                    "text":  sub["text"]})
            cursor += dur

        print(f"\n🔗 클립 연결...")
        raw = concat_with_transitions(
            all_clips, cfg["transition"], cfg["transition_dur"], tmp_dir)
        total_dur = get_duration(raw)

        with_audio = os.path.join(tmp_dir,"with_audio.mp4")
        if audio_path and os.path.isfile(audio_path):
            print(f"\n🎵 음성 합성: {Path(audio_path).name}")
            run(["ffmpeg","-y","-i",raw,"-i",audio_path,
                 "-c:v","copy","-c:a","aac","-b:a","192k",
                 "-shortest","-map","0:v:0","-map","1:a:0",with_audio], "음성 합성")
            total_dur = get_duration(with_audio)
        else:
            shutil.copy(raw, with_audio)

        if subtitle_path and os.path.isfile(subtitle_path):
            print(f"\n📝 SRT 로드: {Path(subtitle_path).name}")
            all_subs = parse_srt(subtitle_path) + all_subs

        if all_subs:
            print(f"\n🎨 자막 처리...")
            timeline = build_timeline(all_subs)
            print(f"  ✓ 줄 세그먼트 {len(timeline)}개")
            sub_track = os.path.join(tmp_dir,"sub_track.mp4")
            canvas_h  = build_subtitle_track(timeline, total_dur, sub_track, cfg)

            align  = cfg["subtitle_align"]
            margin = cfg["subtitle_margin"]
            y_pos  = (OUT_H-canvas_h-margin if align=="bottom" else
                      margin if align=="top" else (OUT_H-canvas_h)//2)

            print(f"\n🎬 overlay 합성...")
            run(["ffmpeg","-y","-i",with_audio,"-i",sub_track,
                 "-filter_complex",
                 f"[0:v][1:v]overlay=x=(W-w)/2:y={y_pos}:shortest=1",
                 "-c:v","libx264","-preset","fast","-crf","18",
                 "-c:a","copy", output_path], "overlay 합성")
        else:
            shutil.copy(with_audio, output_path)

        total = get_duration(output_path)
        print(f"\n{'='*60}\n✅ 완료! → {output_path}  ({total:.1f}초)\n{'='*60}")

    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ─────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────
def main():
    p = argparse.ArgumentParser(description="📽️ 영상 제작 도구 v2.1")
    p.add_argument("-s","--schedule",   required=True)
    p.add_argument("-o","--output",     default="output.mp4")
    p.add_argument("-a","--audio",      default=None)
    p.add_argument("-sub","--subtitle", default=None)
    p.add_argument("--font-size",       type=int,   default=None)
    p.add_argument("--subtitle-align",  default=None, choices=["bottom","top","middle"])
    p.add_argument("--subtitle-margin", type=int,   default=None)
    p.add_argument("--font-color-lit",  default=None)
    p.add_argument("--font-color-unlit",default=None)
    p.add_argument("--fade-duration",   type=float, default=None)
    p.add_argument("--transition",      default=None,
                   choices=["fade","slide_left","slide_right","zoom","none"])
    p.add_argument("--transition-dur",  type=float, default=None)
    args = p.parse_args()

    if not os.path.isfile(args.schedule):
        print(f"✗ 파일 없음: {args.schedule}"); return

    make_video(args.schedule, args.audio, args.subtitle, args.output,
               cli_overrides={
                   "font_size":        args.font_size,
                   "subtitle_align":   args.subtitle_align,
                   "subtitle_margin":  args.subtitle_margin,
                   "font_color_lit":   args.font_color_lit,
                   "font_color_unlit": args.font_color_unlit,
                   "fade_duration":    args.fade_duration,
                   "transition":       args.transition,
                   "transition_dur":   args.transition_dur,
               })

if __name__ == "__main__":
    main()
