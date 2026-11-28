"""Command line capture, with optional Playwright dependency and no publishing."""

import argparse
import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import Scenario, capture_page, parse_scenario, unavailable, write_bundle

# 기본 출력은 실행 위치와 상관없이 저장소 루트의 tmp/ (gitignore `/tmp/` 대상, 이슈 #9)
REPO_ROOT = Path(__file__).resolve().parents[1]


def _utf8_unless_console(stream: Any) -> bool:
    """파이프·리다이렉트면 UTF-8로 (Windows 기본 cp949로 한글이 깨짐).
    콘솔이거나 사용자가 PYTHONIOENCODING으로 직접 정했으면 그대로 둔다."""
    if stream.isatty() or os.environ.get("PYTHONIOENCODING"):
        return False
    stream.reconfigure(encoding="utf-8")
    return True


def run(scenario: Scenario, output: Path) -> int:
    output.mkdir(parents=True, exist_ok=False)
    results = []
    browser_failed = False
    # 시작 전 예외는 '브라우저 없음', 시작 뒤 예외는 촬영 중 오류로 구분한다 (이슈 #9)
    error_kind = "browser_unavailable"
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as runtime:
            browser = runtime.chromium.launch()
            error_kind = "capture_crashed"
            try:
                for capture in scenario.captures:
                    context = browser.new_context(
                        viewport={
                            "width": capture.viewport[0],
                            "height": capture.viewport[1],
                        }
                    )
                    try:
                        page = context.new_page()
                        page.set_default_timeout(scenario.timeout_ms)
                        page.set_default_navigation_timeout(scenario.timeout_ms)
                        results.append(
                            capture_page(
                                page,
                                capture,
                                output / f"{capture.phase}.png",
                                browser.version,
                            )
                        )
                    finally:
                        context.close()
            finally:
                browser.close()
    except Exception:
        browser_failed = True
        for capture in scenario.captures[len(results) :]:
            results.append(unavailable(capture, error_kind))
    write_bundle(scenario, results, output)
    return int(
        browser_failed
        or any(r.execution == "failed" or not r.screenshot for r in results)
    )


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            _utf8_unless_console(stream)
    parser = argparse.ArgumentParser(
        description="지정한 브라우저 동작과 실제 화면을 로컬 증거 초안으로 저장합니다. 외부 게시 없음."
    )
    parser.add_argument("scenario", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT
        / "tmp"
        / "evidence"
        / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"),
    )
    args = parser.parse_args()
    # 실패 원인별로 안내를 나눈다. 예외 문구는 출력하지 않는다 (경로·입력값이 섞일 수 있음)
    try:
        scenario = parse_scenario(json.loads(args.scenario.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        print("시나리오 설정 파일을 읽지 못했거나 설정이 올바르지 않습니다.")
        return 2
    try:
        result = run(scenario, args.output)
    except FileExistsError:
        print(
            "이미 있는 출력 폴더입니다. 새 경로를 지정하세요 (기존 폴더는 덮어쓰지 않음)."
        )
        return 2
    except OSError:
        print(
            f"증거 파일을 쓰지 못했습니다. {args.output.resolve()} 에 일부 파일만 남았을 수 있으니 확인 후 지우세요."
        )
        return 2
    except ValueError:
        # write_bundle의 사전 검사 실패: 기록은 쓰기 전에 멈추지만 찍힌 이미지는 남을 수 있다
        # (capture_page 안의 예외는 run이 capture_crashed로 기록하므로 여기까지 오지 않는다. 쓸 수 없는 문자는 parse_scenario가 먼저 거부)
        print(
            "촬영 결과를 증거로 묶지 못했습니다 (결과와 시나리오 불일치 또는 이미지 확인 불가). "
            f"기록 파일은 만들지 않았고, {args.output.resolve()} 에 이미지만 남았을 수 있습니다."
        )
        return 2
    print(f"로컬 초안: {args.output.resolve()} (GitHub 미첨부)")
    if result:
        print(
            "실행 또는 촬영 실패가 있습니다. manifest.json의 error_kind를 확인하세요. "
            "browser_unavailable이면 Playwright와 Chromium(python -m playwright install chromium)을 확인하세요."
        )
    return result


if __name__ == "__main__":
    raise SystemExit(main())
