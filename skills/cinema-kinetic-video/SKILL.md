---
name: cinema-kinetic-video
description: "v2.0 — Builds broadcast-grade continuous-cinema shadowed kinetic-typography explainer videos (Korean/English) from a JSON storyboard spec: seamless B-roll, librosa/numpy beat-snapping, Lemo Opuscar film look presets, Video ShotCraft motion easing recipes, zero-garble Pillow typography, HyunsuMultilingualNeural narration, sidechain-ducked BGM, and moving closing clip."
---

# Cinema Kinetic Video Skill (v2.0)

일정·안내 영상에 **숫자와 핵심 문장을 시네마처럼 얹는** 제작 스킬입니다.
이 저장소의 `video_maker.py`가 사진·영상 폴더를 이어 붙이는 "일정 낭독형"이라면,
이 키트는 **계속 흐르는 B-roll 위에 큰 숫자·문장을 결정적으로 그려** 데이터 브리핑·기관 소개·오프닝 필름을 만듭니다.

16:9(1280×720, 30fps, H.264/AAC) · `-movflags +faststart` 로 웹·USB 어디서든 바로 재생됩니다.

## Core Principles (Learned & Locked)

1. **No jarring white-screen cuts** — B-roll은 끊지 않는다. 어두운 비네트 스크림(`rgba(7,12,24,0.62)` + 라운드 유리 프레임)만 얹어 데이터 구간이 오프닝·클로징과 한 몸처럼 이어지게 한다.
2. **Zero AI-garbled Korean text** — 한글 숫자·문장은 AI 영상 생성기에 맡기지 않고 Pillow로 결정적으로 그린다(`NotoSansKR-700.ttf` · `NotoSansKR-500.ttf`).
3. **Warm Documentary Voice** — `ko-KR-HyunsuMultilingualNeural` + 저역 EQ(`bass=g=2.5:f=140`), BGM은 `sidechaincompress`(`threshold=0.02:ratio=4`)로 덕킹.
4. **Unhurried Moving Outro** — 실제 움직이는 클로징 클립 + 2.4초 영상/3.5초 오디오 페이드아웃(총 8.5초 이상).
5. **Web-ready by default** — moov 앞머리(faststart), 720p AVC High@4.0, AAC 스테레오.

## v2.0 — 비트싱크 · 필름룩 · 모션샷

| 기능 | 쓰는 법 | 동작 |
|---|---|---|
| **비트싱크** | `--beat-sync` | `scripts/beat_snap.py` 가 BGM 온셋을 검출해 카드 컷을 가장 가까운 온셋에 `±0.35s` 안에서 스냅한다. librosa 우선, 없거나 실패하면 numpy+ffmpeg 폴백(무설치 동작). 앞 카드와 최소 0.8초·오버레이 끝 0.3초 여유를 지키고 `[beat-sync] onsets=… cards=… moved=… #2:4.5→4.29` 로 보고한다 |
| **필름룩** (`lemo-opuscar` 영감) | `spec.look` | `cinematic-navy`(기본) · `golden-archive` · `noir-editorial` · `warm-documentary` — 색보정(`eq`/`colorbalance`/`hue`) + 비네트 |
| **모션샷** (`video-shotcraft` 영감) | `card.motion` | `slideUp`(기본) · `easeOutExpo`(빠른 감속) · `punchScale`(작게 시작해 타이틀 팝) · `fadeSmooth`(이동 없이 알파 페이드) |
| **자막 내보내기** | `--export-srt out.srt` | TTS로 만든 낭독 구간의 실제 길이를 재서 `{at}` 시작·정확한 종료의 `.srt`(UTF-8 BOM)를 남긴다 — 유튜브·프레젠테이션 자막용 |

`presets/song-changgi.json` 이 세 기능을 모두 쓴 참고 레시피입니다(필름룩 + 모션 4종 + 비트싱크, 44초).

## Quick Usage

