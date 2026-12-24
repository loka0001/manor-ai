"""Command-line behaviour of scripts/check_api_versions.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _run(*args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_api_versions.py"), *args],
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
    result = _run("--json", **env)
    json.loads(result.stdout)
    assert warning in result.stderr
    assert bool(result.stderr) is bool(warning)
