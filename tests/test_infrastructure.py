"""Package-level modules must not be reported as untested noise."""

from __future__ import annotations

from pathlib import Path

from testpilot.analyze import is_infrastructure_module, plan
from testpilot.diff import ChangedFile
from testpilot.graph import scan_sources


def test_package_init_counts_as_infrastructure() -> None:
    assert is_infrastructure_module("pkg", {"pkg", "pkg.core"}) is True


def test_main_module_counts_as_infrastructure() -> None:
    assert is_infrastructure_module("pkg.__main__", {"pkg.__main__"}) is True


def test_regular_leaf_module_is_not_infrastructure() -> None:
    assert is_infrastructure_module("pkg.orphan", {"pkg", "pkg.orphan"}) is False


def test_init_change_is_not_flagged_as_untested(tmp_path: Path) -> None:
    root = tmp_path / "src"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("VERSION = '1'\n", encoding="utf-8")
    (root / "pkg" / "core.py").write_text("def f() -> int:\n    return 1\n", encoding="utf-8")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_core.py").write_text("from pkg import core\n", encoding="utf-8")

    index = scan_sources([root, tests])
    report = plan(index, [ChangedFile(path="src/pkg/__init__.py", added=(1,))])

    assert report.changed_modules == ["pkg"]
    assert report.uncovered_modules == []


def test_orphan_module_still_flagged(tmp_path: Path) -> None:
    root = tmp_path / "src"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "orphan.py").write_text("X = 1\n", encoding="utf-8")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_x.py").write_text("def test_x() -> None:\n    assert True\n", encoding="utf-8")

    index = scan_sources([root, tests])
    report = plan(index, [ChangedFile(path="src/pkg/orphan.py", added=(1,))])

    assert report.uncovered_modules == ["pkg.orphan"]


def test_module_imported_by_a_test_is_not_flagged(tmp_path: Path) -> None:
    """Regression: a changed module that imports the package was reported untested."""
    root = tmp_path / "src"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "engine.py").write_text("def run() -> int:\n    return 1\n", encoding="utf-8")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_engine.py").write_text(
        "from pkg.engine import run\n\n\ndef test_run() -> None:\n    assert run() == 1\n",
        encoding="utf-8",
    )

    index = scan_sources([root, tests])
    report = plan(index, [ChangedFile(path="src/pkg/engine.py", added=(1,))])

    assert report.changed_modules == ["pkg.engine"]
    assert report.uncovered_modules == []
    assert report.affected_tests == ["tests/test_engine.py"]
