from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_module():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "check_import_structure.py"
    spec = importlib.util.spec_from_file_location("check_import_structure", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ignores_imports_inside_template_literals(tmp_path: Path) -> None:
    mod = _load_module()
    sample = tmp_path / "embedded.spec.ts"
    sample.write_text(
        'import { test } from "@playwright/test";\n'
        "\n"
        "const script = `\n"
        "import base64\n"
        "import sys\n"
        "from pathlib import Path\n"
        "`;\n"
        "export const ok = script.length > 0;\n",
        encoding="utf-8",
    )

    assert mod._violations(sample) == []
    assert mod.main([str(sample)]) == 0


def test_still_flags_real_import_after_template_literal_and_interpolations(tmp_path: Path) -> None:
    mod = _load_module()
    sample = tmp_path / "mixed.ts"
    sample.write_text(
        'import { a } from "./a";\n'
        "const label = `prefix ${(() => { const inner = `\\`\n"
        "import fake_nested\n"
        "`; return inner; })()} suffix\n"
        "import fake_outer\n"
        "`;\n"
        'import { late } from "./late";\n',
        encoding="utf-8",
    )

    assert mod._violations(sample) == [(7, 'import { late } from "./late";')]
    assert mod.main([str(sample)]) == 1


def test_ignores_escaped_multiline_strings_and_block_comments(tmp_path: Path) -> None:
    mod = _load_module()
    sample = tmp_path / "strings.ts"
    sample.write_text(
        'import { x } from "./x";\n'
        'const text = "line1 \\\n'
        'import not_an_import";\n'
        "/* comment\n"
        "import also_not_an_import\n"
        "*/\n"
        'const url = "http://example.com/`not_a_template";\n'
        'import { realLate } from "./realLate";\n',
        encoding="utf-8",
    )

    assert mod._violations(sample) == [(8, 'import { realLate } from "./realLate";')]
