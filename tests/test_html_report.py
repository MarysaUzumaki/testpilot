"""HTML artefact rendering and the JSON round-trip it depends on."""

from __future__ import annotations

import json
from pathlib import Path

from testpilot.analyze import ImpactReport
from testpilot.html_report import render_html, report_from_json, write_html
from testpilot.report import render_json


def _report() -> ImpactReport:
    return ImpactReport(
        changed_modules=["pkg.core", "pkg.util"],
        affected_tests=["tests/test_api.py"],
        uncovered_modules=["pkg.orphan"],
        deleted_modules=["pkg.gone"],
        warnings=["pkg.gone: deleted module still referenced by importers"],
        total_tests=5,
    )


def test_html_is_a_complete_document() -> None:
    page = render_html(_report(), title="Run 42", context={"sha": "abc123"})
    assert page.startswith("<!doctype html>")
    assert "</html>" in page
    assert "<style>" in page


def test_html_escapes_user_supplied_text() -> None:
    report = ImpactReport(changed_modules=["pkg.<script>alert(1)</script>"])
    page = render_html(report, title="<unsafe>", context={})
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page
    assert "&lt;unsafe&gt;" in page


def test_html_shows_counts_and_sections() -> None:
    page = render_html(_report(), title="Run", context={"sha": "abc123"})
    assert "1/5" in page
    assert "tests/test_api.py" in page
    assert "pkg.orphan" in page
    assert "abc123" in page


def test_html_has_empty_states() -> None:
    page = render_html(ImpactReport(total_tests=4), title="Empty", context={})
    assert "No tests selected" in page
    assert "No Python modules changed" in page
    assert "Every changed module is imported" in page


def test_write_html_creates_parent_directories(tmp_path: Path) -> None:
    target = tmp_path / "deep" / "nested" / "index.html"
    written = write_html(ImpactReport(), target, title="t", context={})
    assert written == target
    assert target.is_file()


def test_json_roundtrip_preserves_every_field() -> None:
    restored = report_from_json(render_json(_report()))
    assert restored == _report()


def test_roundtrip_handles_missing_keys() -> None:
    restored = report_from_json(json.dumps({"total_tests": 7}))
    assert restored.total_tests == 7
    assert restored.affected_tests == []
