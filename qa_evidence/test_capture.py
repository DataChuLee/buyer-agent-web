"""촬영 실행: 실행·검사·촬영 결과를 구분해 기록하고, 실패 뒤 동작은 멈춘다.
(원본 하네스 tests/test_qa_evidence.py 중 capture_page·comparison 부분. 보고서 테스트는 3/4)"""

import copy
from pathlib import Path
from types import SimpleNamespace

import pytest

from qa_evidence.core import capture_page, comparison, parse_scenario
from qa_evidence.test_core import scenario_data

SECRET = "private-test-secret-7341"
PNG = b"\x89PNG\r\n\x1a\n"


class FakeLocator:
    def __init__(self, page, kind, value):
        self.page, self.kind, self.value = page, kind, value

    def fill(self, value):
        self.page.events.append(("fill", self.value, value))

    def click(self):
        self.page.events.append(("click", self.value))

    def wait_for(self, *, state):
        assert state == "visible"
        self.page.events.append(("expect_text", self.value))
        if self.value == self.page.fail_text:
            raise RuntimeError(SECRET)


class FakePage:
    def __init__(
        self, *, fail_text=None, navigation_error=False, screenshot_error=False
    ):
        self.fail_text = fail_text
        self.navigation_error = navigation_error
        self.screenshot_error = screenshot_error
        self.events = []
        self.url = "about:blank"
        self.masks = []

    def goto(self, url, *, wait_until="domcontentloaded", timeout=None):
        assert wait_until == "domcontentloaded"
        self.events.append(("goto", url))
        if self.navigation_error:
            raise RuntimeError(SECRET)
        self.url = url

    def get_by_label(self, label, *, exact=True):
        assert exact
        return FakeLocator(self, "label", label)

    def get_by_role(self, role, *, name, exact=True):
        assert exact
        return FakeLocator(self, "role", (role, name))

    def get_by_text(self, text, *, exact=True):
        assert exact
        return FakeLocator(self, "text", text)

    def reload(self, *, wait_until="domcontentloaded"):
        assert wait_until == "domcontentloaded"
        self.events.append(("reload",))

    def locator(self, selector):
        assert selector == "input[type=password], input[type=email]"
        return FakeLocator(self, "mask", selector)

    def evaluate(self, script):
        # 도구가 쓰는 고정 스크립트만 허용 (시나리오에서 오는 JS는 없다)
        assert script == "window.scrollTo(0, 0)"
        self.events.append(("scroll_top",))

    def set_default_timeout(self, ms):
        self.events.append(("timeout", ms))

    def set_default_navigation_timeout(self, ms):
        self.events.append(("navigation_timeout", ms))

    def screenshot(self, *, path, full_page=True, mask):
        assert full_page
        self.events.append(("screenshot",))
        self.masks = mask
        if self.screenshot_error:
            raise RuntimeError(SECRET)
        Path(path).write_bytes(PNG)


def capture(tmp_path, data=None, page=None):
    scenario = parse_scenario(scenario_data() if data is None else data)
    result = capture_page(
        FakePage() if page is None else page,
        scenario.captures[0],
        tmp_path / "before.png",
        browser_version="observed-chromium-123",
    )
    return scenario, result


def test_executes_authorized_steps_and_counts_successful_checks(tmp_path):
    steps = [
        {"action": "fill", "label": "Quantity", "value": "2"},
        {"action": "click", "role": "button", "name": "Add"},
        {"action": "reload"},
        {"action": "expect_text", "text": "Added"},
    ]
    page = FakePage()
    scenario, result = capture(tmp_path, scenario_data(steps), page)
    assert isinstance(scenario.captures, tuple)
    assert isinstance(scenario.captures[0].steps, tuple)
    assert [event[0] for event in page.events] == [
        "goto",
        "fill",
        "click",
        "reload",
        "expect_text",
        "scroll_top",  # 고정 메뉴가 페이지 중간에 찍히지 않게 촬영 전 맨 위로 (이슈 #9)
        "screenshot",
    ]
    assert (result.execution, result.checks, result.completed_checks) == (
        "completed",
        "passed",
        1,
    )
    assert result.failure_step is None
    assert (tmp_path / result.screenshot).read_bytes().startswith(PNG)
    # 비밀번호·이메일 입력란을 가리는 locator가 실제로 mask에 들어갔는지 (빈 목록 여부만 보지 않음)
    assert [(m.kind, m.value) for m in page.masks] == [
        ("mask", "input[type=password], input[type=email]")
    ]


@pytest.mark.parametrize("screenshot_error", [False, True])
def test_assertion_failure_stops_steps_and_records_screenshot_failure_separately(
    tmp_path, screenshot_error
):
    data = scenario_data(
        [
            {"action": "expect_text", "text": "Missing"},
            {"action": "click", "role": "button", "name": "Must not click"},
        ]
    )
    page = FakePage(fail_text="Missing", screenshot_error=screenshot_error)
    _, result = capture(tmp_path, data, page)
    assert result.execution == "failed"
    assert result.checks == "failed"
    assert result.failure_step == 1
    assert result.completed_checks == 0
    assert result.error_kind
    assert not any(event[0] == "click" for event in page.events)
    if screenshot_error:
        assert result.screenshot is None
        assert result.screenshot_error
    else:
        assert (tmp_path / result.screenshot).is_file()
        assert result.screenshot_error is None
    assert SECRET not in repr(result)  # 예외 문구가 결과에 남지 않음


def test_second_failed_check_cannot_be_reported_as_passed(tmp_path):
    data = scenario_data(
        [
            {"action": "expect_text", "text": "Visible"},
            {"action": "expect_text", "text": "Missing"},
        ]
    )
    _, result = capture(tmp_path, data, FakePage(fail_text="Missing"))
    assert result.checks == "failed"
    assert result.completed_checks == 1
    assert result.failure_step == 2


