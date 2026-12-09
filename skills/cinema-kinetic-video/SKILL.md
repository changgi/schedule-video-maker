---
name: cinema-kinetic-video
description: "v2.3 — Builds broadcast-grade continuous-cinema shadowed kinetic-typography explainer videos (Korean/English) from a JSON storyboard spec: seamless B-roll, librosa/numpy beat-snapping, Lemo Opuscar film look presets, Video ShotCraft motion easing recipes, zero-garble Pillow typography, HyunsuMultilingualNeural narration, SRT caption export with R1-R7 subtitle QA gate, sidechain-ducked BGM, and moving closing clip. Also renders 9:16 split-screen recap/promo reels, and cuts silence over 1.5s out of lecture/interview footage with a non-destructive cut list (JSON/EDL) plus a verified jump-cut render."
---

# Cinema Kinetic Video Skill (v2.3)

Produces 16:9 (1280×720, 30fps, H.264/AAC) documentary & executive briefing videos,
and **9:16 (1080×1920, 30fps) split-screen recap/promo reels**.

## Core Principles & Absorbed Capabilities

1. **Continuous Shadowed Cinema** — B-roll keeps moving behind a soft dark scrim (`rgba(7,12,24,0.62)`); zero jarring white-screen cuts.
2. **Zero AI-Garbled Korean Text** — all Korean typography & animated counters are drawn deterministically with Pillow.
3. **Beat-Synced Cuts** — `--beat-sync` snaps card transitions to the nearest musical onset (`±0.35s`) through `scripts/beat_snap.py` (librosa first, numpy+ffmpeg fallback; `--self-test` for a click-track check).
4. **Film Look Presets** (`lemo-opuscar` inspired) — `spec.look`: `cinematic-navy` (default) · `golden-archive` · `noir-editorial` · `warm-documentary`.
5. **Motion Shot Recipes** (`video-shotcraft` inspired) — `card.motion`: `slideUp` (default) · `easeOutExpo` · `punchScale` · `fadeSmooth`.
6. **SRT Captions + QA gate** — `--export-srt out.srt` writes narration cues timed by measured TTS length, wraps them to ≤2 lines × 42 chars, and **runs R1–R7 QA** (`scripts/subtitle_qa.py`). UTF-8 **without BOM** by default (R7).
7. **Warm Documentary Voice** — `ko-KR-HyunsuMultilingualNeural` + `bass=g=2.5:f=140` + `sidechaincompress` BGM ducking + generous moving outro.
8. **Portable Paths & Fonts** — `--assets-root` resolves relative clip/BGM paths; Korean fonts are looked up in `fonts/`, `CINEMA_KINETIC_FONT_*` env vars, then OS defaults (Linux/macOS/Windows).

## 자막 품질 게이트 R1~R7 (v2.2 · 2026-12-08)

`whisper-subtitle-kit`의 자막 QA를 이 키트에 이식했다. `--export-srt` 직후 자동으로 돌고,
결과는 `<srt>.qa.json` 에 남는다. **자막이 나와도 검사 없이 배포하지 않는다.**

| 규칙 | 내용 | 잡는 사고 |
|---|---|---|
| R1 | 시간 역전·겹침 금지 | 앞뒤 자막이 겹쳐 한 줄이 사라짐 |
| R2 | 초당 글자 수 ≤ 20 | 너무 빨리 지나가 읽을 수 없음 |
| R3 | ≤ 42자 · 최대 2줄 | 화면을 덮거나 잘림 |
| R4 | 자막 사이 간격 ≥ 0.06초 | 붙은 자막이 깜빡임을 만듦 |
| R5 | 빈 자막 금지 | 검은 상자만 뜨는 구간 |
| R6 | 자막 1개 ≥ 0.5초 | 깜빡하고 사라짐 |
| R7 | BOM 없는 UTF-8 | 일부 플레이어에서 첫 글자 깨짐 |

```bash
python3 scripts/subtitle_qa.py out.srt                 # 종료코드 0=통과 1=반려
python3 scripts/subtitle_qa.py out.srt --max-chars 38 --json qa.json
python3 tests/verify_subtitle_qa.py                    # 규칙별 자체 검증 10항목

# 빌드에 붙여 쓰기 (기본 경고, --qa-strict 면 빌드 실패)
python3 scripts/build_cinema_kinetic.py --spec ... --out ... \
  --export-srt out.srt --qa-strict
```

