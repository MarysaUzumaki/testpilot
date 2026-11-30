"""Unified-diff parsing: which paths and lines a patch touches."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

__all__ = ["ChangedFile", "parse_diff"]

_FILE_RE = re.compile(r"^diff --git a/(?P<old>.+?) b/(?P<new>.+)$")
_HUNK_RE = re.compile(r"^@@ -(?P<old>\d+)(?:,\d+)? \+(?P<new>\d+)(?:,\d+)? @@")


@dataclass(frozen=True)
class ChangedFile:
    """One file from a patch, with the added and removed line numbers."""

    path: str
    added: tuple[int, ...] = ()
    removed: tuple[int, ...] = ()
    is_new: bool = False
    is_deleted: bool = False
    is_renamed: bool = False
    is_binary: bool = False

    @property
    def is_python(self) -> bool:
        return self.path.endswith(".py") and not self.is_binary


@dataclass
class _Builder:
    path: str
    added: list[int] = field(default_factory=list)
    removed: list[int] = field(default_factory=list)
    is_new: bool = False
    is_deleted: bool = False
    is_renamed: bool = False
    is_binary: bool = False

    def apply_hunk(self, old_start: int, new_start: int, body: list[str]) -> None:
        old_no, new_no = old_start, new_start
        for line in body:
            if line.startswith("+"):
                self.added.append(new_no)
                new_no += 1
            elif line.startswith("-"):
                self.removed.append(old_no)
                old_no += 1
            elif line.startswith("\\"):
                # "\ No newline at end of file" annotates; it consumes no line.
                continue
            else:
                old_no += 1
                new_no += 1

    def freeze(self) -> ChangedFile:
        return ChangedFile(
            path=self.path,
            added=tuple(sorted(set(self.added))),
            removed=tuple(sorted(set(self.removed))),
            is_new=self.is_new,
            is_deleted=self.is_deleted,
            is_renamed=self.is_renamed,
            is_binary=self.is_binary,
        )


_SIMPLE_FLAGS = (
    ("new file mode", "is_new"),
    ("deleted file mode", "is_deleted"),
    ("rename from", "is_renamed"),
)


class _DiffReader:
    """State machine over the patch lines, one file at a time."""

    def __init__(self) -> None:
        self.files: list[ChangedFile] = []
        self.builder: _Builder | None = None
        self.hunks: list[tuple[int, int, list[str]]] = []
        self.in_hunk = False

    def flush(self) -> None:
        if self.builder is not None:
            for old_start, new_start, body in self.hunks:
                self.builder.apply_hunk(old_start, new_start, body)
            if not self.builder.is_binary:
                self.files.append(self.builder.freeze())
        self.builder = None
        self.hunks = []
        self.in_hunk = False

    def feed(self, line: str) -> None:
        if line.startswith("diff --git "):
            self.flush()
            match = _FILE_RE.match(line)
            if match:
                self.builder = _Builder(path=match.group("new"))
            return

        if self.builder is None:
            return

        if self._feed_metadata(line):
            return

        if line.startswith("@@"):
            header = _HUNK_RE.match(line)
            if not header:
                raise ValueError(f"malformed hunk header: {line!r}")
            self.hunks.append((int(header.group("old")), int(header.group("new")), []))
            self.in_hunk = True
            return

        if self.in_hunk:
            self.hunks[-1][2].append(line)

    def _feed_metadata(self, line: str) -> bool:
        """Handle the single-line headers; True when the line was consumed."""
        builder = self.builder
        assert builder is not None

        for prefix, flag in _SIMPLE_FLAGS:
            if line.startswith(prefix):
                setattr(builder, flag, True)
                return True

        if line.startswith("rename to "):
            builder.is_renamed = True
            builder.path = line[len("rename to ") :].strip()
            return True
        if line.startswith(("Binary files ", "GIT binary patch")):
            builder.is_binary = True
            self.in_hunk = False
            return True
        if line.startswith(("+++ ", "--- ")):
            self._apply_file_header(line)
            return True
        return False

    def _apply_file_header(self, line: str) -> None:
        builder = self.builder
        assert builder is not None
        self.in_hunk = False
        if not line.startswith("+++ "):
            return
        target = line[4:].strip()
        if target == "/dev/null":
            builder.is_deleted = True
        elif target.startswith("b/"):
            builder.path = target[2:]


def parse_diff(patch: str) -> list[ChangedFile]:
    """Parse ``git diff`` output into changed files.

    Binary files are dropped: there is no source to map them to.
    """
    reader = _DiffReader()
    for line in patch.splitlines():
        reader.feed(line)
    reader.flush()
    return reader.files
