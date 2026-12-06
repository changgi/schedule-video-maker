# cinema-kinetic-video v2.0 — 시네마 키네틱 영상 제작 키트

계속 흐르는 시네마 B-roll 위에 **Pillow로 결정적으로 그린 한글 숫자·문장**을 얹고,
따뜻한 한국어 낭독과 덕킹된 BGM을 붙여 1280×720 30fps MP4를 뽑는 키트입니다.
「숫자로 보는 FIU 25주년」(51초) 영상을 실제로 낳은 파이프라인을 그대로 담았습니다.

**v2.0** — 카드 컷을 음악 온셋에 붙이고(`--beat-sync` · `scripts/beat_snap.py`), 필름룩(`spec.look` 4종),
카드 모션(`card.motion` 4종)을 더했습니다. 기존 `fiu-25th.json` 은 그대로 렌더됩니다.

```
skills/cinema-kinetic-video/
├── SKILL.md                        ← 규칙·사용법·스펙 필드 (먼저 읽기)
├── requirements.txt                ← edge-tts, Pillow, numpy (+ librosa 선택, ffmpeg 별도)
├── scripts/build_cinema_kinetic.py ← JSON 스토리보드 → MP4 (--assets-root · --beat-sync · OS별 폰트 탐색)
├── scripts/beat_snap.py            ← BGM 온셋 검출(librosa → numpy+ffmpeg 폴백) · ±0.35s 컷 스냅 · --self-test
├── scripts/srt_export.py           ← `--export-srt` 용 — 낭독 구간 실측 길이로 .srt(UTF-8 BOM) 생성
├── presets/fiu-25th.json           ← 실제 사용한 51초 최종 레시피
├── presets/song-changgi.json       ← v2.0 참고 레시피(필름룩 + 모션 4종 + 비트싱크, 44초)
├── tests/verify_cinema_kinetic.py  ← ffprobe 6항목 검증
└── ci/verify-cinema-kinetic.yml    ← GitHub Actions 정의(복사해서 사용)
```

## v2.0 기능

| 기능 | 쓰는 법 | 결과 |
|---|---|---|
| 비트싱크 | `--beat-sync` | BGM 온셋을 검출해 카드 컷을 가장 가까운 온셋에 ±0.35초 안에서 맞춘다 |
| 필름룩 | `spec.look` | `cinematic-navy`(기본) · `golden-archive` · `noir-editorial` · `warm-documentary` |
| 모션샷 | `card.motion` | `slideUp`(기본) · `easeOutExpo` · `punchScale` · `fadeSmooth` |
| 자막 내보내기 | `--export-srt out.srt` | 낭독 시작(`at`)과 TTS 실측 길이로 `.srt`(UTF-8 BOM)를 만든다 — 영상과 같은 스펙에서 뽑힌다 |

`librosa` 는 선택입니다. 없으면 numpy+ffmpeg 폴백으로 같은 결과를 냅니다.

## 이 저장소의 다른 도구와의 관계

| 도구 | 쓰임 |
|---|---|
| `video_maker.py` (루트) | 사진·영상 폴더 + `schedule.json` → **일정 낭독형** 월별 홍보 영상(카라오케 자막) |
| `skills/cinema-kinetic-video/` | JSON 스토리보드 → **데이터·브리핑·오프닝** 시네마 키네틱 영상(큰 숫자·문장) |

일정 영상의 클립을 이 키트의 `mid_clips` 로 넣으면, 같은 소재로 "숫자로 말하는" 버전을 한 번 더 뽑을 수 있습니다.

## 검증

```bash
python3 skills/cinema-kinetic-video/tests/verify_cinema_kinetic.py \
  --video output_cinema.mp4 --spec skills/cinema-kinetic-video/presets/fiu-25th.json

python3 skills/cinema-kinetic-video/scripts/beat_snap.py --self-test
```

6항목: 비디오 스트림 · 오디오 스트림 · 1280×720 · H.264 · AAC 스테레오 · 길이(±0.5초). `ffmpeg`/`ffprobe` 만 필요합니다.