def test_screenshot_without_checks_is_not_reported_as_passed(tmp_path):
    _, result = capture(tmp_path)
    assert (result.execution, result.checks) == ("completed", "not_run")


def test_navigation_failure_has_no_image_or_completed_checks(tmp_path):
    _, result = capture(tmp_path, page=FakePage(navigation_error=True))
    assert result.execution == "failed"
    assert result.checks == "not_run"
    assert result.completed_checks == 0
    assert result.screenshot is None


def test_existing_image_is_never_overwritten(tmp_path):
    (tmp_path / "before.png").write_bytes(PNG)
    with pytest.raises(ValueError):
        capture(tmp_path)


def test_empty_input_can_reproduce_validation_errors(tmp_path):
    page = FakePage()
    _, result = capture(
        tmp_path,
        scenario_data([{"action": "fill", "label": "Memo", "value": ""}]),
        page,
    )
    assert ("fill", "Memo", "") in page.events
    assert result.checks == "not_run"


def test_reload_http_failure_stops_even_when_later_text_would_match(tmp_path):
    data = scenario_data(
        [
            {"action": "reload"},
            {"action": "expect_text", "text": "Server error"},
        ]
    )
    page = FakePage()
    page.reload = lambda **kwargs: SimpleNamespace(status=500)
    _, result = capture(tmp_path, data, page)
    assert result.execution == "failed"
    assert result.error_kind == "http_error"
    assert result.failure_step == 1
    assert result.completed_checks == 0
    assert not any(event[0] == "expect_text" for event in page.events)


@pytest.mark.parametrize(
    "difference, allow_url_difference, compatible",
    [
        ("none", False, True),
        ("steps", False, False),
        ("viewport", False, False),
        ("url", False, False),
        ("url", True, True),
    ],
)
def test_comparison_requires_matching_inputs_and_viewports(
    difference, allow_url_difference, compatible
):
    # 원본은 write_bundle을 거쳐 manifest로 확인했다. 보고서는 3/4라 comparison()을 직접 본다
    data = scenario_data([{"action": "fill", "label": "Quantity", "value": "1"}])
    after = copy.deepcopy(data["captures"][0])
    after.update(phase="after", version="user-declared-v2")
    if difference == "steps":
        after["steps"][0]["value"] = "2"
    elif difference == "viewport":
        after["viewport"] = {"width": 800, "height": 600}
    elif difference == "url":
        after["url"] = "https://example.test/fixed"
    data["captures"].append(after)
    data["allow_url_difference"] = allow_url_difference
    assert comparison(parse_scenario(data))["compatible"] is compatible


def test_comparison_without_before_after_pair_is_incompatible():
    assert comparison(parse_scenario(scenario_data()))["compatible"] is False


def test_initial_http_error_skips_steps_but_keeps_the_screenshot(tmp_path):
    page = FakePage()

    def goto(url, **kwargs):
        page.url = url
        return SimpleNamespace(status=404)

    page.goto = goto
    data = scenario_data([{"action": "click", "role": "button", "name": "Save"}])
    _, result = capture(tmp_path, data, page)
    assert (result.execution, result.error_kind, result.http_status) == (
        "failed",
        "http_error",
        404,
    )
    assert not any(event[0] == "click" for event in page.events)
    assert result.screenshot  # 오류 화면 자체는 증거로 남긴다


class BrokenLocator(FakeLocator):
    def fill(self, value):
        raise RuntimeError(SECRET)

    def click(self):
        raise RuntimeError(SECRET)


def failing_action_page(action: str = "click") -> FakePage:
    """fill 또는 click이 예외(비밀 문구 포함)를 내는 페이지."""
    page = FakePage()
    getter = "get_by_label" if action == "fill" else "get_by_role"
    setattr(page, getter, lambda *a, **k: BrokenLocator(page, action, a))
    return page


@pytest.mark.parametrize("failing", ["fill", "click"])
def test_action_failure_is_classified_and_stops_later_steps(tmp_path, failing):
    page = failing_action_page(failing)
    first = (
        {"action": "fill", "label": "Memo", "value": "x"}
        if failing == "fill"
        else {"action": "click", "role": "button", "name": "Save"}
    )
    data = scenario_data([first, {"action": "expect_text", "text": "Saved"}])
    _, result = capture(tmp_path, data, page)
    assert (result.execution, result.error_kind, result.failure_step) == (
        "failed",
        "action_failed",
        1,
    )
    assert result.checks == "not_run"
    assert not any(event[0] == "expect_text" for event in page.events)
    assert SECRET not in repr(result)


def test_check_passed_then_action_failed_is_not_reported_as_passed(tmp_path):
    # 의도된 의미: 실행이 실패하면 앞선 검사가 통과했어도 checks는 'passed'가 아니다.
    # 통과한 검사 수(completed_checks)는 그대로 남겨 보고서에 '실행 실패 · 통과한 검사 1개'로 보인다 (3/4)
    data = scenario_data(
        [
            {"action": "expect_text", "text": "Ready"},
            {"action": "click", "role": "button", "name": "Save"},
        ]
    )
    _, result = capture(tmp_path, data, failing_action_page())
    assert (result.execution, result.checks, result.completed_checks) == (
        "failed",
        "not_run",
        1,
    )


def test_scroll_failure_does_not_block_the_screenshot(tmp_path):
    page = FakePage()

    def broken_evaluate(script):
        raise RuntimeError(SECRET)

    page.evaluate = broken_evaluate
    _, result = capture(tmp_path, page=page)
    assert result.screenshot and result.screenshot_error is None
    assert SECRET not in repr(result)
