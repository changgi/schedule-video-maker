#!/usr/bin/env python3
"""자막 품질 게이트 R1~R7 자체 검증 — 규칙마다 일부러 위반을 만들어 잡히는지 본다.

    python3 tests/verify_subtitle_qa.py

PASS 7항목 (R1~R7 각 1 + 정상 자막 + 줄바꿈)
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from srt_export import wrap_text  # noqa: E402
from subtitle_qa import audit  # noqa: E402

GOOD = """1
00:00:01,000 --> 00:00:03,000
2026년, 기록은 숫자로 남습니다.

2
00:00:03,200 --> 00:00:05,500
25년의 시간을 함께 봅니다.
"""


def cue(i, start, end, text):
    return f"{i}\n{start} --> {end}\n{text}\n"


def write(tmp: Path, name: str, body: str, encoding: str = "utf-8") -> Path:
    p = tmp / name
    p.write_text(body, encoding=encoding)
    return p


def rules_of(report: dict) -> set[str]:
    return {v["rule"] for v in report["violations"]}


def main() -> int:
    checks = []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        good = audit(write(tmp, "good.srt", GOOD))
        checks.append(("정상 자막 통과", good["ok"] and good["cues"] == 2
                       and good["stats"]["cps_max"] <= 20))

        overlap = audit(write(tmp, "r1.srt", cue(1, "00:00:01,000", "00:00:04,000", "첫 자막")
                              + "\n" + cue(2, "00:00:03,000", "00:00:05,000", "겹치는 자막")))
        checks.append(("R1 겹침 탐지", "R1" in rules_of(overlap)))

        fast = audit(write(tmp, "r2.srt", cue(1, "00:00:01,000", "00:00:02,000",
                                              "이 문장은 일초 안에 읽기에는 너무 길고 빠릅니다 그래서 R2에 걸립니다")))
        checks.append(("R2 빠른 읽기 탐지", "R2" in rules_of(fast)))

        long_text = audit(write(tmp, "r3.srt", cue(1, "00:00:01,000", "00:00:06,000", "가" * 50)))
        checks.append(("R3 긴 자막 탐지", "R3" in rules_of(long_text)))

        lines3 = audit(write(tmp, "r3b.srt", cue(1, "00:00:01,000", "00:00:06,000", "한 줄\n두 줄\n세 줄")))
        checks.append(("R3 3줄 탐지", "R3" in rules_of(lines3)))

        tight = audit(write(tmp, "r4.srt", cue(1, "00:00:01,000", "00:00:03,000", "첫 자막")
                            + "\n" + cue(2, "00:00:03,010", "00:00:05,000", "붙은 자막")))
        checks.append(("R4 간격 없음 탐지", "R4" in rules_of(tight)))

        empty = audit(write(tmp, "r5.srt", cue(1, "00:00:01,000", "00:00:03,000", " ")))
        checks.append(("R5 빈 자막 탐지", "R5" in rules_of(empty)))

        short = audit(write(tmp, "r6.srt", cue(1, "00:00:01,000", "00:00:01,200", "짧음")))
        checks.append(("R6 짧은 자막 탐지", "R6" in rules_of(short)))

        bom = audit(write(tmp, "r7.srt", GOOD, encoding="utf-8-sig"))
        checks.append(("R7 BOM 탐지", "R7" in rules_of(bom)))

        wrapped = wrap_text("가" * 30 + " " + "나" * 30, 42, 2)
        lines = wrapped.split("\n")
        checks.append(("줄바꿈 2줄·42자", len(lines) == 2 and all(len(ln) <= 42 for ln in lines)))

    ok_all = True
    for name, passed in checks:
        print(f"[{'PASS' if passed else 'FAIL'}] {name}")
        ok_all = ok_all and passed
    print(f"RESULT {sum(1 for _, p in checks if p)}/{len(checks)} " + ("OK" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
