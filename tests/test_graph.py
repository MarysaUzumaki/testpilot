"""Source-tree scanning and the import graph built from it."""

from __future__ import annotations

from pathlib import Path

import pytest

from testpilot.graph import ImportGraph, scan_tree


def test_scan_tree_collects_import_edges(sample_project: Path) -> None:
    graph = scan_tree([sample_project / "src"])
    assert graph.imports_of("pkg.util") == {"pkg.core"}
    assert graph.imports_of("pkg.api") == {"pkg", "pkg.util", "pkg.core"}


def test_scan_tree_handles_package_dunder_init(sample_project: Path) -> None:
    graph = scan_tree([sample_project / "src"])
    assert "pkg" in graph.nodes
    assert graph.imports_of("pkg") == set()


def test_scan_tree_ignores_missing_root(tmp_path: Path) -> None:
    graph = scan_tree([tmp_path / "nope"])
    assert graph.nodes == []


def test_scan_tree_skips_syntax_error_files(sample_project: Path) -> None:
    bad = sample_project / "src" / "pkg" / "bad.py"
    bad.write_text("def broken(:\n", encoding="utf-8")
    graph = scan_tree([sample_project / "src"])
    assert "pkg.bad" in graph.nodes
    assert graph.imports_of("pkg.bad") == set()


def test_transitive_importers_walk_the_whole_chain(sample_project: Path) -> None:
    graph = scan_tree([sample_project / "src"])
    assert graph.importers_closure({"pkg.core"}) == {"pkg.core", "pkg.util", "pkg.api"}


def test_closure_includes_the_seed_itself(sample_project: Path) -> None:
    graph = scan_tree([sample_project / "src"])
    assert "pkg.core" in graph.importers_closure({"pkg.core"})


def test_closure_is_empty_for_orphan_module(sample_project: Path) -> None:
    graph = scan_tree([sample_project / "src"])
    assert graph.importers_closure({"pkg.orphan"}) == {"pkg.orphan"}


def test_closure_of_empty_seed_is_empty(sample_project: Path) -> None:
    graph = scan_tree([sample_project / "src"])
    assert graph.importers_closure(set()) == set()


def test_cycles_terminate(tmp_path: Path) -> None:
    root = tmp_path / "cyc"
    (root / "p").mkdir(parents=True)
    (root / "p" / "__init__.py").write_text("", encoding="utf-8")
    (root / "p" / "a.py").write_text("import p.b\n", encoding="utf-8")
    (root / "p" / "b.py").write_text("import p.a\n", encoding="utf-8")
    graph = scan_tree([root])
    assert graph.importers_closure({"p.a"}) == {"p.a", "p.b"}


def test_import_graph_is_immutable_from_outside() -> None:
    graph = ImportGraph(imports={"a": {"b"}})
    with pytest.raises(AttributeError):
        graph.imports = {}  # type: ignore[misc]


def test_nodes_are_sorted(sample_project: Path) -> None:
    graph = scan_tree([sample_project / "src"])
    assert list(graph.nodes) == sorted(graph.nodes)
