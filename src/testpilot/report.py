"""Render an :class:`ImpactReport` as Markdown, JSON or a CI job matrix."""

from __future__ import annotations

import json

from testpilot.analyze import ImpactReport

__all__ = ["render_json", "render_markdown", "render_matrix"]


def _bullet_list(items: list[str], empty: str) -> list[str]:
    if not items:
        return [f"_{empty}_", ""]
    return [f"- `{item}`" for item in items] + [""]


def _tests_list(report: ImpactReport, empty: str) -> list[str]:
    """Selected tests, with the import chain that pulled each one in."""
    if not report.affected_tests:
        return [f"_{empty}_", ""]
    lines = []
    for test in report.affected_tests:
        reason = report.reasons.get(test)
        suffix = f" — {reason}" if reason else ""
        lines.append(f"- `{test}`{suffix}")
    return [*lines, ""]


def render_markdown(report: ImpactReport, title: str = "TestPilot impact report") -> str:
    """Human-readable report, safe to paste into a PR comment or CI summary."""
    lines: list[str] = [f"# {title}", ""]

    if not report.has_findings:
        lines += [
            "No Python changes detected in this diff — nothing to select.",
            "",
            f"Test files discovered: **{report.total_tests}**.",
            "",
        ]
        return "\n".join(lines)

    lines += [
        f"**{len(report.affected_tests)} of {report.total_tests}** test files need to run.",
        "",
        "## Changed modules",
        "",
        *_bullet_list(report.changed_modules, "none"),
        "## Tests to run",
        "",
        *_tests_list(report, "none — changes are not covered"),
        "## Untested changes",
        "",
        *_bullet_list(report.uncovered_modules, "every changed module is covered"),
    ]

    if report.deleted_modules:
        lines += ["## Deleted modules", "", *_bullet_list(report.deleted_modules, "none")]

    if report.warnings:
        lines += ["## Warnings", ""]
        lines += [f"- {warning}" for warning in report.warnings]
        lines.append("")

    return "\n".join(lines)


def render_json(report: ImpactReport) -> str:
    """Stable machine-readable form for other tools and artefacts."""
    payload = {
        "affected_tests": report.affected_tests,
        "changed_modules": report.changed_modules,
        "deleted_modules": report.deleted_modules,
        "reasons": dict(sorted(report.reasons.items())),
        "total_tests": report.total_tests,
        "uncovered_modules": report.uncovered_modules,
        "warnings": report.warnings,
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def render_matrix(report: ImpactReport, shards: int) -> str:
    """GitHub Actions ``matrix`` payload splitting the affected tests into shards."""
    if shards < 1:
        raise ValueError(f"shards must be at least 1, got {shards}")

    tests = report.affected_tests
    if not tests:
        return json.dumps({"include": []}, sort_keys=True)

    size, remainder = divmod(len(tests), shards)
    include: list[dict[str, object]] = []
    cursor = 0
    for shard in range(1, shards + 1):
        take = size + (1 if shard <= remainder else 0)
        chunk = tests[cursor : cursor + take]
        cursor += take
        if chunk:
            include.append({"shard": shard, "tests": " ".join(chunk)})
    return json.dumps({"include": include}, sort_keys=True)
