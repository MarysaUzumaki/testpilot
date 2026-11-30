"""Build the import graph of a source tree and query it."""

from __future__ import annotations

import os
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from testpilot.imports import parse_imports

__all__ = ["ImportGraph", "SourceIndex", "scan_sources", "scan_tree"]

SKIP_DIRS = frozenset(
    {"__pycache__", ".git", ".venv", "venv", "env", "node_modules", ".mypy_cache", ".ruff_cache"}
)


@dataclass(frozen=True)
class ImportGraph:
    """Immutable view of ``module -> modules it imports``."""

    imports: dict[str, set[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "imports", {k: frozenset(v) for k, v in self.imports.items()})

    @property
    def nodes(self) -> list[str]:
        result = set(self.imports)
        for names in self.imports.values():
            result.update(names)
        return sorted(result)

    def imports_of(self, module: str) -> set[str]:
        return set(self.imports.get(module, ()))

    def path_between(self, start: str, target: str) -> list[str] | None:
        """Shortest import chain from ``start`` down to ``target``, or None.

        Breadth-first over the forward edges, which is what makes the route the
        shortest one. Cycles terminate because each module is visited once.
        """
        if start == target:
            return [start]

        queue: deque[list[str]] = deque([[start]])
        seen: set[str] = {start}
        while queue:
            chain = queue.popleft()
            for next_module in sorted(self.imports.get(chain[-1], ())):
                if next_module == target:
                    return [*chain, next_module]
                if next_module in seen:
                    continue
                seen.add(next_module)
                queue.append([*chain, next_module])
        return None

    def importers_closure(self, seeds: Iterable[str]) -> set[str]:
        """Seeds plus every module that transitively imports one of them."""
        reverse: dict[str, set[str]] = {}
        for module, names in self.imports.items():
            for name in names:
                reverse.setdefault(name, set()).add(module)

        seen: set[str] = set()
        stack = list(seeds)
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            stack.extend(reverse.get(current, ()))
        return seen


@dataclass(frozen=True)
class SourceIndex:
    """An import graph together with the files it was built from."""

    graph: ImportGraph
    files: dict[str, str] = field(default_factory=dict)  # posix path -> module

    def module_for_path(self, path: str) -> str | None:
        """Resolve a repo-relative diff path to a module name.

        Diff paths are repository-relative while scanned roots may sit deeper
        (``src/``), so a unique longest suffix match is used as fallback.
        """
        if path in self.files:
            return self.files[path]

        candidates = [
            (known, module)
            for known, module in self.files.items()
            if path.endswith("/" + known) or known.endswith("/" + path)
        ]
        if not candidates:
            return None
        candidates.sort(key=lambda item: len(item[0]), reverse=True)
        return candidates[0][1]

    def path_for_module(self, module: str) -> str | None:
        for path, known in self.files.items():
            if known == module:
                return path
        return None


def _module_name(path: Path, root: Path) -> str:
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _python_files(root: Path) -> Iterable[Path]:
    if not root.is_dir():
        return
    for path in sorted(root.rglob("*.py")):
        if SKIP_DIRS.intersection(path.relative_to(root).parts):
            continue
        yield path


def _resolve_against_modules(imports: dict[str, set[str]], known: set[str]) -> dict[str, set[str]]:
    """Drop name candidates that are attributes rather than real modules.

    ``from pkg.core import helper`` yields both ``pkg.core`` and
    ``pkg.core.helper``. Only the first is a module when the second is not, so
    anything whose known prefix is a module but which is not itself a module is
    an attribute reference and is discarded.
    """

    def keep(name: str) -> bool:
        if name in known:
            return True
        parts = name.split(".")
        for cut in range(len(parts) - 1, 0, -1):
            prefix = ".".join(parts[:cut])
            if prefix in known:
                return False
        return True

    return {module: {name for name in names if keep(name)} for module, names in imports.items()}


CONVENTIONAL_ROOTS = frozenset({"src", "lib", "tests", "test"})


def _path_base(roots: list[Path]) -> Path:
    """The directory paths are reported relative to.

    Scanning ``src`` and ``tests`` must yield ``src/pkg/api.py`` and
    ``tests/test_api.py``, not bare file names, because the diff paths the
    analyzer gets are repository-relative.
    """
    bases = [root.parent if root.name in CONVENTIONAL_ROOTS else root for root in roots]
    try:
        return Path(os.path.commonpath([str(base) for base in bases]))
    except ValueError:  # different drives on Windows
        return bases[0]


def scan_sources(roots: Iterable[Path]) -> SourceIndex:
    """Parse every ``.py`` file under ``roots`` and record its imports."""
    imports: dict[str, set[str]] = {}
    files: dict[str, str] = {}
    root_list = [Path(root) for root in roots]
    base = _path_base(root_list) if root_list else Path()

    for root in root_list:
        for file in _python_files(root):
            module = _module_name(file, root)
            if not module:
                continue
            try:
                source = file.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            try:
                names = parse_imports(source, module)
            except (SyntaxError, ValueError):
                names = set()
            imports.setdefault(module, set()).update(names)
            try:
                files[file.relative_to(base).as_posix()] = module
            except ValueError:
                files[file.relative_to(root).as_posix()] = module

    resolved = _resolve_against_modules(imports, set(imports))
    return SourceIndex(graph=ImportGraph(imports=resolved), files=files)


def scan_tree(roots: Iterable[Path]) -> ImportGraph:
    """Convenience wrapper when only the graph is needed."""
    return scan_sources(roots).graph
