#!/usr/bin/env python3
"""Validate spec package parity and the canonical entity registry."""

from __future__ import annotations

import csv
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / "spec_package_v2_4_3"
REGISTRY = ROOT / "schema" / "entity_registry.yaml"
MASTER = ROOT / "MASTER_SPEC.md"
SRS = ROOT / "SRS_v1.0.1_PROPOSED.md"
OPENAPI = ROOT / "openapi.yaml"
TRACE = ROOT / "traceability" / "srs_api_traceability.csv"
METHOD_ROW = re.compile(
    r"^\|\s*(GET|POST|PATCH|PUT|DELETE)\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*(.*?)\s*\|$",
    re.MULTILINE,
)
SRS_ROW = re.compile(
    r"^\|\s*(GET|POST|PATCH|PUT|DELETE)\s*\|\s*`([^`]+)`\s*\|\s*[^|]+\|\s*[^|]+\|$",
    re.MULTILINE,
)


def section(path: Path, start: str, end: str) -> str:
    content = path.read_text(encoding="utf-8")
    first = content.index(start)
    return content[first : content.index(end, first)]


def main() -> int:
    errors: list[str] = []
    canonical_copies = {
        MASTER: PACKAGE / "MASTER_SPEC_PropAgent_AI_v2.4.3.md",
        SRS: PACKAGE / "SRS_v1.0.1_PROPOSED.md",
        TRACE: PACKAGE / "srs_api_traceability_v1.0.1.csv",
    }
    for canonical, package_copy in canonical_copies.items():
        if canonical.read_bytes() != package_copy.read_bytes():
            errors.append(f"Canonical baseline drift: {canonical.relative_to(ROOT)} differs from ZIP package copy")

    registry = yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))
    srs_entities = registry["canonical_entities"]["srs"]
    extensions = registry["canonical_entities"]["master_spec_extensions"]
    entities = srs_entities + extensions
    aliases = registry["aliases"]
    if len(srs_entities) != 23:
        errors.append(f"Expected 23 SRS entities, found {len(srs_entities)}")
    if len(extensions) != 22:
        errors.append(f"Expected 22 Master Spec extensions, found {len(extensions)}")
    if len(entities) != 45 or len(set(entities)) != 45:
        errors.append(f"Canonical registry must contain exactly 45 unique entities; found {len(entities)} entries / {len(set(entities))} unique")
    if any(target not in entities for target in aliases.values()):
        errors.append("Every alias must target a canonical entity")
    if set(aliases) & set(entities):
        errors.append("Alias names must not also be canonical entity names")

    master = section(MASTER, "## 🎯 SECTION 13", "## 🎯 SECTION 14")
    srs = section(SRS, "### 13.2 Endpoint catalogue", "### 13.3 Example: property search")
    master_routes = {(m.group(1).lower(), m.group(2)) for m in METHOD_ROW.finditer(master)}
    srs_routes = {(m.group(1).lower(), m.group(2)) for m in SRS_ROW.finditer(srs)}
    source_openapi = yaml.safe_load((PACKAGE / "openapi.yaml").read_text(encoding="utf-8"))
    openapi = yaml.safe_load(OPENAPI.read_text(encoding="utf-8"))
    source_operations = {
        (method, path)
        for path, item in source_openapi["paths"].items()
        for method in item
        if method in {"get", "post", "patch", "put", "delete"}
    }
    openapi_operations = {
        (method, path)
        for path, item in openapi["paths"].items()
        for method in item
        if method in {"get", "post", "patch", "put", "delete"}
    }
    if master_routes != srs_routes:
        errors.append(f"Master/SRS route mismatch: master={len(master_routes)}, SRS={len(srs_routes)}")
    if master_routes != source_operations:
        errors.append(f"Master/source OpenAPI route mismatch: master={len(master_routes)}, OpenAPI={len(source_operations)}")
    if source_operations != openapi_operations:
        errors.append(f"Working OpenAPI operation mismatch: source={len(source_operations)}, working={len(openapi_operations)}")

    for path, path_item in source_openapi["paths"].items():
        for method, source_operation in path_item.items():
            if method not in {"get", "post", "patch", "put", "delete"}:
                continue
            working_operation = openapi["paths"].get(path, {}).get(method, {})
            for key in ("operationId", "x-required-permission", "x-allowed-roles"):
                if working_operation.get(key) != source_operation.get(key):
                    errors.append(f"Working OpenAPI changed {key} for {method.upper()} {path}")
            if set(working_operation.get("responses", {})) != set(source_operation.get("responses", {})):
                errors.append(f"Working OpenAPI changed HTTP response codes for {method.upper()} {path}")
            request_schema = (
                working_operation.get("requestBody", {})
                .get("content", {})
                .get("application/json", {})
                .get("schema", {})
            )
            request_ref = request_schema.get("$ref", "")
            if request_ref.endswith("/GenericObject"):
                errors.append(f"Generic request schema remains for {method.upper()} {path}")
            if request_ref.startswith("#/components/schemas/"):
                schema_name = request_ref.rsplit("/", 1)[-1]
                if schema_name not in openapi["components"]["schemas"]:
                    errors.append(f"Missing request schema {schema_name} for {method.upper()} {path}")
            for response in working_operation.get("responses", {}).values():
                response_schema = (
                    response.get("content", {})
                    .get("application/json", {})
                    .get("schema", {})
                )
                if response_schema.get("$ref", "").endswith("/ApiObject"):
                    errors.append(f"Generic response schema remains for {method.upper()} {path}")
    if "GenericObject" in openapi["components"]["schemas"]:
        errors.append("GenericObject component remains in working OpenAPI")
    if "ApiObject" in openapi["components"]["schemas"]:
        errors.append("ApiObject component remains in working OpenAPI")
    with TRACE.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 77:
        errors.append(f"Expected 77 source traceability rows, found {len(rows)}")
    if any("runtime implementation/tests not executed" not in row["Verification status"] for row in rows):
        errors.append("A traceability row has an inaccurate verification status")

    if errors:
        print("SYNC CHECK: FAIL")
        print("\n".join(errors))
        return 1
    print(f"SYNC CHECK: PASS — 45 canonical entities (23 SRS + 22 extensions), {len(aliases)} aliases")
    print(f"{len(master_routes)} method/path operations and method-level permissions match; {len(rows)} traceability rows present.")
    print("Scope: static spec/contract consistency only; runtime API behavior is not tested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
