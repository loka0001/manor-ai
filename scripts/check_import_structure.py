#!/usr/bin/env python3
"""Check import placement that is not covered by the repo's current linters.

Usage:
  python scripts/check_import_structure.py                      # apps, packages, scripts, tests
  python scripts/check_import_structure.py apps/web/src         # one directory
  python scripts/check_import_structure.py apps/web/src/main.tsx packages/core

Paths are relative to the repo root, or absolute. A named file with another
extension, or inside a skipped directory such as node_modules, is skipped and
reported on stderr.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEARCH_ROOTS = ("apps", "packages", "scripts", "tests")
EXTENSIONS = {".cjs", ".js", ".jsx", ".mjs", ".ts", ".tsx"}
SKIP_PARTS = {".vite", ".wxt", "build", "coverage", "dist", "node_modules"}

STATIC_IMPORT_RE = re.compile(r"^import(?:\s|\{|\*)")
IMPORT_END_RE = re.compile(r"(?:^import\s+[\"'][^\"']+[\"']|from\s+[\"'][^\"']+[\"'])$")
DIRECTIVES = {
    '"use client";',
    '"use strict";',
    "'use client';",
    "'use strict';",
}


def _should_skip(path: Path) -> bool:
    # Only directories inside the repo count: a checkout under .../build/ is not a build output.
    parts = path.relative_to(ROOT).parts if path.is_relative_to(ROOT) else path.parts
    return path.suffix not in EXTENSIONS or any(part in SKIP_PARTS for part in parts)


def _import_continues(line: str) -> bool:
    stripped = line.rstrip(";")
    return not (line.endswith(";") or IMPORT_END_RE.search(stripped))


def _violations(path: Path) -> list[tuple[int, str]]:
    lines = path.read_text(errors="ignore").splitlines()
    out: list[tuple[int, str]] = []
    code_seen = False
    in_block_comment = False
    in_import = False

    for lineno, raw in enumerate(lines, 1):
        line = raw.strip()

        if in_import:
            if not _import_continues(line):
                in_import = False
            continue
        if not line:
            continue
        if lineno == 1 and line.startswith("#!"):
            continue
        if in_block_comment:
            if "*/" in line:
                in_block_comment = False
            continue
        if line.startswith("/*"):
            if "*/" not in line:
                in_block_comment = True
            continue
        if line.startswith("//") or line in DIRECTIVES:
            continue

        if STATIC_IMPORT_RE.match(line):
            if code_seen:
                out.append((lineno, line))
            if _import_continues(line):
                in_import = True
            continue

        code_seen = True

    return out


def _display(path: Path) -> str:
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def _files(roots: list[Path]) -> Iterator[Path]:
    """Every file to check, once, also when the given paths overlap."""
    seen: set[Path] = set()
    for root in roots:
        for path in [root] if root.is_file() else root.rglob("*"):
            if path in seen or not path.is_file():
                continue
            seen.add(path)
            if not _should_skip(path):
                yield path
            elif path == root:
                print(f"{_display(path)}: skipped, not a JavaScript or TypeScript source file.", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("paths", nargs="*", help="files or directories to check (default: the whole repo)")
    args = parser.parse_args(argv)

    if args.paths:
        roots = [(ROOT / name).resolve() for name in args.paths]
        missing = [name for name, root in zip(args.paths, roots) if not root.exists()]
        if missing:
            print(f"No such file or directory: {', '.join(missing)}", file=sys.stderr)
            return 2
    else:
        roots = [ROOT / name for name in SEARCH_ROOTS if (ROOT / name).exists()]

    failures: list[str] = []
    for path in _files(roots):
        for lineno, line in _violations(path):
            failures.append(f"{_display(path)}:{lineno}: static import after code: {line}")

    if failures:
        print("Import structure check failed:")
        print("\n".join(failures))
        return 1

    print("Import structure check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
