"""Prove the static permission checker rejects an unauthorized-role mutation."""

from __future__ import annotations

import copy
import importlib.util
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "permission_matrix_checker", ROOT / "docs" / "permission_matrix_test.py"
)
assert SPEC is not None and SPEC.loader is not None
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)


def _source() -> str:
    return (ROOT / "docs" / "MASTER_SPEC.md").read_text(encoding="utf-8")


def _openapi() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "docs" / "openapi.yaml").read_text(encoding="utf-8"))


def test_permission_matrix_accepts_current_contract() -> None:
    errors, operation_count = CHECKER.validate_permissions(_source(), _openapi())

    assert errors == []
    assert operation_count == 110


def test_permission_matrix_fails_for_injected_unauthorized_role() -> None:
    mutant = copy.deepcopy(_openapi())
    path, path_item = next(iter(mutant["paths"].items()))
    method = next(method for method in path_item if method in CHECKER.METHODS)
    path_item[method]["x-allowed-roles"].append("permission_test_probe")

    errors, _ = CHECKER.validate_permissions(_source(), mutant)

    assert any("permission_test_probe" in error for error in errors), path