- `--no-qa-srt` 로 QA 생략, `--qa-max-chars N` 으로 R3 기준 조정.
- 구형 Windows 메모장에서 첫 글자가 깨질 때만 `--srt-bom`(BOM 있음) — 그러면 R7에서 반려된다는 점을 감수한다.
- 낭독이 길어 2줄을 넘으면 **문장을 나누는 것**이 답이다(자막을 줄이거나 narration 을 쪼갠다). QA는 그 사실을 알려 줄 뿐, 글자를 버리지 않는다.

## 무음 자동 컷 & 리듬 압축 (v2.3 · 2026-12-09)

강의·회의·인터뷰 원본에서 **1.5초(설정 가능) 이상의 무음**만 걷어 리듬을 압축한다.
`ffmpeg silencedetect` 로 탐지해 **비파괴 컷 리스트(JSON/EDL)** 를 먼저 만들고, 그 리스트대로
이어 붙인 편집본을 **검증까지** 하고 낸다. 원본 파일은 건드리지 않는다.

```bash
# 1) 탐지 → 컷 리스트 + Premiere/Resolve 용 EDL
python3 scripts/silence_cut.py detect 강의.mp4 --json plan.json --edl cut.edl

# 2) 렌더 → 3) 검증 (run 은 한 번에)
python3 scripts/silence_cut.py render --plan plan.json --out 강의_컷.mp4
python3 scripts/silence_cut.py verify --plan plan.json --out 강의_컷.mp4
python3 scripts/silence_cut.py run 강의.mp4 --out 강의_컷.mp4 --json plan.json --edl cut.edl

python3 tests/verify_silence_cut.py        # 합성 자산으로 27항목 자체 검증
```

| 옵션 | 기본 | 뜻 |
|---|---|---|
| `--min-silence` | 1.5 | 이 길이 이상의 무음만 자른다 |
| `--noise` | -30dB | 이보다 조용하면 무음(silencedetect) |
| `--pad` | 0.12 | 컷 양쪽에 남기는 숨 — 말끝이 잘리지 않게 |
| `--min-keep` | 0.35 | 이보다 짧게 남는 구간은 이웃 컷에 흠수(깜박임 방지) |
| `--merge-gap` | 0.15 | 가까운 컷은 하나로 |
| `--max-removed` | 0.6 | 제거 비율이 넘으면 경고(임계값 오설정 의심) |

산출물 해부

- **plan.json** — `silences`(원래 무음) · `cuts`(패드 적용 후 실제 컷) · `keeps`(남는 구간) · `summary`(제거 초·비율·예상 길이·프레임) · `warnings`
- **cut.edl** — CMX3600, 구간마다 `V`/`A` 이벤트 2줄. 레코드 타임코드를 **프레임 정수로 누적**해 1프레임 틈도 없다
- **결과 검증** — 결과 길이 = 계산값(±0.30초) · 영상/음성 스트림 유지 · 영상/음성 길이 동기 · 원본보다 짧음

주의와 한계

- **판단은 사람 몫이다.** 1.5초 이상의 침묵을 전부 자르면 감정의 여운도 사라진다. `--min-silence 2.5`나 `--pad 0.3`로 보수적으로 운용하고, 결과는 반드시 이어 본다.
- **프리미어에서 마저 편집하려면 EDL을 쓴다.** 렌더본은 `ffmpeg`이 만든 새 파일(클립 단위 insert·ripple delete 는 NLE 안에서만 된다). 컷 판단을 그대로 넘기고 싶을 때 EDL이 그 역할을 한다.
- **영상·음성 동시 컷** — 필터 그래프에서 `trim`/`atrim`을 같은 구간으로 걸고 `concat` 한다. 한쪽만 자르면 동기가 어깃나므로 `verify`가 A/V 길이 차를 확인한다.
- **화면 전환 검출이 아니다.** 장면 경계는 보지 않는다. 컷이 어색하면 `--pad`를 늘리거나 그 구간을 수동으로 살린다.

## 9:16 Split-Screen Reels (v2.2 · 2026-12-08)

어젯밤·오늘 만든 리캡·홍보 릴스(성과 리캡 26초 · MCP 3종 홍보)를 한 장의 스펙 JSON 으로 다시 만든다.

