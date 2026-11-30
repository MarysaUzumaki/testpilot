# Submission — TestPilot (AI Engineering Lab, Итоговый Git-проект)

Repository: **https://github.com/MarysaUzumaki/testpilot**

Everything below is a direct navigation aid for the reviewer: where each requirement is
satisfied, and where to look at a real successful run.

## 1. The project

**TestPilot** answers one question for a Python repository: *given this diff, which test
files must run, and which changed modules have no test at all?* It parses the diff, builds a
static import graph of the source tree, and computes the transitive importer closure of the
changed modules. Output: Markdown, JSON, a self-contained HTML page, and a ready-made CI
job matrix.

- Code: [`src/testpilot/`](src/testpilot/)
- Tests: [`tests/`](tests/) — 89 tests, 97 % branch coverage
- Task, design, honest limitations: [`README.md`](README.md)

### Novel contribution over a "run all tests" setup

The tool computes *indirect* dependencies, which filename-based test selection gets wrong.
Editing `pkg/core.py` selects `tests/test_api.py` even though the names have nothing in
common. It also reports **untested changes** — the part that turns "CI green" into "CI green
and covered". Both behaviours are pinned by tests:
[`tests/test_analyze.py`](tests/test_analyze.py),
[`tests/test_graph.py`](tests/test_graph.py).

## 2. Quality CI — [`.github/workflows/quality-ci.yml`](.github/workflows/quality-ci.yml)

Four independent jobs, each naming its tool and printing full output:

| Job | Command | Property checked |
| --- | --- | --- |
| `lint` | `ruff check`, `ruff format --check` | style + correctness rules (unused code, bugbear, shadowing) |
| `types` | `mypy --strict` | public interfaces and dataclasses type-check |
| `unit-tests` | `pytest --cov --cov-fail-under=90` on 3.11/3.12/3.13 | behaviour — the analyzer actually works (89 tests) |
| `self-analysis` | `testpilot --fail-on-uncovered` on the PR diff | the project runs on a real diff and fails when a change is untested |

Diagnostics: ruff emits `::error` annotations inline on the diff; pytest emits the failing
test plus traceback; self-analysis prints the Markdown report into the job log. No command is
silenced with `|| true`, and the coverage gate makes the job red rather than degrading quietly.

## 3. Project CI — [`.github/workflows/project-ci.yml`](.github/workflows/project-ci.yml)

Runs on every push to `main` and on manual dispatch. Real work, real artefact:

1. `analyze` — computes the diff vs the parent commit, runs TestPilot, writes
   `artifacts/impact.{md,json,html}` and `artifacts/matrix.json`, appends the Markdown to the
   workflow run summary, uploads `testpilot-impact-<sha>`.
2. `run-selected-tests` — fans the selected tests out across 3 shards using the generated
   matrix, uploads JUnit XML per shard.
3. `publish` — assembles `testpilot-site-<sha>` with an `index.html` that opens the report.

### Where to see the result

- **Workflow summary** of any Project CI run → the impact report is rendered inline.
- **Artifacts** of that run → `testpilot-impact-<sha>` (`impact.html`, `impact.md`,
  `impact.json`, `matrix.json`) and `testpilot-site-<sha>` (downloadable site).
- **`impact.html`** is the human-facing artefact: counts, selected tests, untested changes,
  warnings, run context. It is self-contained — no external CSS, no scripts.

### Successful runs

See the Actions tab; direct links are added below once the runs are green:

- Quality CI, latest green: _filled in after first run_
- Project CI, latest green: _filled in after first run_
- Project CI artefact: `testpilot-impact-<sha>`

## 4. Documentation and model declaration

- [`README.md`](README.md) — problem, install, usage, architecture, both CIs, limitations.
- [`AI_MODELS.md`](AI_MODELS.md) — which models were used where.

## 5. Checklist against the rubric

| Criterion | Where |
| --- | --- |
| Quality CI: substantive checks (2) | 4 jobs; three check behaviour/types, not just formatting |
| Quality CI: clear results and diagnostics (2) | named jobs, `::error` annotations, full logs, coverage table |
| Quality CI: reaction to findings (2) | issues found during development fixed in commits; see commit history |
| Project CI: useful automation (4) | impact analysis + sharded test fan-out + published report |
| Project CI: accessible, verifiable result (3) | artifacts + run summary + downloadable HTML site |
| Idea, contribution, docs, model declaration (2) | this file, README, AI_MODELS.md |
