"""보고서·증거 묶음: 실제 PNG만 참조하고, 미검증·실패를 성공으로 쓰지 않으며, 입력값·쿼리·예외 문구를 남기지 않는다.
(원본 하네스 tests/test_qa_evidence.py 중 write_bundle 부분)"""

import copy
import json

import pytest

from qa_evidence.core import _md, capture_page, comparison, parse_scenario, write_bundle
from qa_evidence.test_capture import SECRET, FakePage, capture, failing_action_page
from qa_evidence.test_core import scenario_data

REPORTS = ("manifest.json", "issue-evidence.md", "pr-evidence.md", "attachments.json")


def test_screenshot_without_checks_is_explicitly_unverified(tmp_path):
    scenario, result = capture(tmp_path)
    write_bundle(scenario, [result], tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["publication"] == "not_uploaded"
    assert manifest["results"][0]["checks"] == "not_run"
    for name in ("issue-evidence.md", "pr-evidence.md"):
        report = (tmp_path / name).read_text(encoding="utf-8")
        assert "미검증" in report
        assert "before.png" in report
    assert "before.png" in (tmp_path / "attachments.json").read_text(encoding="utf-8")


def test_navigation_failure_reports_no_image(tmp_path):
    scenario, result = capture(tmp_path, page=FakePage(navigation_error=True))
    write_bundle(scenario, [result], tmp_path)
    for name in ("issue-evidence.md", "pr-evidence.md", "attachments.json"):
        assert "before.png" not in (tmp_path / name).read_text(encoding="utf-8")
    assert "미확보" in (tmp_path / "issue-evidence.md").read_text(encoding="utf-8")


def test_bundle_records_reproduction_and_checks_without_entered_values(tmp_path):
    data = scenario_data(
        [
            {"action": "fill", "label": "Memo", "value": SECRET},
            {"action": "click", "role": "button", "name": "Save"},
            {"action": "expect_text", "text": "Stored: " + SECRET},
        ]
    )
    scenario, result = capture(tmp_path, data)
    write_bundle(scenario, [result], tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    steps = manifest["results"][0]["steps"]
    assert [s["action"] for s in steps] == ["fill", "click", "expect_text"]
    assert steps[1]["target"] == "button / Save"
    assert steps[2]["status"] == "passed"
    assert steps[2]["expectation"].startswith("Stored:")
    body = (tmp_path / "issue-evidence.md").read_text(encoding="utf-8")
    assert "Save" in body and "Stored:" in body
    assert SECRET not in body
    assert SECRET not in (tmp_path / "manifest.json").read_text(encoding="utf-8")


def test_sensitive_values_queries_and_exception_messages_are_not_serialized(tmp_path):
    data = scenario_data(
        [
            {"action": "fill", "label": "Password", "value": SECRET},
            {"action": "expect_text", "text": "Missing"},
        ]
    )
    data["captures"][0]["url"] += "?token=" + SECRET
    scenario, result = capture(tmp_path, data, FakePage(fail_text="Missing"))
    write_bundle(scenario, [result], tmp_path)
    for name in REPORTS:
        assert SECRET not in (tmp_path / name).read_text(encoding="utf-8")


def test_bundle_rejects_a_result_whose_image_has_disappeared(tmp_path):
    scenario, result = capture(tmp_path)
    (tmp_path / result.screenshot).unlink()
    with pytest.raises(ValueError):
        write_bundle(scenario, [result], tmp_path)


def test_passed_check_before_failed_action_reads_as_failed_run(tmp_path):
    # test_capture의 같은 상황: checks는 not_run, 통과한 검사 1개 → 보고서는 '실행 실패'로 읽혀야 한다
    data = scenario_data(
        [
            {"action": "expect_text", "text": "Ready"},
            {"action": "click", "role": "button", "name": "Save"},
        ]
    )
    scenario, result = capture(tmp_path, data, failing_action_page())
    write_bundle(scenario, [result], tmp_path)
    body = (tmp_path / "issue-evidence.md").read_text(encoding="utf-8")
    assert "실행 실패" in body and "통과한 검사 1개" in body
    assert "정의된 기능 검사 통과" not in body


@pytest.mark.parametrize("allow, compatible", [(False, False), (True, True)])
def test_pr_report_states_comparison_condition(tmp_path, allow, compatible):
    data = scenario_data()
    after = copy.deepcopy(data["captures"][0])
    after.update(phase="after", url="https://example.test/fixed")
    data["captures"].append(after)
    data["allow_url_difference"] = allow
    scenario = parse_scenario(data)
    results = [
        capture_page(FakePage(), c, tmp_path / f"{c.phase}.png", "observed-123")
        for c in scenario.captures
    ]
    write_bundle(scenario, results, tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["comparison"]["compatible"] is compatible
    pr = (tmp_path / "pr-evidence.md").read_text(encoding="utf-8")
    assert _md(comparison(scenario)["reason"]) in pr  # 실제 판정 문구가 그대로 실림
    issue = (tmp_path / "issue-evidence.md").read_text(encoding="utf-8")
    assert "after.png" not in issue  # 이슈에는 수정 후 화면을 넣지 않는다


def test_screenshot_failure_alone_is_reported_as_missing_evidence(tmp_path):
    scenario, result = capture(tmp_path, page=FakePage(screenshot_error=True))
    assert result.execution == "completed" and result.screenshot is None
    write_bundle(scenario, [result], tmp_path)
    body = (tmp_path / "issue-evidence.md").read_text(encoding="utf-8")
    assert "증거 이미지 미확보" in body
    assert "before.png" not in body


def test_bundle_rejects_results_that_do_not_match_the_scenario(tmp_path):
    scenario, result = capture(tmp_path)
    with pytest.raises(ValueError):
        write_bundle(scenario, [result, result], tmp_path)
    with pytest.raises(ValueError):
        write_bundle(scenario, [], tmp_path)
