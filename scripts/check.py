"""Run every check CI runs: format, lint, typecheck, tests.

uv run scripts/check.py
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STEPS = [
    ["ruff", "format", "--check", "."],
    ["ruff", "check", "."],
    ["pyright"],
    ["pytest", "-q"],
]


def main() -> int:
    for step in STEPS:
        print(f"$ {' '.join(step)}", flush=True)
        if subprocess.run(step, cwd=ROOT).returncode != 0:
            print(f"\nFAILED: {' '.join(step)}", file=sys.stderr)
            return 1
    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
