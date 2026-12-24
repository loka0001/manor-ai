"""Command-line behaviour of scripts/check_import_structure.py."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_import_structure.py"), *args],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


def test_import_check_reads_only_the_given_paths(tmp_path: Path) -> None:
    bad = tmp_path / "bad.ts"
    bad.write_text('const a = 1;\nimport b from "b";\n')
    good = tmp_path / "good.ts"
    good.write_text('import b from "b";\n')
    skipped = tmp_path / "node_modules"
    skipped.mkdir()
    (skipped / "dep.ts").write_text(bad.read_text())

    assert _run(str(good)).returncode == 0
    for args in ([str(bad)], [str(tmp_path)], [str(tmp_path), str(bad)]):
        result = _run(*args)
        assert result.returncode == 1
        assert result.stdout.count("static import after code") == 1


def test_import_check_refuses_a_missing_path_and_names_a_skipped_file() -> None:
    missing = _run("does/not/exist")
    assert missing.returncode == 2
    assert "does/not/exist" in missing.stderr

    other = _run("scripts/check_import_structure.py")
    assert other.returncode == 0
    assert "skipped" in other.stderr
