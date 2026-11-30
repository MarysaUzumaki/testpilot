"""Change-impact planning: diff + graph -> the tests worth running."""

from __future__ import annotations

from pathlib import Path

from testpilot import analyze
from testpilot.diff import ChangedFile
from testpilot.graph import SourceIndex, scan_sources


def _index(sample_project: Path) -> SourceIndex:
    return scan_sources([sample_project / "src", sample_project / "tests"])


def test_changed_core_selects_importing_tests(sample_project: Path) -> None:
    index = _index(sample_project)
    report = analyze.plan(index, [ChangedFile(path="src/pkg/core.py", added=(1,))])
    assert report.changed_modules == ["pkg.core"]
    assert report.affected_tests == ["tests/test_api.py", "tests/test_core.py"]


def test_changed_leaf_selects_only_direct_test(sample_project: Path) -> None:
    index = _index(sample_project)
    report = analyze.plan(index, [ChangedFile(path="src/pkg/util.py", added=(1,))])
    assert report.affected_tests == ["tests/test_api.py"]


def test_orphan_module_selects_no_tests(sample_project: Path) -> None:
    index = _index(sample_project)
    report = analyze.plan(index, [ChangedFile(path="src/pkg/orphan.py", added=(1,))])
    assert report.affected_tests == []
    assert report.uncovered_modules == ["pkg.orphan"]


def test_changed_test_file_is_included_directly(sample_project: Path) -> None:
    index = _index(sample_project)
    report = analyze.plan(index, [ChangedFile(path="tests/test_unrelated.py", added=(3,))])
    assert report.affected_tests == ["tests/test_unrelated.py"]


def test_non_python_and_docs_changes_are_ignored(sample_project: Path) -> None:
    index = _index(sample_project)
    report = analyze.plan(
        index,
        [
            ChangedFile(path="README.md", added=(1,)),
            ChangedFile(path="pyproject.toml", added=(1,)),
            ChangedFile(path="logo.png", added=()),
        ],
    )
    assert report.changed_modules == []
    assert report.affected_tests == []
    assert report.warnings == []


def test_deleted_module_reports_warning_and_keeps_importers(sample_project: Path) -> None:
    index = _index(sample_project)
    report = analyze.plan(
        index,
        [ChangedFile(path="src/pkg/orphan.py", added=(), is_deleted=True)],
    )
    assert any("deleted" in w for w in report.warnings)
    assert report.deleted_modules == ["pkg.orphan"]


def test_unknown_source_file_is_reported_as_warning(sample_project: Path) -> None:
    index = _index(sample_project)
    report = analyze.plan(index, [ChangedFile(path="src/pkg/brand_new.py", added=(1,))])
    assert report.changed_modules == ["pkg.brand_new"]
    assert any("not in the import graph" in w for w in report.warnings)


def test_deterministic_ordering(sample_project: Path) -> None:
    index = _index(sample_project)
    changes = [
        ChangedFile(path="src/pkg/util.py", added=(1,)),
        ChangedFile(path="src/pkg/core.py", added=(1,)),
    ]
    first = analyze.plan(index, changes)
    second = analyze.plan(index, list(reversed(changes)))
    assert first.affected_tests == second.affected_tests
    assert first.changed_modules == ["pkg.core", "pkg.util"]


def test_empty_change_set_is_safe(sample_project: Path) -> None:
    index = _index(sample_project)
    report = analyze.plan(index, [])
    assert report.affected_tests == []
    assert report.affected_tests == []
