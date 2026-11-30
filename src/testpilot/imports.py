"""Static import extraction.

The analyzer works on source text, never on imported modules, so it stays fast
and side-effect free: nothing here executes the code under analysis.
"""

from __future__ import annotations

import ast

__all__ = ["parse_imports"]


def _package_of(module: str) -> list[str]:
    return module.split(".")[:-1] if module else []


def _resolve_relative(module: str, level: int, current_module: str) -> str:
    """Turn ``level`` dots plus ``module`` into an absolute dotted name."""
    parts = _package_of(current_module)
    if level - 1 > len(parts) or (level > 1 and not parts):
        raise ValueError(
            "relative import goes beyond top-level package "
            f"(level={level}, module={current_module!r})"
        )
    base = parts[: len(parts) - (level - 1)]
    if module:
        base = [*base, *module.split(".")]
    return ".".join(base)


def parse_imports(source: str, current_module: str) -> set[str]:
    """Return every dotted name the source could refer to.

    For ``from pkg.sub import thing`` both ``pkg.sub`` and ``pkg.sub.thing`` are
    emitted: the first covers submodule imports, the second covers re-exports of
    names defined elsewhere in the package. Extra candidates only ever widen the
    graph, which is what a safety-oriented impact analysis wants.

    Raises:
        SyntaxError: when the source cannot be parsed.
        ValueError: when a relative import escapes the top-level package.
    """
    tree = ast.parse(source)
    found: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = _resolve_relative(node.module or "", node.level, current_module)
            else:
                base = node.module or ""

            if base:
                found.add(base)
            for alias in node.names:
                if alias.name == "*":
                    continue
                candidate = f"{base}.{alias.name}" if base else alias.name
                found.add(candidate)

    return found
