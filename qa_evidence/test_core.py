"""시나리오 설정 검증: 위험한 주소·잘못된 촬영 구분·동작을 실행 전에 거부한다.
(원본 하네스 tests/test_qa_evidence.py 중 설정 검증 부분. 촬영·보고서 테스트는 다음 PR)"""

import pytest

from qa_evidence.core import parse_scenario, safe_url, unavailable


def scenario_data(steps=None):
    return {
        "title": "Checkout evidence",
        "version": "user-declared-v1",
        "viewport": {"width": 1280, "height": 720},
        "captures": [
            {
                "phase": "before",
                "url": "https://example.test/checkout",
                "description": "Reproduce checkout behavior",
                "steps": [] if steps is None else steps,
            }
        ],
    }


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://user:password@example.test/",
        "ftp://example.test/",
    ],
)
def test_rejects_unsafe_urls(url):
    data = scenario_data()
    data["captures"][0]["url"] = url
    with pytest.raises(ValueError):
        parse_scenario(data)


@pytest.mark.parametrize(
    "phases",
    [
        [],
        ["before"] * 2,
        ["../before"],
        ["other"],
        ["before", "after", "error", "before"],
    ],
)
def test_rejects_invalid_or_duplicate_capture_phases(phases):
    data = scenario_data()
    original = data["captures"][0]
    data["captures"] = [dict(original, phase=phase) for phase in phases]
    with pytest.raises(ValueError):
        parse_scenario(data)


@pytest.mark.parametrize(
    "step",
    [
        {"action": "evaluate", "text": "document.cookie"},  # 임의 JS 금지
        {"action": "fill", "label": "Memo"},  # 필수 항목 누락
        {"action": "click", "role": "button", "name": "Save", "text": "x"},  # 남는 항목
    ],
)
def test_rejects_unknown_or_malformed_steps(step):
    with pytest.raises(ValueError):
        parse_scenario(scenario_data(steps=[step]))


def test_parses_allowed_steps_and_inherits_scenario_defaults():
    steps = [
        {"action": "fill", "label": "Memo", "value": ""},
        {"action": "click", "role": "button", "name": "Save"},
        {"action": "reload"},
        {"action": "expect_text", "text": "Stored"},
    ]
    capture = parse_scenario(scenario_data(steps)).captures[0]
    assert [s.action for s in capture.steps] == [s["action"] for s in steps]
    assert capture.version == "user-declared-v1"
    assert capture.viewport == (1280, 720)


def test_safe_url_drops_query_fragment_and_credentials():
    url = "https://user:pw@example.test/a?token=secret#frag"
    assert safe_url(url) == "https://example.test/a"
    assert safe_url("javascript:alert(1)") == "확인 불가"
    assert safe_url("http://a@b@host.test/p") == "http://host.test/p"  # @ 여러 개


@pytest.mark.parametrize(
    "key, value",
    [
        ("viewport", {"width": 199, "height": 720}),
        ("viewport", {"width": 1280, "height": 4097}),
        ("viewport", {"width": True, "height": 720}),  # bool은 정수로 보지 않음
        ("timeout_ms", 99),
        ("timeout_ms", 60001),
        ("title", "x" * 10001),
    ],
)
def test_rejects_out_of_range_settings(key, value):
    data = scenario_data()
    data[key] = value
    with pytest.raises(ValueError):
        parse_scenario(data)


@pytest.mark.parametrize(
    "key, value",
    [
        ("viewport", {"width": 200, "height": 4096}),
        ("timeout_ms", 100),
        ("timeout_ms", 60000),
        ("title", "x" * 10000),
    ],
)
def test_accepts_settings_on_the_allowed_boundary(key, value):
    data = scenario_data()
    data[key] = value
    assert parse_scenario(data).captures


def test_rejects_text_that_cannot_be_written_as_utf8():
    # 짝 없는 서로게이트는 길이·공백 검사를 통과하지만 기록 파일을 쓰는 도중 실패한다 (PR #11 후속 리뷰)
    data = scenario_data()
    data["title"] = "t\ud800"
    with pytest.raises(ValueError):
        parse_scenario(data)


def test_rejects_more_than_100_steps():
    with pytest.raises(ValueError):
        parse_scenario(scenario_data(steps=[{"action": "reload"}] * 101))
    assert len(parse_scenario(scenario_data([{"action": "reload"}] * 100)).captures)


def test_unavailable_result_is_failed_without_image():
    capture = parse_scenario(scenario_data()).captures[0]
    result = unavailable(capture, "browser_unavailable")
    assert result.execution == "failed" and result.screenshot is None
