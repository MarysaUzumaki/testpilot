"""Command-line entry point."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from testpilot.analyze import ImpactReport, plan
from testpilot.diff import parse_diff
from testpilot.graph import scan_sources
from testpilot.html_report import write_html
from testpilot.report import render_json, render_markdown, render_matrix

__all__ = ["main"]

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_UNCOVERED = 2

DEFAULT_SOURCES = ("src", "tests")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="testpilot",
        description="Select the Python tests affected by a diff.",
    )
    parser.add_argument("--root", default=".", help="project root (default: current directory)")
    parser.add_argument(
        "--source",
        action="append",
        dest="sources",
        metavar="DIR",
        help="source directory relative to --root (repeatable; "
        "default: src and tests when present)",
    )
    parser.add_argument("--diff", metavar="FILE", help="unified diff file to read")
    parser.add_argument(
        "--git-range", metavar="RANGE", help="git revision range, e.g. origin/main...HEAD"
    )
    parser.add_argument("--out", metavar="FILE", help="write the Markdown report here")
    parser.add_argument("--json", metavar="FILE", help="write the JSON report here")
    parser.add_argument("--html", metavar="FILE", help="write a self-contained HTML report here")
    parser.add_argument("--matrix", metavar="FILE", help="write a CI job matrix here")
    parser.add_argument("--shards", type=int, default=1, help="matrix shard count (default: 1)")
    parser.add_argument(
        "--fail-on-uncovered",
        action="store_true",
        help=f"exit {EXIT_UNCOVERED} when a changed module has no test",
    )
    parser.add_argument("--title", default="TestPilot impact report", help="report heading")
    parser.add_argument("--quiet", action="store_true", help="do not print the Markdown report")
    return parser


def _read_diff(args: argparse.Namespace, root: Path) -> str:
    has_file = args.diff is not None
    has_range = args.git_range is not None
    if has_file == has_range:
        raise ValueError("pass exactly one of --diff or --git-range")

    if has_file:
        path = Path(args.diff)
        if not path.is_file():
            raise FileNotFoundError(f"diff file not found: {path}")
        return path.read_text(encoding="utf-8")

    result = subprocess.run(
        ["git", "-C", str(root), "diff", "--no-color", "--unified=0", args.git_range],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git diff failed for range {args.git_range!r}: "
            f"{(result.stderr or result.stdout).strip()}"
        )
    return result.stdout


def _resolve_sources(args: argparse.Namespace, root: Path) -> list[Path]:
    if args.sources:
        return [root / source for source in args.sources]
    present = [root / name for name in DEFAULT_SOURCES if (root / name).is_dir()]
    return present or [root]


def _report(args: argparse.Namespace) -> tuple[ImpactReport, int]:
    root = Path(args.root).resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"--root is not a directory: {root}")

    patch = _read_diff(args, root)
    index = scan_sources(_resolve_sources(args, root))
    report = plan(index, parse_diff(patch))

    markdown = render_markdown(report, title=args.title)
    if not args.quiet:
        sys.stdout.write(markdown)

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown, encoding="utf-8")

    if args.json:
        target = Path(args.json)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_json(report), encoding="utf-8")

    if args.html:
        write_html(
            report,
            Path(args.html),
            title=args.title,
            context={
                "revision": args.git_range or "diff file",
                "root": str(root),
                "shards": str(args.shards),
            },
        )

    if args.matrix:
        target = Path(args.matrix)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_matrix(report, args.shards) + "\n", encoding="utf-8")

    if args.fail_on_uncovered and report.uncovered_modules:
        return report, EXIT_UNCOVERED
    return report, EXIT_OK


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        _, code = _report(args)
    except (ValueError, OSError, RuntimeError) as exc:
        sys.stderr.write(f"testpilot: error: {exc}\n")
        return EXIT_ERROR
    return code


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
