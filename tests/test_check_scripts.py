"""Command-line behaviour of the standalone check scripts."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _run(script: str, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script), *args],
        cwd=ROOT,
        env={**os.environ, **env},
        check=False,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    ("env", "warning"),
    [
        ({"API_VERSION_FAIL_PCT": "ninety"}, "API_VERSION_FAIL_PCT='ninety' is not an integer; using default 90."),
        ({"API_VERSION_FAIL_PCT": "150"}, "API_VERSION_FAIL_PCT=150 is outside 0-100; using 100."),
        ({"API_VERSION_WARN_PCT": "95"}, "warn (95%) is above fail (90%)"),
        ({}, ""),
    ],
    ids=["not_a_number", "out_of_range", "warn_above_fail", "defaults"],
)
def test_bad_thresholds_warn_on_stderr_only(env: dict[str, str], warning: str) -> None:
    result = _run("check_api_versions.py", "--json", **env)
    json.loads(result.stdout)
    assert warning in result.stderr
    assert bool(result.stderr) is bool(warning)


def test_import_check_reads_only_the_given_paths(tmp_path: Path) -> None:
    bad = tmp_path / "bad.ts"
    bad.write_text('const a = 1;\nimport b from "b";\n')
    good = tmp_path / "good.ts"
    good.write_text('import b from "b";\n')
    skipped = tmp_path / "node_modules"
    skipped.mkdir()
    (skipped / "dep.ts").write_text(bad.read_text())

    assert _run("check_import_structure.py", str(good)).returncode == 0
    for args in ([str(bad)], [str(tmp_path)], [str(tmp_path), str(bad)]):
        result = _run("check_import_structure.py", *args)
        assert result.returncode == 1
        assert result.stdout.count("static import after code") == 1


def test_import_check_refuses_a_missing_path_and_names_a_skipped_file() -> None:
    missing = _run("check_import_structure.py", "does/not/exist")
    assert missing.returncode == 2
    assert "does/not/exist" in missing.stderr

    other = _run("check_import_structure.py", "scripts/check_import_structure.py")
    assert other.returncode == 0
    assert "skipped" in other.stderr
