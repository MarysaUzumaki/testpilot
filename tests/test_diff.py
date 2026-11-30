"""Diff parsing: which files and line ranges a patch touches."""

from __future__ import annotations

import pytest

from testpilot.diff import ChangedFile, parse_diff


def test_added_file_is_tracked_with_line_range() -> None:
    patch = (
        "diff --git a/pkg/new.py b/pkg/new.py\n"
        "new file mode 100644\n"
        "index 0000000..1111111\n"
        "--- /dev/null\n"
        "+++ b/pkg/new.py\n"
        "@@ -0,0 +1,3 @@\n"
        "+a = 1\n"
        "+b = 2\n"
        "+c = 3\n"
    )
    files = parse_diff(patch)
    assert files == [ChangedFile(path="pkg/new.py", added=(1, 2, 3), removed=(), is_new=True)]


def test_modified_file_mixes_hunks() -> None:
    patch = (
        "diff --git a/pkg/core.py b/pkg/core.py\n"
        "--- a/pkg/core.py\n"
        "+++ b/pkg/core.py\n"
        "@@ -10,2 +10,3 @@ def f():\n"
        " ctx\n"
        "-old\n"
        "+new one\n"
        "+new two\n"
        "@@ -40 +41 @@\n"
        "-gone\n"
        "+kept\n"
    )
    (changed,) = parse_diff(patch)
    assert changed.path == "pkg/core.py"
    assert changed.added == (11, 12, 41)
    assert changed.is_new is False


def test_deleted_file_is_marked() -> None:
    patch = (
        "diff --git a/pkg/old.py b/pkg/old.py\n"
        "deleted file mode 100644\n"
        "--- a/pkg/old.py\n"
        "+++ /dev/null\n"
        "@@ -1,2 +0,0 @@\n"
        "-x = 1\n"
        "-y = 2\n"
    )
    (changed,) = parse_diff(patch)
    assert changed.is_deleted is True
    assert changed.added == ()
    assert changed.removed == (1, 2)


def test_binary_diff_is_skipped_silently() -> None:
    patch = (
        "diff --git a/logo.png b/logo.png\n"
        "new file mode 100644\n"
        "index 0000000..2222222\n"
        "Binary files /dev/null and b/logo.png differ\n"
    )
    assert parse_diff(patch) == []


def test_no_newline_marker_does_not_shift_counters() -> None:
    patch = (
        "diff --git a/x.py b/x.py\n"
        "--- a/x.py\n"
        "+++ b/x.py\n"
        "@@ -1 +1,2 @@\n"
        "-a\n"
        "+b\n"
        "+c\n"
        "\\ No newline at end of file\n"
    )
    (changed,) = parse_diff(patch)
    assert changed.added == (1, 2)


def test_rename_keeps_new_path() -> None:
    patch = (
        "diff --git a/pkg/a.py b/pkg/b.py\n"
        "similarity index 100%\n"
        "rename from pkg/a.py\n"
        "rename to pkg/b.py\n"
    )
    (changed,) = parse_diff(patch)
    assert changed.path == "pkg/b.py"
    assert changed.is_renamed is True


def test_empty_patch_yields_nothing() -> None:
    assert parse_diff("") == []


def test_ranges_are_coalesced() -> None:
    patch = (
        "diff --git a/x.py b/x.py\n"
        "--- a/x.py\n"
        "+++ b/x.py\n"
        "@@ -1 +1 @@\n"
        "-a\n"
        "+b\n"
        "@@ -2 +2 @@\n"
        "-c\n"
        "+d\n"
    )
    (changed,) = parse_diff(patch)
    assert changed.added == (1, 2)


def test_line_numbers_advance_across_lines() -> None:
    patch = (
        "diff --git a/x.py b/x.py\n"
        "--- a/x.py\n"
        "+++ b/x.py\n"
        "@@ -1,5 +1,8 @@\n"
        " keep1\n"
        "+first\n"
        "+second\n"
        " keep2\n"
        " keep3\n"
        "+third\n"
    )
    (changed,) = parse_diff(patch)
    assert changed.added == (2, 3, 6)


@pytest.mark.parametrize("bad", ["@@ nonsense @@\n", "@@ -a,b +c,d @@\n"])
def test_malformed_hunk_header_raises(bad: str) -> None:
    with pytest.raises(ValueError, match="hunk header"):
        parse_diff("diff --git a/x b/x\n--- a/x\n+++ b/x\n" + bad)


def test_diff_without_file_header_is_ignored() -> None:
    assert parse_diff("@@ -1 +1 @@\n-a\n+b\n") == []
