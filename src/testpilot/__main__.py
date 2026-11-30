"""Allow ``python -m testpilot`` as an alternative to the console script."""

from __future__ import annotations

from testpilot.cli import main

raise SystemExit(main())
