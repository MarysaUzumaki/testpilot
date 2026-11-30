# TestPilot — change-impact analysis for Python test suites

**Run only the tests your change can actually break.**

Large Python repositories have the opposite problem to small ones: a full `pytest` run
takes minutes, so people skip it, or run it after pushing. TestPilot reads a git diff,
walks the project's static import graph, and answers one question:

> Given these changes, which test files must run — and which changed modules have *no*
> test covering them at all?

The output is a Markdown report, a JSON payload for other tools, and a ready-to-use CI
job matrix that splits the selected tests across shards.

## The problem it solves

| Approach | Cost | Misses |
| --- | --- | --- |
| Run the whole suite | slow, grows with repo size | — |
| Run only tests whose *filename* matches the changed module | fast | every indirect dependency (`api → util → core`) |
| **TestPilot: transitive importer closure** | fast | dynamic imports (`importlib`, plugin registries) |

The "match by filename" heuristic is the common one and it is wrong in the very case that
matters: you edit `core.py`, and the test that breaks is `test_api.py`, three import hops
away. TestPilot computes that closure explicitly.

## What the user gets

Given a diff, TestPilot produces:

1. **A list of test files to run** — the transitive importers of every changed module,
   restricted to test files. Nothing else runs.
2. **An "untested changes" list** — changed modules that no test file transitively imports.
   This is the highest-value output: it turns "CI is green" into "CI is green *and* covered".
3. **Warnings** — deleted modules still referenced elsewhere, changed files that are not in
   the import graph (new files, files outside the scanned roots).
4. **A CI job matrix** — `{"include": [{"shard": 1, "tests": "tests/test_a.py …"}]}`.

## Install and run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"

# analyse a saved patch
testpilot --root . --diff changes.diff --out impact.md --json impact.json

# or analyse commits directly
testpilot --root . --git-range origin/main...HEAD --out impact.md

# produce a sharded CI matrix and fail when a change has no test
testpilot --root . --git-range HEAD~1..HEAD --matrix matrix.json --shards 2 --fail-on-uncovered
```

Exit codes: `0` success, `1` bad input (missing file, bad git range, invalid arguments),
`2` findings when `--fail-on-uncovered` was given.

### Example

```
# TestPilot impact report

**2 of 12** test files need to run.

## Changed modules

- `pkg.api`
- `pkg.core`

## Tests to run

- `tests/test_api.py`
- `tests/test_core.py`

## Untested changes

- `pkg.orphan`
```

## How it works

```
             git diff                    source tree
                │                            │
       ┌────────▼────────┐        ┌──────────▼──────────┐
       │  diff.parse_diff │        │ graph.scan_sources  │
       │  paths + lines   │        │ AST import extraction│
       └────────┬─────────┘        └──────────┬──────────┘
                │                             │
                └──────────┬──────────────────┘
                  ┌────────▼─────────┐
                  │ analyze.plan     │  transitive importer closure
                  │ report.ImpactReport │  + coverage gap detection
                  └────────┬─────────┘
                           │
        ┌──────────────────┼──────────────────┐
   Markdown            JSON              CI matrix
```

1. `imports.parse_imports` walks the AST and emits every dotted name a module could refer
   to, including relative imports resolved against the current package. Name candidates
   (`from pkg import thing` → `pkg.thing`) are kept, then filtered against the set of real
   modules, so attribute references do not pollute the graph.
2. `graph.scan_sources` parses every `.py` file under the given roots and keeps the
   file ↔ module mapping. Files with syntax errors or undecodable bytes are skipped, not
   fatal: a half-finished branch should still produce a usable report.
3. `graph.ImportGraph.importers_closure` walks the *reverse* edges breadth-first, which
   gives the set of modules that transitively import a seed. Cycles terminate via a visited set.
4. `analyze.plan` joins the two: changed paths → modules → closure → test files. Modules in
   the closure with no test importer become the "untested changes" list.

Diff parsing is a small state machine over the unified-diff format. It handles new,
deleted and renamed files, binary diffs, multi-hunk files, and the
`\ No newline at end of file` marker, which must not shift line counters. Line numbers are
recorded but the current selection strategy is file-level; they are emitted for tools that
want finer granularity later.

## Quality CI

`.github/workflows/quality-ci.yml` — four independent, named jobs. Each prints what it
checks, with which command, and the full output:

| Job | Tool | What it proves |
| --- | --- | --- |
| `lint` | `ruff check` + `ruff format --check` | style and a broad set of correctness rules (unused code, shadowing, bugbear patterns) |
| `types` | `mypy --strict` | the public interfaces and dataclasses actually type-check |
| `unit-tests` | `pytest` with `--cov` | the analyzer behaves as specified — **82 tests, 97 % branch coverage** |
| `self-analysis` | `testpilot` on its own PR diff | the project works on a real diff; fails if the PR changes a module with no covering test |

The last job is the interesting one: the project analyses itself. It fails the build when a
change adds an untested module, which is exactly the property the tool sells.

Coverage threshold is enforced at 90 % in the workflow (`--cov-fail-under=90`), so the job
goes red rather than quietly degrading.

## Project CI

`.github/workflows/project-ci.yml` — runs on every push to `main` and on manual dispatch.
It does real work and publishes a real artefact:

1. Computes the diff against the previous commit and runs TestPilot over it.
2. Writes `impact.md` (Markdown) and `impact.json` (machine-readable) into `artifacts/`.
3. Builds a static HTML page from the JSON — the artefact a human actually opens.
4. Generates the sharded job matrix and runs the selected tests in a fan-out job.
5. Uploads everything as the `testpilot-impact-<sha>` artifact and appends the report to the
   workflow run summary.

See [`SUBMISSION.md`](SUBMISSION.md) for the exact links to successful runs and artefacts.

## Repository layout

```
src/testpilot/
  imports.py   AST import extraction
  graph.py     source scanning + import graph + importer closure
  diff.py      unified-diff parser
  analyze.py   diff + graph -> ImpactReport
  report.py    Markdown / JSON / matrix rendering
  cli.py       argument parsing, exit codes
tests/         82 tests across 6 modules
```

## Limitations, stated honestly

- **Dynamic imports are invisible.** `importlib.import_module("pkg.x")`, plugin
  registries, and `__getattr__`-based lazy exports are not in the static graph. A module
  reached only that way will look untested. This is a deliberate trade: static analysis is
  deterministic, fast and needs no execution.
- **Selection is file-level.** A change to a docstring selects the same tests as a change to
  a function body. Line numbers are parsed to support future refinement.
- **Monorepo roots must be declared.** Paths outside the scanned roots are reported as
  warnings rather than silently ignored, so misconfiguration is visible.
- **Name candidates widen the graph.** `from pkg import thing` also records `pkg.thing`.
  If something is imported, it is more likely to be relevant than not.

## License

MIT.
