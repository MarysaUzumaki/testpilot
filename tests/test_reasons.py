"""Why a test was selected: the import chain from the test to the change."""

from __future__ import annotations

import json
from pathlib import Path

from testpilot.analyze import plan
from testpilot.diff import ChangedFile
from testpilot.graph import ImportGraph, scan_sources
from testpilot.report import render_json, render_markdown


def test_path_between_direct_importer() -> None:
    graph = ImportGraph(imports={"api": {"util"}, "util": {"core"}, "core": set()})
    assert graph.path_between("api", "core") == ["api", "util", "core"]


def test_path_between_returns_none_when_unreachable() -> None:
    graph = ImportGraph(imports={"a": {"b"}, "c": set()})
    assert graph.path_between("a", "c") is None


def test_path_between_same_module_is_single_element() -> None:
    graph = ImportGraph(imports={"a": set()})
    assert graph.path_between("a", "a") == ["a"]


def test_path_between_prefers_the_shortest_route() -> None:
    graph = ImportGraph(
        imports={"api": {"long1", "mid"}, "long1": {"long2"}, "long2": {"core"}, "mid": {"core"}}
    )
    assert graph.path_between("api", "core") == ["api", "mid", "core"]


def test_path_between_terminates_on_cycles() -> None:
    graph = ImportGraph(imports={"a": {"b"}, "b": {"a"}})
    assert graph.path_between("a", "missing") is None


def test_plan_records_a_reason_per_selected_test(sample_project: Path) -> None:
    index = scan_sources([sample_project / "src", sample_project / "tests"])
    report = plan(index, [ChangedFile(path="src/pkg/core.py", added=(1,))])

    assert "tests/test_api.py" in report.reasons
    chain = report.reasons["tests/test_api.py"]
    assert chain.startswith("via test_api")
    assert chain.endswith("pkg.core")


def test_direct_test_change_has_no_chain(sample_project: Path) -> None:
    index = scan_sources([sample_project / "src", sample_project / "tests"])
    report = plan(index, [ChangedFile(path="tests/test_unrelated.py", added=(1,))])

    assert report.affected_tests == ["tests/test_unrelated.py"]
    assert report.reasons["tests/test_unrelated.py"] == "changed directly"


def test_markdown_shows_the_chain(sample_project: Path) -> None:
    index = scan_sources([sample_project / "src", sample_project / "tests"])
    report = plan(index, [ChangedFile(path="src/pkg/core.py", added=(1,))])
    markdown = render_markdown(report)

    assert "via test_api" in markdown
    assert "pkg.core" in markdown


def test_json_exposes_reasons(sample_project: Path) -> None:
    index = scan_sources([sample_project / "src", sample_project / "tests"])
    report = plan(index, [ChangedFile(path="src/pkg/core.py", added=(1,))])
    payload = json.loads(render_json(report))

    assert payload["reasons"]["tests/test_api.py"].endswith("pkg.core")
