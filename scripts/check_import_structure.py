#!/usr/bin/env python3
"""Check import placement that is not covered by the repo's current linters."""
from __future__ import annotations

import argparse
import re
import sys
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
    return path.suffix not in EXTENSIONS or any(part in SKIP_PARTS for part in path.parts)


def _import_continues(line: str) -> bool:
    stripped = line.rstrip(";")
    return not (line.endswith(";") or IMPORT_END_RE.search(stripped))


def _scan_lines(source: str) -> list[tuple[int, str, bool]]:
    """Return `(lineno, stripped_line, starts_in_non_code)` while tracking JS/TS comments and strings.

    `starts_in_non_code` is True when the line begins inside a block comment or a
    multi-line string / template literal (outside `${...}` interpolation code),
    so embedded snippets such as Python `import ...` inside e2e template literals
    are not mistaken for top-level static JS/TS imports.
    """
    results: list[tuple[int, str, bool]] = []
    in_block_comment = False
    quote: str | None = None  # "'" or '"'
    # Each entry in `template_expr_braces` represents an active template literal:
    # `None` means currently inside template text; an `int` >= 0 means inside `${...}`
    # with that many nested `{` braces open inside the expression.
    template_expr_braces: list[int | None] = []

    for lineno, raw in enumerate(source.splitlines(), 1):
        starts_in_non_code = (
            in_block_comment
            or quote is not None
            or (bool(template_expr_braces) and template_expr_braces[-1] is None)
        )
        results.append((lineno, raw.strip(), starts_in_non_code))

        i = 0
        n = len(raw)
        while i < n:
            ch = raw[i]
            nxt = raw[i + 1] if i + 1 < n else ""

            if in_block_comment:
                if ch == "*" and nxt == "/":
                    in_block_comment = False
                    i += 2
                else:
                    i += 1
                continue

            if quote is not None:
                if ch == "\\":
                    i += 2
                    continue
                if ch == quote:
                    quote = None
                i += 1
                continue

            if template_expr_braces and template_expr_braces[-1] is None:
                if ch == "\\":
                    i += 2
                    continue
                if ch == "`":
                    template_expr_braces.pop()
                    i += 1
                    continue
                if ch == "$" and nxt == "{":
                    template_expr_braces[-1] = 0
                    i += 2
                    continue
                i += 1
                continue

            # Normal code (top-level or inside a template `${...}` expression)
            if ch == "/" and nxt == "/":
                break
            if ch == "/" and nxt == "*":
                in_block_comment = True
                i += 2
                continue
            if ch in ("'", '"'):
                quote = ch
                i += 1
                continue
            if ch == "`":
                template_expr_braces.append(None)
                i += 1
                continue
            if template_expr_braces and template_expr_braces[-1] is not None:
                if ch == "{":
                    template_expr_braces[-1] += 1
                elif ch == "}":
                    if template_expr_braces[-1] == 0:
                        template_expr_braces[-1] = None
                    else:
                        template_expr_braces[-1] -= 1
            i += 1

        # Unescaped single/double-quoted strings end at newline unless line-continued with `\`
        if quote is not None and not raw.endswith("\\"):
            quote = None

    return results


def _violations(path: Path) -> list[tuple[int, str]]:
    source = path.read_text(errors="ignore")
    out: list[tuple[int, str]] = []
    code_seen = False
    in_import = False

    for lineno, line, starts_in_non_code in _scan_lines(source):
        if starts_in_non_code:
            continue
        if in_import:
            if not _import_continues(line):
                in_import = False
            continue
        if not line:
            continue
        if lineno == 1 and line.startswith("#!"):
            continue
        if line.startswith("/*") or line.startswith("//") or line in DIRECTIVES:
            continue

        if STATIC_IMPORT_RE.match(line):
            if code_seen:
                out.append((lineno, line))
            if _import_continues(line):
                in_import = True
            continue

        code_seen = True

    return out


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _collect_files(args: list[str]) -> list[Path] | None:
    files: list[Path] = []
    seen: set[Path] = set()

    def add(path: Path) -> None:
        if path not in seen:
            seen.add(path)
            files.append(path)

    if not args:
        for root_name in SEARCH_ROOTS:
            root = ROOT / root_name
            if not root.exists():
                continue
            for path in root.rglob("*"):
                if path.is_file() and not _should_skip(path):
                    add(path)
        return files

    for arg in args:
        candidate = Path(arg)
        if not candidate.is_absolute():
            candidate = ROOT / candidate
        candidate = candidate.resolve()
        if not candidate.exists():
            print(f"Path does not exist: {arg}", file=sys.stderr)
            return None
        if candidate.is_dir():
            for path in candidate.rglob("*"):
                if path.is_file() and not _should_skip(path):
                    add(path)
        elif candidate.is_file():
            # An explicitly named file is checked even if its extension is
            # normally skipped, because the user named it deliberately.
            # SKIP_PARTS directories still skip.
            if not any(part in SKIP_PARTS for part in candidate.parts):
                add(candidate)

    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check import placement in the given files or directories. "
        "With no paths, scans the whole repo as before."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Files or directories to check, relative to the repo root or absolute. "
        "Defaults to the apps, packages, scripts and tests trees.",
    )
    parsed = parser.parse_args(argv)

    files = _collect_files(parsed.paths)
    if files is None:
        return 2

    failures: list[str] = []
    for path in files:
        for lineno, line in _violations(path):
            failures.append(f"{_display_path(path)}:{lineno}: static import after code: {line}")

    if failures:
        print("Import structure check failed:")
        print("\n".join(failures))
        return 1

    print("Import structure check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
