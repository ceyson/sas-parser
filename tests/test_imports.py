"""Guardrails against circular imports and dependency-layering violations.

Dependencies must flow one direction:
    cli -> scanner -> {blocks, statements, preprocessing, extractors, writers}
                    -> {models, utils, normalize}

Low-level modules must NEVER import the high-level orchestrator (`scanner`) or
the entry point (`cli`). This test fails fast if that rule is broken (e.g. a
stray `from .scanner import Scanner` inside `blocks.py`), which is the class of
error that produces "partially initialized module ... circular import".
"""
from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "inventory"

# Modules that sit *below* the orchestrator and therefore must not import it.
LOW_LEVEL_MODULES = [
    "models.py",
    "utils.py",
    "normalize.py",
    "preprocessing.py",
    "statements.py",
    "blocks.py",
    "writers.py",
]

FORBIDDEN_TARGETS = {"scanner", "cli"}


def _iter_import_targets(source: str):
    """Yield the top-level module name referenced by each import statement."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            # relative import: `from .scanner import X` -> module == "scanner"
            if node.module:
                yield node.module.split(".")[0]
        elif isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[-1]


def _py_files(paths: list[str]) -> list[Path]:
    return [PACKAGE_ROOT / p for p in paths]


@pytest.mark.parametrize("module_path", _py_files(LOW_LEVEL_MODULES), ids=lambda p: p.name)
def test_low_level_modules_do_not_import_orchestrator(module_path: Path):
    source = module_path.read_text(encoding="utf-8")
    targets = set(_iter_import_targets(source))
    offending = targets & FORBIDDEN_TARGETS
    assert not offending, (
        f"{module_path.name} imports {offending}; low-level modules must not "
        f"import the orchestrator/entry point (would create a circular import)"
    )


def test_extractor_modules_do_not_import_orchestrator():
    extractors_dir = PACKAGE_ROOT / "extractors"
    for path in extractors_dir.glob("*.py"):
        targets = set(_iter_import_targets(path.read_text(encoding="utf-8")))
        offending = targets & FORBIDDEN_TARGETS
        assert not offending, (
            f"extractors/{path.name} imports {offending}; extractors must not "
            f"import scanner/cli"
        )


def test_package_imports_without_cycle():
    # Fresh import of the full chain must succeed with no circular-import error.
    for name in ("inventory.models", "inventory.utils", "inventory.blocks",
                 "inventory.scanner", "inventory.cli"):
        importlib.import_module(name)
    from inventory.scanner import Scanner  # noqa: F401  (the reported failure)
