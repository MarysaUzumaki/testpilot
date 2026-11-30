"""Shared fixtures and helpers for the TestPilot test-suite."""

from __future__ import annotations

from pathlib import Path

import pytest


def write_tree(root: Path, files: dict[str, str]) -> Path:
    """Materialise a mapping of ``relative/path -> content`` under ``root``."""
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


@pytest.fixture
def sample_project(tmp_path: Path) -> Path:
    """A small package with a real dependency chain and three test modules."""
    files = {
        "src/pkg/__init__.py": "",
        "src/pkg/core.py": "\n".join(
            [
                "import json",
                "",
                "",
                "def helper() -> int:",
                "    return len(json.dumps({}))",
                "",
            ]
        ),
        "src/pkg/util.py": "\n".join(
            [
                "from pkg.core import helper",
                "",
                "",
                "def double() -> int:",
                "    return helper() * 2",
                "",
            ]
        ),
        "src/pkg/api.py": "\n".join(
            [
                "from . import util",
                "from pkg.core import helper",
                "",
                "",
                "def run() -> int:",
                "    return helper() + util.double()",
                "",
            ]
        ),
        "src/pkg/orphan.py": "VALUE = 1\n",
        "tests/__init__.py": "",
        "tests/test_core.py": "\n".join(
            [
                "from pkg.core import helper",
                "",
                "",
                "def test_helper() -> None:",
                "    assert helper() == 2",
                "",
            ]
        ),
        "tests/test_api.py": "\n".join(
            [
                "from pkg import api",
                "",
                "",
                "def test_run() -> None:",
                "    assert api.run() > 0",
                "",
            ]
        ),
        "tests/test_unrelated.py": "\n".join(
            [
                "import os",
                "",
                "",
                "def test_env() -> None:",
                "    assert os.sep",
                "",
            ]
        ),
        "README.md": "# demo\n",
        "pyproject.toml": "[project]\nname = 'demo'\n",
    }
    return write_tree(tmp_path / "proj", files)


@pytest.fixture
def diff_dir(tmp_path: Path) -> Path:
    path = tmp_path / "diffs"
    path.mkdir()
    return path
