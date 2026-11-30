"""Impact planning: join a diff with the import graph."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath

from testpilot.diff import ChangedFile
from testpilot.graph import SourceIndex

__all__ = ["ImpactReport", "is_infrastructure_module", "is_test_path", "plan"]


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

    ``pkg/__init__.py`` runs implicitly for ``import pkg.sub`` and
    ``pkg/__main__.py`` only for ``python -m pkg``, so no static importer of these
    modules can exist. Flagging them as untested would be pure noise.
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
    reasons: dict[str, str] = field(default_factory=dict)
    total_tests: int = 0

    @property
    def has_findings(self) -> bool:
        return bool(self.changed_modules)


def _module_from_path(path: str) -> str:
    """Best-effort module name for a file outside the scanned roots."""
    stem = PurePosixPath(path).with_suffix("")
    parts = [part for part in stem.parts if part not in {".", "src", "lib", "python"}]
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


@dataclass
class _Delta:
    """Everything the plan needs to know about the changed files."""

    modules: set[str] = field(default_factory=set)  # resolved modules
    unknown: set[str] = field(default_factory=set)  # modules not in the graph
    deleted: set[str] = field(default_factory=set)
    test_files: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)


def _collect(index: SourceIndex, changes: list[ChangedFile]) -> _Delta:
    delta = _Delta()
    for change in changes:
        if not change.is_python:
            continue

        module = index.module_for_path(change.path)
        if module is None:
            module = _module_from_path(change.path)
            delta.unknown.add(module)
            delta.warnings.append(f"{module}: changed file is not in the import graph")
        else:
            delta.modules.add(module)

        if change.is_deleted:
            delta.deleted.add(module)
            delta.warnings.append(f"{module}: deleted module still referenced by importers")
        elif is_test_path(change.path):
            delta.test_files.add(change.path)

    return delta


def plan(index: SourceIndex, changes: list[ChangedFile]) -> ImpactReport:
    """Decide which test files must run for the given changes."""
    delta = _collect(index, changes)
    graph = index.graph

    # A changed module's tests are its transitive importers, restricted to tests.
    selected = set(delta.test_files)
    reasons: dict[str, str] = dict.fromkeys(sorted(delta.test_files), "changed directly")
    for module in sorted(delta.modules):
        for importer in sorted(graph.importers_closure({module})):
            path = index.path_for_module(importer)
            if not path or not is_test_path(path) or importer in delta.deleted:
                continue
            selected.add(path)
            if path in reasons:
                continue
            chain = graph.path_between(importer, module)
            reasons[path] = f"via {' → '.join(chain)}" if chain else f"via {module}"

    test_modules = {
        module for module in graph.nodes if is_test_path(index.path_for_module(module) or "")
    }
    known = set(graph.nodes)

    uncovered: list[str] = []
    for module in sorted(delta.modules | delta.unknown):
        if module in delta.deleted:
            continue
        if is_infrastructure_module(module, known) and module not in delta.unknown:
            continue
        importers = graph.importers_closure({module}) & test_modules
        if not importers:
            uncovered.append(module)

    all_tests = [path for path in index.files if is_test_path(path)]

    return ImpactReport(
        changed_modules=sorted(delta.modules | delta.unknown),
        affected_tests=sorted(selected),
        uncovered_modules=uncovered,
        deleted_modules=sorted(delta.deleted),
        warnings=delta.warnings,
        reasons=reasons,
        total_tests=len(all_tests),
    )
