#!/usr/bin/env python3
"""Static method-level permission/role consistency check (no HTTP calls)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent
MASTER = ROOT / "MASTER_SPEC.md"
OPENAPI = ROOT / "openapi.yaml"
ROW = re.compile(
    r"^\|\s*(GET|POST|PATCH|PUT|DELETE)\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*(.*?)\s*\|$",
    re.MULTILINE,
)
PERMISSION = re.compile(r"^([a-z][a-z0-9:_-]+)\s+\[([^]]+)\]", re.MULTILINE)
METHODS = {"get", "post", "patch", "put", "delete"}


def validate_permissions(
    source: str, openapi: dict[str, Any]
) -> tuple[list[str], int]:
    """Return permission mismatches; callers can inject a deliberate bad role."""
    section_start = source.index("SECTION 13")
    section_start = source.rfind("## ", 0, section_start)
    section_end = source.index("SECTION 14", section_start)
    section_end = source.rfind("## ", 0, section_end)
    operations = list(ROW.finditer(source[section_start:section_end]))

    matrix_start = source.index("### 15.2")
    matrix_end = source.index("### 15.3", matrix_start)
    matrix = {
        match.group(1): {role.strip() for role in match.group(2).split(",")}
        for match in PERMISSION.finditer(source[matrix_start:matrix_end])
    }
    errors: list[str] = []

    for match in operations:
        method, path, permission, roles = match.groups()
        allowed = {role.strip().split(" ")[0] for role in roles.split(",")}
        if permission not in matrix:
            errors.append(f"{method} {path}: undefined permission {permission}")
        elif not allowed.issubset(matrix[permission]):
            errors.append(
                f"{method} {path}: unauthorized role(s) {sorted(allowed - matrix[permission])}"
            )

    for path, path_item in openapi["paths"].items():
        for method, operation in path_item.items():
            if method not in METHODS:
                continue
            permission = operation.get("x-required-permission")
            roles = set(operation.get("x-allowed-roles", []))
            if not permission or permission not in matrix:
                errors.append(
                    f"OpenAPI {method.upper()} {path}: missing/unknown permission {permission}"
                )
            elif not roles.issubset(matrix[permission]):
                errors.append(
                    f"OpenAPI {method.upper()} {path}: unauthorized role(s) "
                    f"{sorted(roles - matrix[permission])}"
                )

    return errors, len(operations)


def main() -> int:
    source = MASTER.read_text(encoding="utf-8")
    openapi = yaml.safe_load(OPENAPI.read_text(encoding="utf-8"))
    errors, operation_count = validate_permissions(source, openapi)
    if errors:
        print("PERMISSION MATRIX: FAIL")
        print("\n".join(errors))
        return 1
    print(
        "PERMISSION MATRIX: PASS - "
        f"{operation_count} methods have defined permissions and explicitly authorized roles."
    )
    print("Scope: static mapping only; authentication, ownership and assigned-case enforcement need runtime tests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
