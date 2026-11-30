"""Import extraction: every rule the graph relies on is pinned here."""

from __future__ import annotations

import pytest

from testpilot.imports import parse_imports


def test_plain_imports_are_collected() -> None:
    assert parse_imports("import os\nimport sys\n", "m") == {"os", "sys"}


def test_dotted_import_keeps_full_path() -> None:
    assert parse_imports("import pkg.sub.mod\n", "m") == {"pkg.sub.mod"}


def test_aliased_import_uses_module_not_alias() -> None:
    assert parse_imports("import pkg.sub as s\n", "m") == {"pkg.sub"}


def test_from_import_yields_module_and_name_candidate() -> None:
    assert parse_imports("from pkg.sub import thing\n", "m") == {"pkg.sub", "pkg.sub.thing"}


def test_from_import_with_multiple_names() -> None:
    assert parse_imports("from pkg import a, b\n", "m") == {"pkg", "pkg.a", "pkg.b"}


def test_star_import_keeps_package_only() -> None:
    assert parse_imports("from pkg.sub import *\n", "m") == {"pkg.sub"}


def test_relative_import_binds_to_current_package() -> None:
    assert parse_imports("from . import sibling\n", "pkg.a") == {"pkg", "pkg.sibling"}


def test_relative_import_with_module_part() -> None:
    assert parse_imports("from .mod import x\n", "pkg.a") == {"pkg.mod", "pkg.mod.x"}


def test_double_relative_import_walks_up_one_package() -> None:
    assert parse_imports("from .. import b\n", "pkg.inner.a") == {"pkg", "pkg.b"}


def test_relative_import_beyond_top_level_is_rejected() -> None:
    with pytest.raises(ValueError, match="beyond top-level package"):
        parse_imports("from ... import x\n", "pkg.a")


def test_imports_inside_functions_and_conditionals_are_found() -> None:
    source = "def lazy() -> None:\n    import pkg.heavy\n\nif True:\n    from pkg import flag\n"
    assert parse_imports(source, "m") == {"pkg.heavy", "pkg", "pkg.flag"}


def test_syntax_error_propagates() -> None:
    with pytest.raises(SyntaxError):
        parse_imports("def broken(:\n", "m")


def test_empty_source_yields_no_imports() -> None:
    assert parse_imports("", "m") == set()


def test_relative_import_from_top_level_module_is_rejected() -> None:
    with pytest.raises(ValueError, match="beyond top-level package"):
        parse_imports("from .. import x\n", "toplevel")
