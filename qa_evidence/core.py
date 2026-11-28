"""Validate capture plans, execute bounded browser steps, and write evidence drafts.

1/4 시나리오 설정 검증 · 2/4 촬영 실행·전후 비교 조건. 보고서 생성은 3/4 (PR 크기 500줄 상한 때문에 분할).
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit, urlunsplit


@dataclass(frozen=True)
class Step:
    action: str
    label: str = ""
    value: str = ""
    role: str = ""
    name: str = ""
    text: str = ""


@dataclass(frozen=True)
class Capture:
    phase: str
    url: str
    description: str
    version: str
    viewport: tuple[int, int]
    steps: tuple[Step, ...]


@dataclass(frozen=True)
class Scenario:
    title: str
    captures: tuple[Capture, ...]
    allow_url_difference: bool = False
    timeout_ms: int = 5000


@dataclass
class CaptureResult:
    phase: str
    description: str
    declared_version: str
    target_url: str
    actual_url: str
    viewport: tuple[int, int]
    browser_version: str
    captured_at: str | None = None
    execution: str = "completed"
    checks: str = "not_run"
    completed_checks: int = 0
    screenshot: str | None = None
    failure_step: int | None = None
    error_kind: str | None = None
    screenshot_error: str | None = None
    http_status: int | None = None


def _mapping(value: object, fields: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) - fields:
        raise ValueError("설정 항목 또는 형식이 올바르지 않습니다")
    return value


def _text(data: dict[str, Any], key: str, default: str | None = None) -> str:
    value = data.get(key, default)
    if not isinstance(value, str) or not value.strip() or len(value) > 10000:
        raise ValueError(f"문자열 항목을 확인하세요: {key}")
    return value


def _viewport(value: object) -> tuple[int, int]:
    data = _mapping(value, {"width", "height"})
    dimensions = [data.get("width"), data.get("height")]
    if any(type(n) is not int or not 200 <= n <= 4096 for n in dimensions):
        raise ValueError("화면 크기는 200~4096 정수여야 합니다")
    return cast(int, dimensions[0]), cast(int, dimensions[1])


def safe_url(value: str) -> str:
    """Exclude query, fragment, and credentials from reports."""
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"}:
        return "확인 불가"
    host = parts.netloc.rsplit("@", 1)[-1]
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def parse_scenario(value: object) -> Scenario:
    data = _mapping(
        value,
        {
            "title",
            "version",
            "viewport",
            "captures",
            "allow_url_difference",
            "timeout_ms",
        },
    )
    title, version = _text(data, "title"), _text(data, "version")
    viewport = _viewport(data.get("viewport", {"width": 1280, "height": 720}))
    allow, timeout = (
        data.get("allow_url_difference", False),
        data.get("timeout_ms", 5000),
    )
    if (
        type(allow) is not bool
        or type(timeout) is not int
        or not 100 <= timeout <= 60000
    ):
        raise ValueError("URL 비교 허용 여부 또는 제한 시간을 확인하세요")
    raw = data.get("captures")
    if not isinstance(raw, list) or not 1 <= len(raw) <= 3:
        raise ValueError("촬영은 1~3개를 지정하세요")
    captures: list[Capture] = []
    for item in raw:
        item = _mapping(
            item, {"phase", "url", "description", "version", "viewport", "steps"}
        )
        phase, url = _text(item, "phase"), _text(item, "url")
        parts = urlsplit(url)
        if phase not in {"before", "after", "error"} or phase in [
            c.phase for c in captures
        ]:
            raise ValueError("촬영 구분은 중복 없는 before/after/error여야 합니다")
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or any(ord(c) < 32 for c in url)
        ):
            raise ValueError("인증 정보 없는 HTTP(S) 주소를 지정하세요")
        steps_raw = item.get("steps", [])
        if not isinstance(steps_raw, list) or len(steps_raw) > 100:
            raise ValueError("동작은 최대 100개 목록이어야 합니다")
        steps = []
        required = {
            "fill": {"label", "value"},
            "click": {"role", "name"},
            "reload": set(),
            "expect_text": {"text"},
        }
        for step_raw in steps_raw:
            step_data = _mapping(
                step_raw, {"action", "label", "value", "role", "name", "text"}
            )
            action = _text(step_data, "action")
            if (
                action not in required
                or set(step_data) != {"action"} | required[action]
            ):
                raise ValueError("동작 종류와 필수 항목을 확인하세요")
            for key in required[action]:
                if key == "value":
                    if (
                        not isinstance(step_data[key], str)
                        or len(step_data[key]) > 10000
                    ):
                        raise ValueError("입력값은 문자열이어야 합니다")
                else:
                    _text(step_data, key)
            steps.append(Step(**step_data))
        captures.append(
            Capture(
                phase,
                url,
                _text(item, "description"),
                _text(item, "version", version),
                _viewport(item["viewport"]) if "viewport" in item else viewport,
                tuple(steps),
            )
        )
    return Scenario(title, tuple(captures), allow, timeout)


def unavailable(capture: Capture, error: str) -> CaptureResult:
    return CaptureResult(
        capture.phase,
        capture.description,
        capture.version,
        safe_url(capture.url),
        "확인 불가",
        capture.viewport,
        "확인 불가",
        execution="failed",
        error_kind=error,
    )


def capture_page(
    page: Any, capture: Capture, screenshot_path: Path, browser_version: str
) -> CaptureResult:
    """Stop at the first failed step; never serialize input values or exception text."""
    if screenshot_path.exists():
        raise ValueError("기존 이미지를 덮어쓸 수 없습니다")
    result = unavailable(capture, "navigation_failed")
    result.browser_version = browser_version
    try:
        response = page.goto(capture.url, wait_until="domcontentloaded")
    except Exception:
        return result
    result.execution, result.error_kind = "completed", None
    result.http_status = response.status if response is not None else None
    if response is not None and response.status >= 400:
        result.execution, result.error_kind = "failed", "http_error"
    else:
        for index, step in enumerate(capture.steps, 1):
            try:
                if step.action == "fill":
                    page.get_by_label(step.label, exact=True).fill(step.value)
                elif step.action == "click":
                    page.get_by_role(step.role, name=step.name, exact=True).click()
                elif step.action == "reload":
                    response = page.reload(wait_until="domcontentloaded")
                    result.http_status = (
                        response.status if response is not None else None
                    )
                    if result.http_status is not None and result.http_status >= 400:
                        result.error_kind = "http_error"
                        raise RuntimeError("HTTP response failed")
                else:
                    page.get_by_text(step.text, exact=True).wait_for(state="visible")
                    result.completed_checks += 1
            except Exception:
                result.execution, result.failure_step = "failed", index
                result.error_kind = result.error_kind or (
                    "check_failed" if step.action == "expect_text" else "action_failed"
                )
                if step.action == "expect_text":
                    result.checks = "failed"
                break
    if result.execution == "completed" and result.completed_checks:
        result.checks = "passed"
    result.actual_url = safe_url(page.url)
    try:
        page.screenshot(
            path=str(screenshot_path),
            full_page=True,
            mask=[page.locator("input[type=password], input[type=email]")],
        )
        if not screenshot_path.is_file() or not screenshot_path.read_bytes().startswith(
            b"\x89PNG\r\n\x1a\n"
        ):
            raise ValueError("PNG가 생성되지 않았습니다")
        result.screenshot = screenshot_path.name
        result.captured_at = datetime.now(timezone.utc).isoformat()
    except Exception:
        result.screenshot_error = "capture_failed"
    return result


def comparison(scenario: Scenario) -> dict[str, Any]:
    pair = {c.phase: c for c in scenario.captures}
    if not {"before", "after"} <= pair.keys():
        return {"compatible": False, "reason": "수정 전후 쌍 없음"}
    before, after = pair["before"], pair["after"]
    compatible = (
        before.viewport == after.viewport
        and before.steps == after.steps
        and (scenario.allow_url_difference or before.url == after.url)
    )
    return {
        "compatible": compatible,
        "url_difference_allowed": scenario.allow_url_difference,
        "reason": "설정된 화면 크기·동작·입력·검사 정의 일치. 서비스 데이터 동일성은 별도 확인 필요"
        if compatible
        else "촬영 조건 차이: 동일 조건 비교로 해석하지 않음",
    }
