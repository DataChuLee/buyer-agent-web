"""CLI의 브라우저 실행 경로를 가짜 Playwright로 확인한다 (CI에 Chromium이 없어도 돈다, 이슈 #9).

- 촬영마다 새 context를 열고 닫는지, 화면 크기·제한 시간을 설정하는지
- 브라우저 시작 실패와 촬영 중 예외를 구분해 기록하는지
- 쓰기 실패·기존 폴더·설정 오류 안내가 서로 다른지, 기본 출력이 저장소 루트 기준인지
"""

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import qa_evidence.__main__ as cli
from qa_evidence.core import parse_scenario
from qa_evidence.test_capture import FakePage
from qa_evidence.test_core import scenario_data

REPO_ROOT = Path(cli.__file__).resolve().parents[1]


class FakeContext:
    def __init__(self, browser, viewport):
        self.browser, self.viewport = browser, viewport
        self.page = FakePage()
        self.closed = False

    def new_page(self):
        return self.page

    def close(self):
        self.closed = True


class FakeBrowser:
    version = "fake-chromium-1"

    def __init__(self, crash_on_context=None):
        self.contexts: list[FakeContext] = []
        self.crash_on_context = crash_on_context
        self.closed = False

    def new_context(self, *, viewport):
        if len(self.contexts) == self.crash_on_context:
            raise RuntimeError("chromium crashed")
        self.contexts.append(FakeContext(self, viewport))
        return self.contexts[-1]

    def close(self):
        self.closed = True


def install_fake_playwright(monkeypatch, browser=None, launch_error=False):
    def launch():
        if launch_error:
            raise RuntimeError("no chromium")
        return browser

    runtime = SimpleNamespace(chromium=SimpleNamespace(launch=launch))
    module = SimpleNamespace(sync_playwright=lambda: nullcontext(runtime))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", module)


def before_after(timeout_ms=7000):
    data = scenario_data()
    data["timeout_ms"] = timeout_ms
    after = dict(data["captures"][0], phase="after")
    data["captures"].append(after)
    return parse_scenario(data)


def manifest(output):
    return json.loads((output / "manifest.json").read_text(encoding="utf-8"))


def test_each_capture_gets_its_own_context_with_viewport_and_timeouts(
    monkeypatch, tmp_path
):
    browser = FakeBrowser()
    install_fake_playwright(monkeypatch, browser)
    assert cli.run(before_after(timeout_ms=7000), tmp_path / "out") == 0
    assert [c.viewport for c in browser.contexts] == [
        {"width": 1280, "height": 720}
    ] * 2
    assert all(c.closed for c in browser.contexts) and browser.closed
    for context in browser.contexts:
        assert ("timeout", 7000) in context.page.events
        assert ("navigation_timeout", 7000) in context.page.events
    assert [r["browser_version"] for r in manifest(tmp_path / "out")["results"]] == [
        "fake-chromium-1"
    ] * 2


def test_launch_failure_is_recorded_as_browser_unavailable(monkeypatch, tmp_path):
    install_fake_playwright(monkeypatch, launch_error=True)
    assert cli.run(before_after(), tmp_path / "out") == 1
    kinds = [r["error_kind"] for r in manifest(tmp_path / "out")["results"]]
    assert kinds == ["browser_unavailable"] * 2


def test_crash_after_launch_is_not_reported_as_missing_browser(monkeypatch, tmp_path):
    install_fake_playwright(monkeypatch, FakeBrowser(crash_on_context=1))
    assert cli.run(before_after(), tmp_path / "out") == 1
    results = manifest(tmp_path / "out")["results"]
    assert results[0]["execution"] == "completed"  # 앞선 촬영은 그대로 보존
    assert results[1]["error_kind"] == "capture_crashed"
    assert "chromium crashed" not in json.dumps(results)  # 예외 문구는 남기지 않음


def _main(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["qa_evidence", *map(str, args)])
    return cli.main()


def _config(tmp_path):
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(scenario_data()), encoding="utf-8")
    return path


def test_write_failure_says_partial_files_may_remain(monkeypatch, tmp_path, capsys):
    install_fake_playwright(monkeypatch, FakeBrowser())

    def broken_write(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(cli, "write_bundle", broken_write)
    output = tmp_path / "out"
    assert _main(monkeypatch, _config(tmp_path), "--output", output) == 2
    message = capsys.readouterr().out
    assert "일부 파일" in message and "설정" not in message


def test_inconsistent_result_is_not_reported_as_write_failure(
    monkeypatch, tmp_path, capsys
):
    # write_bundle의 ValueError는 쓰기 전 검사(결과 불일치·PNG 미생성)다. 디스크 쓰기 실패로 안내하면 원인이 어긋난다
    install_fake_playwright(monkeypatch, FakeBrowser())

    def inconsistent(*_args):
        raise ValueError("실제 PNG 파일을 확인할 수 없습니다")

    monkeypatch.setattr(cli, "write_bundle", inconsistent)
    assert _main(monkeypatch, _config(tmp_path), "--output", tmp_path / "out") == 2
    message = capsys.readouterr().out
    assert "쓰지 못했습니다" not in message
    assert "결과" in message and "이미지" in message


def test_existing_folder_and_bad_config_have_distinct_messages(
    monkeypatch, tmp_path, capsys
):
    existing = tmp_path / "existing"
    existing.mkdir()
    assert _main(monkeypatch, _config(tmp_path), "--output", existing) == 2
    exists_message = capsys.readouterr().out
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert _main(monkeypatch, bad, "--output", tmp_path / "new") == 2
    config_message = capsys.readouterr().out
    assert "이미 있는" in exists_message
    assert "설정" in config_message and exists_message != config_message


def test_default_output_is_under_repo_root_tmp(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(cli, "run", lambda scenario, output: seen.append(output) or 0)
    monkeypatch.chdir(tmp_path)  # 루트가 아닌 곳에서 실행해도
    assert _main(monkeypatch, _config(tmp_path)) == 0
    assert seen[0].is_relative_to(REPO_ROOT / "tmp" / "evidence")


def test_user_chosen_encoding_is_respected(monkeypatch):
    monkeypatch.setenv("PYTHONIOENCODING", "cp949")
    target = SimpleNamespace(isatty=lambda: False, reconfigure=lambda **kw: kw)
    assert cli._utf8_unless_console(target) is False


def test_messages_are_utf8_when_not_a_console(monkeypatch):
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    # Windows에서 파이프로 받으면 cp949로 깨지던 문제 (이슈 #9): 콘솔이 아니면 UTF-8로 맞춘다
    assert cli._utf8_unless_console(SimpleNamespace(isatty=lambda: True)) is False
    target = SimpleNamespace(isatty=lambda: False, reconfigure=lambda **kw: kw)
    assert cli._utf8_unless_console(target) is True
