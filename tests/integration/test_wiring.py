"""Cross-package checks: the dependency rules from docs/architecture.md."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _imported_top_level_modules(src: Path) -> set[str]:
    modules: set[str] = set()
    for path in src.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                modules.add(node.module.split(".")[0])
    return modules


def test_llm_does_not_import_core_or_cli() -> None:
    imported = _imported_top_level_modules(ROOT / "packages/docveil-llm/src")
    assert not imported & {"docveil_core", "docveil_cli"}


def test_core_does_not_import_cli() -> None:
    imported = _imported_top_level_modules(ROOT / "packages/docveil-core/src")
    assert "docveil_cli" not in imported
