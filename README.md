# 📽️ 일정 기반 영상 자동 제작 도구 (schedule-video-maker)

> 🔗 **쇼케이스 사이트**: https://schedule-video-maker.archives.ai.kr/ · 저장소는 **public** 입니다.

`schedule.json` 한 장과 사진/영상 폴더만 있으면 **12개월 일정 홍보 영상**을 자동으로 만드는 도구입니다.
월별 항목마다 제목·사진/영상 폴더·사진 표시 시간·자막(카라오케 하이라이트)을 지정하고, 세로/가로 자막 위치·색·전환 효과를 CLI로 덮어쓸 수 있습니다.

## 아카이브 정보

| 항목 | 내용 |
|---|---|
| 원본 | Claude 웹세션 「일정 기반 영상 자동 제작 도구」 (2026-03-11, 30메시지) |
| 세션 URL | https://claude.ai/chat/cda0e518-ab90-478b-b00a-2e8f1de1ea62 |
| 산출물 | `video_maker.py`(19.6KB) + `schedule.json`(4.1KB), 원본 실행 결과 `karaoke_v7.mp4` |
| 아카이브 정리 | 2026-12-06 (스캔 0건, public) |

## 구성

```
.
├── video_maker.py     # 영상 생성기 v2.1 (Pillow + FFmpeg)
├── schedule.json      # 12개월 일정 정의 (config + items[])
├── media/             # 사용자가 채우는 입력 폴더 (저장소에는 비어 있음)
│   ├── 01_january/{photos,videos}/
│   ├── 02_february/…
│   └── …
├── skills/
│   └── cinema-kinetic-video/   # 🎬 시네마 키네틱 영상 제작 키트 (아래 설명)
└── output.mp4         # 생성 결과 (기본값)
```

## 🎬 시네마 키네틱 영상 제작 키트 v2.2 — `skills/cinema-kinetic-video/`

일정 낭독형(`video_maker.py`)과 별개로, **계속 흐르는 시네마 B-roll 위에 큰 숫자·문장을 얹는** 데이터 브리핑 영상 키트를 함께 넣었습니다.
「숫자로 보는 FIU 25주년」 51초 영상을 실제로 낳은 파이프라인 그대로입니다(1280×720 · 30fps · H.264/AAC · faststart).
**v2.0** 에서 렌더 컷을 음악에 붙이고(`--beat-sync`), 필름룩(`spec.look` 4종)과 카드 모션(`card.motion` 4종)을 더했습니다.
**v2.2**(2026-12-08) 에서는 9:16 분할 스크린 리캡·홍보 릴스(2패스 `-16 LUFS` · 검수 시트)와 **자막 품질 게이트 R1~R7** 을 더했습니다 — `--export-srt` 직후 자동 검사, 결과는 `<srt>.qa.json`.

| 파일 | 역할 |
|---|---|
| `SKILL.md` | `cinema-kinetic-video` 스킬 — 8원칙·사용법·스토리보드 스펙 필드·자막 QA·v2.2 기능 |
| `scripts/build_cinema_kinetic.py` | JSON 스토리보드 → MP4. `--assets-root`로 상대 경로를 풀고, `--beat-sync`·`spec.look`·`card.motion`을 적용하며, 한글 폰트를 `fonts/`·OS 기본값에서 찾는다 |
| `scripts/beat_snap.py` | BGM 온셋 검출(librosa 우선 → numpy+ffmpeg 폴백) · 카드 컷 ±0.35초 스냅 · `--self-test` |
| `scripts/srt_export.py` | `--export-srt` 자막 — 실측 길이로 `.srt` 생성, 줄당 42자·최대 2줄로 접고 BOM 없이 저장(R7) |
| `scripts/subtitle_qa.py` | 자막 품질 게이트 R1~R7(SRT·VTT) — 역전·CPS·길이·간격·빈자막·짧음·BOM, 종료코드 0/1 |
| `scripts/reels_split916.py` | 9:16(1080×1920) 분할 스크린 리캡·홍보 릴스 — 상단 하이라이트 + 하단 타임라인 UI, 2패스 -16 LUFS, 검수 시트 |
| `presets/fiu-25th.json` | 실제 방송용 최종 레시피(51초 · 카드 8장 · 낭독 5줄) |
| `presets/song-changgi.json` | v2.0 참고 레시피 — 필름룩 + 모션 4종 + 비트싱크(44초) |
| `presets/recap-916.json` | 9:16 리캡 릴스 레시피(v2.2) |
| `tests/verify_cinema_kinetic.py` | ffprobe 6항목 검증(스트림·1280×720·H.264·AAC 스테레오·길이 ±0.5초) |
| `tests/verify_subtitle_qa.py` | 자막 QA 규칙별 자체 검증 10항목 |
| `tests/verify_reels_split916.py` | 릴스 구조·길이·음량·검수시트·리포트 21항목 |
| `ci/verify-cinema-kinetic.yml` | GitHub Actions 정의 — `.github/workflows/`로 복사하면 켜진다(beat_snap·자막 QA 자가 검증 + 스펙 + 샘플 ffprobe) |

