# cinema-kinetic-video v2.3 — 시네마 키네틱 영상 제작 키트

계속 흐르는 시네마 B-roll 위에 **Pillow로 결정적으로 그린 한글 숫자·문장**을 얹고,
따뜻한 한국어 낭독과 덕킹된 BGM을 붙여 1280×720 30fps MP4를 뽑는 키트입니다.
「숫자로 보는 FIU 25주년」(51초) 영상을 실제로 낳은 파이프라인을 그대로 담았습니다.

**v2.2** — 9:16 분할 스크린 리캡·홍보 릴스(`scripts/reels_split916.py`, 2패스 `-16 LUFS`,
검수 시트)와 **자막 품질 게이트 R1~R7**(`scripts/subtitle_qa.py`)을 더했습니다.
자막은 이제 BOM 없는 UTF-8로, 줄당 42자·최대 2줄로 접혀 나오고 `--export-srt` 직후 검사가 돕니다.

**v2.3** — **무음 자동 컷**(`scripts/silence_cut.py`). 1.5초 이상 침묵만 골라 비파괴 컷 리스트
(JSON·EDL)를 만들고, 그대로 이어 붙인 편집본을 렌더한 뒤 길이·A/V 동기까지 검증합니다.

```
cinema-kinetic-harness/
├── SKILL.md                        ← 규칙·사용법·스펙 필드 (먼저 읽기)
├── requirements.txt                ← edge-tts, Pillow, numpy (+ librosa 선택, ffmpeg 별도)
├── scripts/build_cinema_kinetic.py ← JSON 스토리보드 → MP4 (--beat-sync · --export-srt + 자막 QA)
├── scripts/subtitle_qa.py          ← 자막 R1~R7 검사 (SRT·VTT, 종료코드 0/1)
├── scripts/srt_export.py           ← .srt 생성 — 줄바꿈(≤2줄·42자) · BOM 없음
├── scripts/beat_snap.py            ← BGM 온셋 검출(librosa → numpy+ffmpeg 폴백) · ±0.35s 컷 스냅
├── scripts/reels_split916.py       ← 9:16 분할 스크린 릴스 (상단 하이라이트 + 하단 타임라인 UI)
├── scripts/silence_cut.py          ← 1.5초+ 무음 자동 컷 (컷 리스트 JSON/EDL → 점프컷 렌더 → 검증)
├── presets/fiu-25th.json           ← 실제 사용한 51초 최종 레시피
├── presets/song-changgi.json       ← 44초 소개 영상(필름룩 + 모션 4종 + 비트싱크)
├── presets/recap-916.json          ← 9:16 리캡 릴스 레시피
├── tests/verify_cinema_kinetic.py  ← ffprobe 6항목 검증
├── tests/verify_subtitle_qa.py     ← 자막 QA 규칙별 자체 검증 10항목
├── tests/verify_reels_split916.py  ← 릴스 구조·길이·음량·검수시트·리포트 21항목
├── tests/verify_silence_cut.py     ← 무음 컷 탐지·EDL·렌더·검증 27항목
└── ci/verify-cinema-kinetic.yml    ← GitHub Actions 정의(복사해서 사용)
```

## v2.2 기능

| 기능 | 쓰는 법 | 결과 |
|---|---|---|
| 자막 QA | `--export-srt out.srt` (자동) · `--qa-strict` | R1~R7 검사 → `<srt>.qa.json`, 위반 시 요약 출력 |
| 자막 줄바꿈 | 자동 | 한 자막 ≤2줄 · 줄당 ≤42자 |
| BOM | 기본 없음 · `--srt-bom` | R7(무BOM) 통과, 구형 메모장은 선택 |
| 9:16 릴스 | `reels_split916.py --spec ...` | 1080×1920 · 2패스 -16 LUFS · 검수 시트 6~9컷 |
| 비트싱크 | `--beat-sync` | BGM 온셋에 카드 컷 ±0.35초 스냅 |
| 필름룩·모션 | `spec.look` · `card.motion` | 4종씩 |
| 무음 컷 | `silence_cut.py run 강의.mp4 --out 컷.mp4 --json plan.json --edl cut.edl` | 1.5초+ 침묵 제거 · EDL · 검증 리포트 |

## 무음 자동 컷 (v2.3)

강의·회의·인터뷰 원본에서 침묵만 걷어내 리듬을 압축합니다. **판단(어떤 말을 살릴지)은 사람 몫**이고,
기계가 정해도 되는 것(임계값 이상의 무음)만 자릅니다. 원본은 건드리지 않습니다.

```bash
python3 scripts/silence_cut.py run 강의.mp4 --out 강의_컷.mp4 --json plan.json --edl cut.edl
python3 scripts/silence_cut.py detect 강의.mp4 --min-silence 2.5 --pad 0.3   # 보수적으로
python3 tests/verify_silence_cut.py                                          # 27항목 자체 검증
```

- `plan.json` — `silences`·`cuts`·`keeps`·`summary`(제거 초 · 비율 · 예상 길이 · 프레임)·`warnings`
- `cut.edl` — CMX3600, 구간마다 V/A 2줄, 레코드 타임코드를 프레임 정수로 누적 → 1프레임 틈 없음
- 렌더 후 **길이 = 계산값(±0.30초) · A/V 스트림 유지 · 영상/음성 길이 동기**를 자동 확인

| 옵션 | 기본 | 뜻 |
|---|---|---|
| `--min-silence` | 1.5 | 이 길이 이상의 무음만 자른다 |
| `--noise` | -30dB | 이보다 조용하면 무음 |
| `--pad` | 0.12 | 컷 양쪽에 남기는 숨 |
| `--min-keep` | 0.35 | 더 짧게 남는 구간은 이웃 컷에 흡수 |
| `--max-removed` | 0.6 | 제거 비율이 넘으면 경고 |

## 검증

```bash
python3 tests/verify_subtitle_qa.py     # 10/10 PASS
python3 tests/verify_silence_cut.py     # 27/27 PASS
python3 scripts/subtitle_qa.py out.srt  # 종료코드 0 = 통과
python3 scripts/beat_snap.py --self-test
python3 tests/verify_cinema_kinetic.py --video out.mp4 --spec presets/fiu-25th.json
python3 tests/verify_reels_split916.py
```

## 동기화 사본

같은 v2.2 키트가 `changgi/kofiu-ai-lecture-2026`(`tools/cinema-kinetic-harness/`)와
`changgi/schedule-video-maker`(`skills/cinema-kinetic-video/`)에 들어 있습니다.
`scripts/`·`tests/`·`presets/`·`SKILL.md`·`README.md`는 **세 곳이 같아야** 합니다.
사본마다 `requirements.txt`와 `ci/` 템플릿은 그 저장소 사정에 맞게 함께 갱신합니다.
