"""README용 전후 비교 그림(SVG) 생성. 값은 결과 파일에서 직접 계산한다(손으로 옮기지 않음).

실행: backend/venv/Scripts/python.exe experiments/make_charts.py
출력: docs/images/results.svg
- 색은 docs/images/architecture.svg와 같다(회색=변경 전, 남색=변경 후).
- 단위가 달라 막대 길이는 같은 항목 안에서만 비교한다. 신뢰구간은 experiments/결과_정리.md에 있다.
"""

import json
import statistics
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "exp1_selfquery"))
from exp1 import percentile  # noqa: E402

FONT = "'Noto Sans KR', Pretendard, 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif"


def rows(path):
    with open(HERE / path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def build_metrics():
    """(이름, 설명, 단위, 소수 자릿수, 막대 최댓값(None이면 큰 쪽), 변경 전, 변경 후)"""
    e1 = rows("exp1_selfquery/results.jsonl")
    e2b = rows("exp2b_fix/judged.jsonl")
    e3 = [
        r
        for r in rows("exp3_cache/results.jsonl")
        + rows("exp3_cache/results_retry.jsonl")
        if r["registered_after_miss"]
    ]
    e3b = [r for r in rows("exp3_cache/negative.jsonl") if r["request_index"] > 0]
    e4_old = [r for r in rows("exp4_routing/results.jsonl") if r["version"] == "old"]
    e4_new = [
        r for r in rows("exp4_routing/results_new_fixed.jsonl") if r["version"] == "new"
    ]

    def median_of(rs, key, value):
        return percentile([r["total_ms"] for r in rs if r[key] == value], 0.5)

    def claims(arm):
        return statistics.mean(
            len(r["judge_unsupported"]) for r in e2b if r["arm"] == arm and r["context"]
        )

    def accuracy(rs):
        return 100 * sum(r["correct"] for r in rs) / len(rs)

    return [
        (
            "재질문 응답 시간",
            "같은 조건으로 다시 물을 때, 중앙값",
            "초",
            1,
            None,
            percentile([r["miss"]["total_ms"] for r in e3], 0.5) / 1000,
            percentile([r["hit"]["total_ms"] for r in e3], 0.5) / 1000,
        ),
        (
            "판매처 장애 중 응답 시간",
            "장애 상황을 넣은 실험, 중앙값",
            "초",
            1,
            None,
            median_of(e3b, "arm", "before") / 1000,
            median_of(e3b, "arm", "after") / 1000,
        ),
        (
            "검색 시간",
            "조건에 맞는 상품을 찾을 때, 중앙값",
            "ms",
            0,
            None,
            median_of(e1, "method", "before"),
            median_of(e1, "method", "after"),
        ),
        (
            "근거 없는 주장",
            "답변 하나당 평균",
            "개",
            2,
            None,
            claims("A"),
            claims("C"),
        ),
        (
            "기능 선택 정답률",
            "높을수록 좋음",
            "%",
            1,
            100,
            accuracy(e4_old),
            accuracy(e4_new),
        ),
    ]


def text(x, y, s, size, color, weight=400, anchor="start"):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
        f'fill="{color}" text-anchor="{anchor}">{escape(s)}</text>'
    )


def render(metrics):
    width, row_h, top, bar_x, bar_w = 736, 58, 16, 282, 360
    height = top * 2 + row_h * len(metrics)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}" role="img" '
        'aria-label="서비스 변경 전후 비교">',
        f'<rect width="{width}" height="{height}" fill="#fff"/>',
    ]
    for i, (name, note, unit, digits, limit, before, after) in enumerate(metrics):
        y = top + i * row_h
        if i:
            out.append(
                f'<line x1="16" x2="{width - 16}" y1="{y}" y2="{y}" stroke="#E3E5E8"/>'
            )
        out.append(text(16, y + 26, name, 13.5, "#222", 700))
        out.append(text(16, y + 43, note, 11.5, "#666"))
        scale = bar_w / (limit or max(before, after))
        for label, value, dy, fill, ink, weight in (
            ("변경 전", before, 12, "#C4C8CC", "#555", 400),
            ("변경 후", after, 32, "#1F4E79", "#1F4E79", 700),
        ):
            length = value * scale
            out.append(text(bar_x - 10, y + dy + 11, label, 11.5, ink, weight, "end"))
            out.append(
                f'<rect x="{bar_x}" y="{y + dy}" width="{length:.1f}" height="14" '
                f'fill="{fill}"/>'
            )
            shown = f"{value:,.{digits}f}{unit}"
            out.append(
                text(bar_x + length + 8, y + dy + 11.5, shown, 12.5, ink, weight)
            )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    metrics = build_metrics()
    dest = HERE.parent / "docs/images/results.svg"
    dest.write_text(render(metrics), encoding="utf-8", newline="\n")
    for name, _, unit, digits, _, before, after in metrics:
        print(f"{name}: {before:,.{digits}f}{unit} -> {after:,.{digits}f}{unit}")


if __name__ == "__main__":
    main()
