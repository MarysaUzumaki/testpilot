"""Impact planning: join a diff with the import graph."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath

from testpilot.diff import ChangedFile
from testpilot.graph import SourceIndex

__all__ = ["ImpactReport", "is_test_path", "plan"]


def is_test_path(path: str) -> bool:
    """True for conventional test files: ``tests/…`` or ``test_*.py``."""
    parts = PurePosixPath(path).parts
    if not parts:
        return False
    if "tests" in parts[:-1] or "test" in parts[:-1]:
        return True
    return parts[-1].startswith("test_") or parts[-1].endswith("_test.py")


def is_infrastructure_module(module: str, known: set[str]) -> bool:
    """Package ``__init__`` and ``__main__`` are never imported by name.

    ``pkg/__init__.py`` is executed implicitly by ``import pkg.sub`` and
    ``pkg/__main__.py`` only by ``python -m pkg``, so static importers of those
    modules legitimately do not exist. Flagging them as untested would be noise.
    """
    if module.endswith(".__main__") or module == "__main__":
        return True
    if not module:
        return False
    return any(other.startswith(module + ".") for other in known)


@dataclass(frozen=True)
class ImpactReport:
    changed_modules: list[str] = field(default_factory=list)
    affected_tests: list[str] = field(default_factory=list)
    uncovered_modules: list[str] = field(default_factory=list)
    deleted_modules: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    total_tests: int = 0

    @property
    def has_findings(self) -> bool:
        return bool(self.changed_modules)


def _changed_modules(index: SourceIndex, changes: list[ChangedFile]) -> tuple[list[str], list[str]]:
    """Split changed Python files into known modules and unknown ones."""
    known: list[str] = []
    unknown: list[str] = []
    for change in changes:
        if not change.is_python:
            continue
        module = index.module_for_path(change.path)
        if module is None:
            stem = PurePosixPath(change.path).with_suffix("")
            parts = list(stem.parts)
            if parts and parts[0] in {"src", "lib"}:
                parts = parts[1:]
            if parts and parts[-1] == "__init__":
                parts.pop()
            unknown.append(".".join(parts))
        else:
            known.append(module)
    return known, unknown


def plan(index: SourceIndex, changes: list[ChangedFile]) -> ImpactReport:
    """Decide which test files must run for the given changes."""
    warnings: list[str] = []
    deleted: list[str] = []
    changed_modules, unknown_modules = _changed_modules(index, changes)
    changed_modules = sorted(set(changed_modules))

    for module in unknown_modules:
        changed_modules.append(module)
        warnings.append(f"{module}: changed file is not in the import graph")
    changed_modules = sorted(set(changed_modules))

    seeds: set[str] = set(changed_modules)
    for change in changes:
        if change.is_deleted:
            deleted_module = index.module_for_path(change.path)
            if deleted_module is not None:
                deleted.append(deleted_module)
                seeds.add(deleted_module)
                warnings.append(f"{deleted_module}: deleted module still referenced by importers")
    deleted = sorted(set(deleted))

    reachable = index.graph.importers_closure(seeds)

    affected: list[str] = []
    for change in changes:
        if is_test_path(change.path) and change.is_python and not change.is_deleted:
            affected.append(change.path)
    for module in sorted(reachable):
        if module in deleted:
            continue
        path = index.path_for_module(module)
        if path and is_test_path(path):
            affected.append(path)

    affected = sorted(set(affected))

    covered_seeds: set[str] = set()
    for change in changes:
        if not change.is_python:
            continue
        resolved = index.module_for_path(change.path)
        if resolved is not None:
            covered_seeds.add(resolved)
    test_modules = {
        module for module in index.graph.nodes if is_test_path(index.path_for_module(module) or "")
    }
    known_modules = set(index.graph.nodes)

    def covered_by_a_test(module: str) -> bool:
        return bool(index.graph.importers_closure({module}) & test_modules)

    uncovered = sorted(
        module
        for module in covered_seeds
        if not covered_by_a_test(module) and not is_infrastructure_module(module, known_modules)
    )

    all_tests = sorted(path for path, module in index.files.items() if is_test_path(path))

    return ImpactReport(
        changed_modules=changed_modules,
        affected_tests=affected,
        uncovered_modules=uncovered,
        deleted_modules=deleted,
        warnings=warnings,
        total_tests=len(all_tests),
    )