```bash
python3 -m pip install -r skills/cinema-kinetic-video/requirements.txt   # edge-tts · Pillow · numpy (+ ffmpeg, librosa 선택)

python3 skills/cinema-kinetic-video/scripts/build_cinema_kinetic.py \
  --spec skills/cinema-kinetic-video/presets/fiu-25th.json \
  --assets-root . --out output_cinema.mp4

# 비트싱크 + 필름룩 + 모션 (+ 자막)
python3 skills/cinema-kinetic-video/scripts/build_cinema_kinetic.py \
  --spec skills/cinema-kinetic-video/presets/song-changgi.json \
  --assets-root . --beat-sync --export-srt output_cinema.srt --out output_cinema_v2.mp4

python3 skills/cinema-kinetic-video/tests/verify_cinema_kinetic.py \
  --video output_cinema.mp4 --spec skills/cinema-kinetic-video/presets/fiu-25th.json
python3 skills/cinema-kinetic-video/scripts/beat_snap.py --self-test
```

새 영상은 `presets/fiu-25th.json` 을 복사해 `title` · `cards` · `narrations` · `total_duration` 만 바꾸면 됩니다.
일정 영상에 쓰는 클립을 `mid_clips` 로 넣으면 같은 소재로 “숫자로 말하는” 버전을 한 번 더 뽑을 수 있습니다.


## 요구 사항

- Python 3.9+ · `Pillow`
- **FFmpeg** (PATH에 있어야 함)
- 한글 폰트: 기본값 `/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc`
  (Windows/macOS는 `video_maker.py`의 `FONT_PATH`를 해당 경로로 바꾸세요)

```bash
pip install pillow
# Ubuntu: sudo apt install ffmpeg fonts-noto-cjk
```

## 실행

```bash
python video_maker.py -s schedule.json -o output.mp4
```

| 옵션 | 설명 | 기본(config) |
|---|---|---|
| `-s, --schedule` | 일정 JSON (필수) | — |
| `-o, --output` | 출력 MP4 | `output.mp4` |
| `-a, --audio` | 배경 음악/음성 파일 | 없음 |
| `-sub, --subtitle` | 외부 자막 파일(SRT) | 없음 |
| `--font-size` | 자막 폰트 크기 | 88 |
| `--subtitle-align` | `bottom` / `top` / `middle` | `bottom` |
| `--subtitle-margin` | 자막 여백(px) | 70 |
| `--font-color-lit` | 현재 읽는 줄 색 `R,G,B` | `255,255,255` |
| `--font-color-unlit` | 나머지 줄 색 `R,G,B` | `136,136,136` |
| `--fade-duration` | 줄 페이드(초) | 0.15 |
| `--transition` | `fade` / `slide_left` / `slide_right` / `zoom` / `none` | `fade` |
| `--transition-dur` | 전환 길이(초) | 0.5 |

> **CLI가 항상 `schedule.json`의 `config`보다 우선**합니다. 기본값을 바꾸려면 JSON의 `config`를 고치고, 한 번만 다르게 뽑으려면 CLI 옵션을 쓰세요.

## schedule.json 스키마

```json
{
  "config": { "font_size": 88, "subtitle_align": "bottom", "transition": "fade" },
  "items": [
    {
      "title": "1월 - 신년 교육 개강",
      "photo_folder": "media/01_january/photos",
      "video_folder": "media/01_january/videos",
      "photo_duration": 4,
      "subtitles": [
        { "offset": 0.5, "duration": 3.0, "text": "새해의 시작과 함께\n교육이 시작됩니다" }
      ]
    }
  ]
}
```

- `photo_folder` / `video_folder`는 분리 지정하며, 예전처럼 `folder` 하나로 통합 지정도 지원(하위호환).
- 폴더가 비어 있거나 지정 파일이 없으면 **블랙 클립으로 대체**해 렌더링이 중단되지 않습니다.
- 출력 규격 1920×1080 / 25fps, 사진 기본 표시 4초.

## 활용

- 기관·교육과정 **연간 일정 홍보 영상**
- 강의 오프닝의 월별 커리큘럼 소개
- 이벤트 캘린더를 카라오케 자막으로 읽어주는 짧은 SNS 영상(9:16은 `OUT_W/OUT_H` 조정)
- **숫자·성과 브리핑** — `skills/cinema-kinetic-video/` 로 같은 소재를 시네마 키네틱 버전으로(오프닝 필름·데이터 카드·클로징)

## 보안

- 커밋 전 비밀키 전수 스캔 0건. `.env`·`private/`·키 패턴은 `.gitignore`로 차단.
- 입력 미디어(사진·영상·음원)는 저작권 확인 후 사용하세요. `.gitignore`가 `media/**` 원본과 `*.mp4`를 제외합니다.