- **상단** — 16:9 하이라이트 카드: 컷마다 켄번즈(1.0→1.055) · 블러 글로우 · 둥근 마스크, 컷 경계는 비트에 맞춤
- **하단** — 캡컷 스타일 타임라인 UI: 룰러 · V1 썸네일 3분할 · A1 파형 · BEAT 0.5초 격자(+온셋 밝은 눈금) · 재생헤드 고정 · READY 인포바
- **오디오** — `loudnorm` **2패스(linear)** 로 **-16 LUFS**(TP -1.5, LRA 11) 정규화 후 실측값을 화면·리포트에 기록. BGM 이 짧으면 `apad` 로 늘려 영상이 잘리지 않는다
- **검수** — `review/contact_sheet.png` 에 **6~9컷**을 캡션과 함께 자동 생성(사람이 5초에 훑는 검수용)
- **리포트** — `<out>.json` 에 해상도·길이·fps·BPM·온셋 수·실측 LUFS·검수시트 경로

```bash
# 실제 릴스(스펙 예시: presets/recap-916.json, assets-root=/workspace)
python3 scripts/reels_split916.py --spec presets/recap-916.json --assets-root /workspace \
  --out ../deliverables/reels916-harness-20261208/recap-916-v1.mp4

# 빠른 확인 — 영상 없이 검수시트만 / 270×480 미리보기 / 특정 시각 스틸
python3 scripts/reels_split916.py --spec spec.json --dry-run
python3 scripts/reels_split916.py --spec spec.json --scale 0.25 --out preview.mp4
python3 scripts/reels_split916.py --spec spec.json --stills 1.5,6.0,24.0

python3 tests/verify_reels_split916.py        # 합성 자산으로 구조·길이·음량·검수시트·리포트 21항목
```

스펙 필드: `width`·`height`·`fps`·`clip_sec`·`preroll`·`outro_sec`·`target_lufs`·`review_cuts`·`brand{kicker,title,subtitle,accent,accent2,footer_left,footer_right}`·`outro{title,subtitle,stat,url,closing}`·`bgm`·`clips[{image,title,sub,label,tag}]`·`beat{bpm}`.

## v2.2 수정 — 클로징 클립이 있을 때 렌더 실패

`closing_clips` 가 있으면 낭독 오디오 입력 번호가 클로징 클립 수만큼 밀리는데, 이전 코드는
`vo_start_idx = ov_idx + 1` 로 고정해 두어 `Stream specifier ':a' matches no streams` 로 렌더가
실패했다. `vo_start_idx = ov_idx + 1 + len(closing_clips)` 로 고쳤다(2026-12-08, 실측 빌드로 확인).
스펙 필드 순서가 바뀌면 이 계산도 함께 본다.

## Quick Usage

```bash
python3 -m pip install -r requirements.txt   # edge-tts, Pillow, numpy (+ ffmpeg, librosa optional)

python3 scripts/build_cinema_kinetic.py --spec presets/song-changgi.json \
  --assets-root /workspace --beat-sync --export-srt /workspace/downloads/out.srt \
  --out /workspace/downloads/out.mp4

python3 tests/verify_cinema_kinetic.py --video /workspace/downloads/out.mp4 --spec presets/song-changgi.json
python3 tests/verify_subtitle_qa.py
python3 scripts/beat_snap.py --self-test
```

## Spec fields

`total_duration` · `look` · `opening_clips`/`mid_clips`/`closing_clips` (`{path, ss, dur, vf?}`) · `overlay_window` (`{start, duration}`) ·
`cards` (`{start, end, pill, top_label, main_text, main_size, main_color, count_from, count_to, count_fmt, count_sec, sub_label, sub_color, motion}` — start/end are overlay-relative seconds) ·
`narrations` (`{at, narration}`) · `voice` · `bgm`.

## Synced copies

The same v2.2 kit lives in `changgi/kofiu-ai-lecture-2026` (`tools/cinema-kinetic-harness/`) and
`changgi/schedule-video-maker` (`skills/cinema-kinetic-video/`); keep the three copies byte-identical
(scripts·tests·presets·SKILL.md·README.md). Each copy keeps its own `requirements.txt` and `ci/`
template, updated together when the kit changes.
