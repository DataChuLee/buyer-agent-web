"""CLI failures must preserve truthful evidence without requiring a browser."""

import json
import sys

from qa_evidence.__main__ import main, run
from qa_evidence.core import parse_scenario


def test_missing_optional_browser_dependency_produces_failure_record(
    monkeypatch, tmp_path
):
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    scenario = parse_scenario(
        {
            "title": "Fixture",
            "version": "test",
            "captures": [
                {
                    "phase": "error",
                    "url": "http://localhost:9999",
                    "description": "test",
                }
            ],
        }
    )
    output = tmp_path / "evidence"
    assert run(scenario, output) == 1
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["results"][0]["error_kind"] == "browser_unavailable"
    assert manifest["results"][0]["screenshot"] is None
    assert manifest["publication"] == "not_uploaded"


def test_invalid_configuration_does_not_create_success_output(monkeypatch, tmp_path):
    config = tmp_path / "invalid.json"
    config.write_text('{"title":"private-configuration"}', encoding="utf-8")
    output = tmp_path / "evidence"
    monkeypatch.setattr(
        sys, "argv", ["qa_evidence", str(config), "--output", str(output)]
    )
    assert main() == 2
    assert not output.exists()


def test_existing_output_folder_is_never_reused(monkeypatch, tmp_path):
    # write_bundle 자체는 덮어쓰므로, 새 폴더만 쓰는 보호는 CLI(run의 mkdir exist_ok=False)가 맡는다
    config = tmp_path / "scenario.json"
    config.write_text(
        json.dumps(
            {
                "title": "Fixture",
                "version": "test",
                "captures": [
                    {"phase": "error", "url": "http://localhost:9", "description": "x"}
                ],
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "evidence"
    output.mkdir()
    (output / "manifest.json").write_text("previous", encoding="utf-8")
    monkeypatch.setattr(
        sys, "argv", ["qa_evidence", str(config), "--output", str(output)]
    )
    assert main() == 2
    assert (output / "manifest.json").read_text(encoding="utf-8") == "previous"
