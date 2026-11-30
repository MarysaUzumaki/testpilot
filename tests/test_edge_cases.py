"""Edge cases that the happy-path tests do not reach."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from testpilot.analyze import is_test_path, plan
from testpilot.cli import main
from testpilot.diff import ChangedFile, parse_diff
from testpilot.graph import SourceIndex, scan_sources


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_api.py", True),
        ("test/test_api.py", True),
        ("src/pkg/test_module.py", True),
        ("src/pkg/api_test.py", True),
        ("src/pkg/api.py", False),
        ("README.md", False),
        ("", False),
    ],
)
def test_is_test_path(path: str, expected: bool) -> None:
    assert is_test_path(path) is expected


def test_deleted_test_file_is_not_selected(sample_project: Path) -> None:
    index = scan_sources([sample_project / "src", sample_project / "tests"])
    report = plan(
        index,
        [ChangedFile(path="tests/test_unrelated.py", is_deleted=True)],
    )
    assert "tests/test_unrelated.py" not in report.affected_tests


def test_new_test_file_is_selected(sample_project: Path) -> None:
    index = scan_sources([sample_project / "src", sample_project / "tests"])
    report = plan(
        index,
        [ChangedFile(path="tests/test_brand_new.py", is_new=True, added=(1,))],
    )
    assert report.affected_tests == ["tests/test_brand_new.py"]


def test_changed_file_outside_known_roots_uses_fallback_resolution(sample_project: Path) -> None:
    index = scan_sources([sample_project / "src", sample_project / "tests"])
    report = plan(index, [ChangedFile(path="tools/scripts/build.py", added=(1,))])
    assert report.changed_modules == ["tools.scripts.build"]


def test_total_tests_counts_discovered_test_files(sample_project: Path) -> None:
    index = scan_sources([sample_project / "src", sample_project / "tests"])
    report = plan(index, [ChangedFile(path="src/pkg/core.py", added=(1,))])
    assert report.total_tests == 3


def test_report_is_stable_across_repeated_runs(sample_project: Path) -> None:
    index = scan_sources([sample_project / "src", sample_project / "tests"])
    changes = [ChangedFile(path="src/pkg/api.py", added=(1, 2, 3))]
    assert plan(index, changes) == plan(index, changes)


def test_source_index_without_match_returns_none(tmp_path: Path) -> None:
    index = SourceIndex(graph=scan_sources([]).graph, files={})
    assert index.module_for_path("nowhere/x.py") is None
    assert index.path_for_module("nowhere") is None


def test_unreadable_file_is_skipped(tmp_path: Path) -> None:
    root = tmp_path / "src"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    broken = root / "pkg" / "broken.py"
    broken.write_bytes(b"\xff\xfe\x00 not utf-8")
    index = scan_sources([root])
    assert "pkg" in index.graph.imports
    assert "pkg.broken" not in index.graph.imports


def test_skips_vendored_directories(tmp_path: Path) -> None:
    root = tmp_path / "src"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "junk.py").write_text("x = 1\n", encoding="utf-8")
    index = scan_sources([root])
    assert not any("junk" in path for path in index.files)


def test_git_binary_patch_is_dropped() -> None:
    patch = (
        "diff --git a/a.bin b/a.bin\n"
        "new file mode 100644\n"
        "GIT binary patch\n"
        "literal 5\n"
        "McmZ?wbhEHb\n"
    )
    assert parse_diff(patch) == []


def test_cli_without_outputs_still_prints(
    sample_project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    diff = sample_project / "x.diff"
    diff.write_text(
        "diff --git a/src/pkg/util.py b/src/pkg/util.py\n"
        "--- a/src/pkg/util.py\n"
        "+++ b/src/pkg/util.py\n"
        "@@ -3 +3 @@\n"
        "-    return helper() * 2\n"
        "+    return helper() * 4\n",
        encoding="utf-8",
    )
    assert main(["--root", str(sample_project), "--diff", str(diff)]) == 0
    assert "tests/test_api.py" in capsys.readouterr().out


def test_cli_matrix_with_shards_and_json(
    sample_project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    diff = tmp_path / "d.diff"
    diff.write_text(
        "diff --git a/src/pkg/core.py b/src/pkg/core.py\n"
        "--- a/src/pkg/core.py\n"
        "+++ b/src/pkg/core.py\n"
        "@@ -1 +1,2 @@\n"
        " import json\n"
        "+# note\n",
        encoding="utf-8",
    )
    matrix = tmp_path / "matrix.json"
    payload = tmp_path / "payload.json"
    assert (
        main(
            [
                "--root",
                str(sample_project),
                "--diff",
                str(diff),
                "--matrix",
                str(matrix),
                "--json",
                str(payload),
                "--shards",
                "2",
                "--title",
                "Custom",
            ]
        )
        == 0
    )
    assert json.loads(matrix.read_text(encoding="utf-8"))["include"]
    assert json.loads(payload.read_text(encoding="utf-8"))["total_tests"] == 3
    assert "Custom" in capsys.readouterr().out
