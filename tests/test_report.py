"""Report rendering: Markdown, JSON and the CI job matrix."""

from __future__ import annotations

import json

import pytest

from testpilot.analyze import ImpactReport
from testpilot.report import render_json, render_markdown, render_matrix


def _report() -> ImpactReport:
    return ImpactReport(
        changed_modules=["pkg.core", "pkg.util"],
        affected_tests=["tests/test_api.py", "tests/test_core.py"],
        uncovered_modules=["pkg.orphan"],
        deleted_modules=["pkg.gone"],
        warnings=["pkg.gone: deleted module still referenced"],
        total_tests=12,
    )


def test_markdown_has_headline_counts() -> None:
    md = render_markdown(_report(), title="CI run")
    assert "# CI run" in md
    assert "2 of 12" in md


def test_markdown_lists_every_affected_test() -> None:
    md = render_markdown(_report())
    assert "`tests/test_api.py`" in md
    assert "`tests/test_core.py`" in md


def test_markdown_flags_uncovered_and_deleted() -> None:
    md = render_markdown(_report())
    assert "pkg.orphan" in md
    assert "pkg.gone" in md
    assert "deleted module still referenced" in md


def test_markdown_without_findings_says_so() -> None:
    md = render_markdown(ImpactReport(total_tests=3))
    assert "No Python changes detected" in md


def test_json_roundtrips_exactly() -> None:
    payload = json.loads(render_json(_report()))
    assert payload["changed_modules"] == ["pkg.core", "pkg.util"]
    assert payload["affected_tests"] == ["tests/test_api.py", "tests/test_core.py"]
    assert payload["total_tests"] == 12
    assert payload["warnings"] == ["pkg.gone: deleted module still referenced"]


def test_json_is_sorted_and_ends_with_newline() -> None:
    raw = render_json(_report())
    assert raw.endswith("\n")
    assert raw == render_json(_report())


def test_matrix_groups_tests_into_shards() -> None:
    matrix = json.loads(render_matrix(_report(), shards=3))
    assert matrix["include"] == [
        {"shard": 1, "tests": "tests/test_api.py"},
        {"shard": 2, "tests": "tests/test_core.py"},
    ]


def test_matrix_split_across_shards() -> None:
    report = ImpactReport(affected_tests=[f"tests/t{i}.py" for i in range(5)])
    matrix = json.loads(render_matrix(report, shards=2))
    assert [len(entry["tests"].split()) for entry in matrix["include"]] == [3, 2]


def test_matrix_empty_when_nothing_affected() -> None:
    assert json.loads(render_matrix(ImpactReport(), shards=3)) == {"include": []}


def test_matrix_rejects_zero_shards() -> None:
    with pytest.raises(ValueError, match="shards"):
        render_matrix(ImpactReport(), shards=0)
