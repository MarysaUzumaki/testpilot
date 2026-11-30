# AI model declaration

This project was built with AI assistance. Below is a precise account of which models were
used and for what. No model is used *inside* the application at runtime — TestPilot is
deterministic static analysis and performs no inference.

## Models used during development

| Model | Where it was used | What it produced |
| --- | --- | --- |
| Claude (Anthropic), agentic coding session | idea, architecture, all source code, tests, CI workflows, documentation | the whole initial implementation: `imports.py`, `graph.py`, `diff.py`, `analyze.py`, `report.py`, `html_report.py`, `cli.py`, the 89-test suite, both workflows, README/SUBMISSION |

## How the work was split

- **Human (student):** chose the topic, approved the design, defined the evaluation
  criteria (what Quality CI must prove, what Project CI must produce), reviewed output,
  decided what to keep and what to cut, owns the submission.
- **AI:** wrote the code and tests, ran them locally, fixed the failures that the checks
  surfaced (type errors, a deleted-test edge case, path-prefix bugs in the graph), and
  drafted the documentation.

## Verification, not trust

Every claim in the README about behaviour is backed by a test in `tests/`, and the same
checks run in CI on a clean runner. The workflow logs, not the AI's summary, are the source
of truth for "it works".

## Not used

- No LLM API is called by the application.
- No model weights, training data or fine-tuning are part of this repository.
- No secrets, API keys or personal data are committed.