```bash
python3 -m pip install -r skills/cinema-kinetic-video/requirements.txt   # edge-tts, Pillow, numpy (+ ffmpeg 별도)

# 렌더: 스펙의 상대 경로(clips·bgm)는 --assets-root 기준으로 찾는다
python3 skills/cinema-kinetic-video/scripts/build_cinema_kinetic.py \
  --spec skills/cinema-kinetic-video/presets/fiu-25th.json \
  --assets-root . --out output_cinema.mp4

# 비트싱크까지: 카드 컷을 BGM 온셋에 맞추고 자막도 뽑는다
python3 skills/cinema-kinetic-video/scripts/build_cinema_kinetic.py \
  --spec skills/cinema-kinetic-video/presets/song-changgi.json \
  --assets-root . --beat-sync --export-srt output_cinema.srt --out output_cinema.mp4

# 검증: ffprobe 6항목(스트림·해상도·코덱·길이) · 비트 검출기 자가 검증
python3 skills/cinema-kinetic-video/tests/verify_cinema_kinetic.py \
  --video output_cinema.mp4 --spec skills/cinema-kinetic-video/presets/fiu-25th.json
python3 skills/cinema-kinetic-video/scripts/beat_snap.py --self-test
```

- **폰트**: `skills/cinema-kinetic-video/fonts/` 에 `NotoSansKR-700.ttf`·`NotoSansKR-500.ttf` 를 두거나 `CINEMA_KINETIC_FONT_BOLD` / `CINEMA_KINETIC_FONT_REGULAR` 환경변수로 지정한다. 없으면 OS 기본 한글 폰트(리눅스 Noto/Nanum, macOS AppleSDGothicNeo, Windows 맑은 고딕)를 찾는다.
- **원본 소재**: `presets/fiu-25th.json` 은 실제 방송용으로 쓴 최종 레시피(51초)다. `path` 들은 원본 B-roll·BGM 이름이므로 같은 이름으로 `--assets-root` 아래에 두거나 `path` 를 바꾼다.
- **librosa는 선택**: 설치하면 정밀 온셋 검출, 없으면 numpy+ffmpeg 폴백으로 같은 `--beat-sync` 가 동작한다.

## Storyboard spec (핵심 필드)

| 필드 | 의미 |
|---|---|
| `total_duration` | 완성 길이(초) — 검증 스크립트가 ±0.5초로 대조 |
| `look` | 필름룩 프리셋 이름(선택, 기본 `cinematic-navy`) |
| `opening_clips` / `mid_clips` / `closing_clips` | `{path, ss, dur, vf?}` — 무음 B-roll. `mid_clips` 위에 숫자 오버레이가 얹힌다 |
| `overlay_window` | `{start, duration}` — 숫자 패널이 켜지는 구간 |
| `cards` | `{start, end, pill, top_label, main_text, main_size, main_color, count_from, count_to, count_fmt, count_sec, sub_label, sub_color, motion}` — `start`/`end` 는 오버레이 시작 기준 상대 초 |
| `narrations` | `{at, narration}` — `at` 초에 한국어 낭독(edge-tts) |
| `voice` / `bgm` | 낭독 음성 / 배경음악 경로 |

**새 영상 만드는 법**: 스펙을 복사해 `title` · `cards` · `narrations` · `total_duration` 만 갈아 끼우면 된다.
연간 일정 안내라면 `cards` 를 월별 항목(제목·핵심 수치)으로 바꾸고 `video_maker.py` 의 클립을 `mid_clips` 로 넣으면 같은 톤의 브리핑 영상이 된다.

## CI

`skills/cinema-kinetic-video/ci/verify-cinema-kinetic.yml` — `.github/workflows/` 로 복사하면 이 키트·스펙이 바뀐 push/PR에서
스크립트 문법 + `beat_snap --self-test` + ffprobe 6항목을 검사한다
(GitHub App 연결에 `Workflows` 쓰기 권한이 없으면 그 파일만 푸시가 거부되니 저장소 화면에서 직접 추가).
