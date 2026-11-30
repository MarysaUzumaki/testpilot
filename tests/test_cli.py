"""End-to-end behaviour of the CLI, including exit codes."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from testpilot.cli import main


def _run(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    code = main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def test_cli_writes_markdown_and_json(
    sample_project: Path, tmp_path: Path, diff_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    patch = diff_dir / "change.diff"
    patch.write_text(
        "diff --git a/src/pkg/core.py b/src/pkg/core.py\n"
        "--- a/src/pkg/core.py\n"
        "+++ b/src/pkg/core.py\n"
        "@@ -1 +1,2 @@\n"
        " import json\n"
        "+# touched\n",
        encoding="utf-8",
    )
    out_md = tmp_path / "out" / "impact.md"
    out_json = tmp_path / "out" / "impact.json"
    code, _, err = _run(
        [
            "--root",
            str(sample_project),
            "--diff",
            str(patch),
            "--out",
            str(out_md),
            "--json",
            str(out_json),
        ],
        capsys,
    )
    assert code == 0, err
    assert "tests/test_api.py" in out_md.read_text(encoding="utf-8")
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["affected_tests"] == ["tests/test_api.py", "tests/test_core.py"]


def test_cli_exits_nonzero_when_changes_lack_tests(
    sample_project: Path, diff_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    patch = diff_dir / "orphan.diff"
    patch.write_text(
        "diff --git a/src/pkg/orphan.py b/src/pkg/orphan.py\n"
        "--- a/src/pkg/orphan.py\n"
        "+++ b/src/pkg/orphan.py\n"
        "@@ -1 +1 @@\n"
        "-VALUE = 1\n"
        "+VALUE = 2\n",
        encoding="utf-8",
    )
    code, out, _ = _run(
        [
            "--root",
            str(sample_project),
            "--diff",
            str(patch),
            "--out",
            str(tmp_path / "m.md"),
            "--fail-on-uncovered",
        ],
        capsys,
    )
    assert code == 2
    assert "pkg.orphan" in out


def test_cli_accepts_git_range(sample_project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(sample_project), *args], check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "ci@example.com")
    git("config", "user.name", "CI")
    git("add", "-A")
    git("commit", "-qm", "one")
    (sample_project / "src" / "pkg" / "util.py").write_text(
        "from pkg.core import helper\n\n\ndef double() -> int:\n    return helper() * 3\n",
        encoding="utf-8",
    )
    git("commit", "-qam", "two")

    code, out, err = _run(["--root", str(sample_project), "--git-range", "HEAD~1..HEAD"], capsys)
    assert code == 0, err
    assert "tests/test_api.py" in out


def test_cli_rejects_both_diff_sources(
    sample_project: Path, diff_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    patch = diff_dir / "x.diff"
    patch.write_text("", encoding="utf-8")
    code, _, err = _run(
        ["--root", str(sample_project), "--diff", str(patch), "--git-range", "HEAD~1..HEAD"],
        capsys,
    )
    assert code == 1
    assert "exactly one" in err


def test_cli_rejects_missing_diff_file(
    sample_project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, err = _run(
        ["--root", str(sample_project), "--diff", str(tmp_path / "nope.diff")], capsys
    )
    assert code == 1
    assert "not found" in err.lower()


def test_cli_rejects_missing_root(
    tmp_path: Path, diff_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    patch = diff_dir / "x.diff"
    patch.write_text("", encoding="utf-8")
    code, _, err = _run(["--root", str(tmp_path / "ghost"), "--diff", str(patch)], capsys)
    assert code == 1
    assert "root" in err.lower()


def test_cli_bad_git_range_is_reported(
    sample_project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    subprocess.run(["git", "-C", str(sample_project), "init", "-q"], check=True)
    code, _, err = _run(["--root", str(sample_project), "--git-range", "nope..nope2"], capsys)
    assert code == 1
    assert "git" in err.lower()


def test_cli_matrix_output(
    sample_project: Path, diff_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    patch = diff_dir / "core.diff"
    patch.write_text(
        "diff --git a/src/pkg/core.py b/src/pkg/core.py\n"
        "--- a/src/pkg/core.py\n"
        "+++ b/src/pkg/core.py\n"
        "@@ -1 +1,2 @@\n"
        " import json\n"
        "+x = 1\n",
        encoding="utf-8",
    )
    matrix = tmp_path / "matrix.json"
    code, _, err = _run(
        [
            "--root",
            str(sample_project),
            "--diff",
            str(patch),
            "--matrix",
            str(matrix),
            "--shards",
            "2",
        ],
        capsys,
    )
    assert code == 0, err
    assert json.loads(matrix.read_text(encoding="utf-8"))["include"]
