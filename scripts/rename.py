"""Rename the template placeholders to your project's names.

    uv run scripts/rename.py --name my-tool [--display MyTool] [--dry-run]

Replaces, in every text file:
    AgentKit   -> --display (defaults to PascalCase of --name)
    Agentkit   -> PascalCase of --name   (class names like AgentkitError)
    AGENTKIT   -> UPPER_SNAKE of --name  (env vars)
    agentkit_  -> snake_case of --name   (modules like agentkit_core)
    agentkit   -> --name                 (distributions, commands, paths)
and renames paths containing "agentkit" (e.g. skills/agentkit, src/agentkit_core).
Then reformats with ruff and refreshes uv.lock.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".venv", "__pycache__", ".ruff_cache", ".pytest_cache", "dist"}
TEXT_SUFFIXES = {
    ".py",
    ".toml",
    ".md",
    ".json",
    ".yml",
    ".yaml",
    ".svg",
    ".txt",
    ".example",
    ".lock",
}
TEXT_NAMES = {".gitignore", ".gitattributes", "LICENSE"}


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--name", required=True, help="kebab-case project name, e.g. my-tool")
    parser.add_argument("--display", help="display name, e.g. MyTool")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    name: str = args.name
    if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
        print("--name must be kebab-case (e.g. sendkit, my-tool)", file=sys.stderr)
        return 1

    words = name.split("-")
    pascal = "".join(w[:1].upper() + w[1:] for w in words)
    replacements = [
        (re.compile("AgentKit"), args.display or pascal),
        (re.compile("Agentkit"), pascal),
        (re.compile("AGENTKIT"), "_".join(words).upper()),
        (re.compile("agentkit(?=_)"), "_".join(words)),
        (re.compile("agentkit"), name),
    ]

    def apply(text: str) -> str:
        for pattern, value in replacements:
            text = pattern.sub(value, text)
        return text

    paths = [
        p
        for p in ROOT.rglob("*")
        if not SKIP_DIRS.intersection(p.relative_to(ROOT).parts) and p != Path(__file__).resolve()
    ]

    changed = 0
    for path in paths:
        if not path.is_file() or (path.suffix not in TEXT_SUFFIXES and path.name not in TEXT_NAMES):
            continue
        before = path.read_text(encoding="utf-8")
        after = apply(before)
        if before != after:
            changed += 1
            print(f"{'would edit' if args.dry_run else 'edit'}  {path.relative_to(ROOT)}")
            if not args.dry_run:
                path.write_text(after, encoding="utf-8", newline="\n")

    # Deepest paths first so parent renames don't invalidate children.
    to_rename = sorted(
        (p for p in paths if "agentkit" in p.name), key=lambda p: len(p.parts), reverse=True
    )
    for path in to_rename:
        target = path.with_name(apply(path.name))
        verb = "would move" if args.dry_run else "move"
        print(f"{verb}  {path.relative_to(ROOT)} -> {target.relative_to(ROOT)}")
        if not args.dry_run:
            path.rename(target)

    prefix = "[dry-run] " if args.dry_run else ""
    print(f"\n{prefix}{changed} files updated, {len(to_rename)} paths renamed.")

    if not args.dry_run:
        # New names change import order and line widths: re-sort, reformat, re-lock.
        subprocess.run(
            ["uv", "run", "ruff", "check", "--fix", "--select", "I,RUF022", "."],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["uv", "run", "ruff", "format", "."], cwd=ROOT, check=True, capture_output=True
        )
        subprocess.run(["uv", "lock"], cwd=ROOT, check=True, capture_output=True)
        print("Formatted and re-locked. Next: uv sync && uv run scripts/check.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
