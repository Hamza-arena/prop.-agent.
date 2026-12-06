"""Generate typed working OpenAPI contracts from Pydantic and the v2.4.3 route baseline."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from textwrap import indent

import yaml  # type: ignore[import-untyped]
from pydantic import BaseModel

from app.contracts.requests import REQUEST_MODEL_BY_OPERATION
from app.contracts.responses import RESPONSE_MODEL_BY_OPERATION, ProblemResponse

ROOT = Path(__file__).resolve().parents[2]
SOURCE_OPENAPI = ROOT / "docs" / "spec_package_v2_4_3" / "openapi.yaml"
WORKING_OPENAPI = ROOT / "docs" / "openapi.yaml"
HTTP_METHODS = {"get", "post", "patch", "put", "delete"}
MUTATING_METHODS = {"post", "patch", "put", "delete"}
NO_BODY_OPERATION_IDS = {
    "post_auth_logout",
    "post_auth_refresh",
    "post_chat_conversations_by_id_refresh_context",
    "post_risk_listing_by_id",
}
REFERENCE_PATTERN = re.compile(r"(\$ref: '#/components/schemas/)[A-Za-z0-9_]+(')")
API_OBJECT_REFERENCE = re.compile(r"(\$ref: '#/components/schemas/)ApiObject(')")


def _security_requirements(method: str, operation: dict[str, object]) -> list[dict[str, list[object]]] | None:
    """Select cookie auth and CSRF requirements from route access metadata."""
    roles = operation.get("x-allowed-roles", [])
    allowed_roles = set(roles) if isinstance(roles, list) else set()
    is_public = bool({"guest", "public"} & allowed_roles)
    secured = bool(operation.get("security"))
    is_mutating = method in MUTATING_METHODS

    if operation.get("operationId") == "post_auth_refresh":
        return [{"SessionCookie": [], "CsrfToken": []}]
    if secured:
        authenticated: dict[str, list[object]] = {
            "SessionCookie": [],
            **({"CsrfToken": []} if is_mutating else {}),
        }
        if is_public:
            return ([{"CsrfToken": []}, authenticated] if is_mutating else [{}, authenticated])
        return [authenticated]
    if is_mutating:
        return [{"CsrfToken": []}]
    return []


def _render_security(requirements: list[dict[str, list[object]]]) -> str:
    lines = ["      security:"]
    for requirement in requirements:
        if not requirement:
            lines.append("      - {}")
            continue
        first = True
        for scheme in sorted(requirement):
            prefix = "      - " if first else "        "
            lines.append(f"{prefix}{scheme}: []")
            first = False
    return "\n".join(lines) + "\n"


def _replace_operation_security(
    block: str,
    requirements: list[dict[str, list[object]]],
) -> str:
    marker = "      security:"
    start = block.find(marker)
    replacement = _render_security(requirements)
    if start >= 0:
        boundary = re.search(
            r"^(?:      (?!-)[A-Za-z][A-Za-z0-9_-]*:|    (?:get|post|patch|put|delete):|  /)",
            block[start + len(marker) :],
            flags=re.MULTILINE,
        )
        end = start + len(marker) + boundary.start() if boundary else len(block)
        return block[:start] + replacement + block[end:]

    boundary = re.search(
        r"^(?:      requestBody:|    (?:get|post|patch|put|delete):|  /)",
        block,
        flags=re.MULTILINE,
    )
    insert_at = boundary.start() if boundary else len(block)
    return block[:insert_at] + replacement + block[insert_at:]


def _remove_request_body(block: str, operation_id: str) -> str:
    start = block.find("      requestBody:")
    if start < 0:
        raise ValueError(f"{operation_id} has no requestBody to remove")
    tail = block[start:]
    boundary = re.search(r"^(?:  /|    (?:get|post|patch|put|delete):)", tail, flags=re.MULTILINE)
    end = start + boundary.start() if boundary else len(block)
    return block[:start] + block[end:]


def render_openapi() -> str:
    """Refine schemas while retaining source paths, RBAC, and HTTP status behavior."""
    source = SOURCE_OPENAPI.read_text(encoding="utf-8")
    openapi = yaml.safe_load(source)
    session_security_schemes = {
        "SessionCookie": {
            "type": "apiKey",
            "in": "cookie",
            "name": "propagent_session",
            "description": "Opaque server-side session; HttpOnly, Secure in production, SameSite=Lax.",
        },
        "CsrfToken": {
            "type": "apiKey",
            "in": "header",
            "name": "X-CSRF-Token",
            "description": "Required on state-changing requests using browser sessions.",
        },
    }
    openapi["components"]["securitySchemes"] = session_security_schemes
    for path_item in openapi["paths"].values():
        for method, operation in path_item.items():
            if method not in HTTP_METHODS:
                continue
            if operation.get("operationId") in NO_BODY_OPERATION_IDS:
                operation.pop("requestBody", None)
            requirements = _security_requirements(method, operation)
            if requirements is not None:
                operation["security"] = requirements
    operations = [
        operation["operationId"]
        for path_item in openapi["paths"].values()
        for method, operation in path_item.items()
        if method in HTTP_METHODS and "requestBody" in operation
    ]
    if set(operations) != set(REQUEST_MODEL_BY_OPERATION):
        raise ValueError(
            "request model registry mismatch: "
            f"unmapped={sorted(set(operations) - set(REQUEST_MODEL_BY_OPERATION))}; "
            f"not_in_openapi={sorted(set(REQUEST_MODEL_BY_OPERATION) - set(operations))}"
        )
    response_operations = {
        operation["operationId"]
        for path_item in openapi["paths"].values()
        for method, operation in path_item.items()
        if method in HTTP_METHODS
        and any(
            response.get("content", {})
            .get("application/json", {})
            .get("schema", {})
            .get("$ref", "")
            .endswith("/ApiObject")
            for response in operation.get("responses", {}).values()
        )
    }
    if response_operations != set(RESPONSE_MODEL_BY_OPERATION):
        raise ValueError(
            "response model registry mismatch: "
            f"unmapped={sorted(response_operations - set(RESPONSE_MODEL_BY_OPERATION))}; "
            f"not_in_openapi={sorted(set(RESPONSE_MODEL_BY_OPERATION) - response_operations)}"
        )

    parts = re.split(r"(?=^      operationId: )", source, flags=re.MULTILINE)
    for index, block in enumerate(parts):
        match = re.search(r"^      operationId: ([A-Za-z0-9_]+)$", block, flags=re.MULTILINE)
        if match is None:
            continue
        operation_id = match.group(1)
        operation = next(
            operation
            for path_item in openapi["paths"].values()
            for method, operation in path_item.items()
            if method in HTTP_METHODS and operation.get("operationId") == operation_id
        )
        security = operation.get("security", [])
        if isinstance(security, list):
            block = _replace_operation_security(block, security)
        if operation_id in REQUEST_MODEL_BY_OPERATION:
            request_body_at = block.find("      requestBody:")
            if request_body_at < 0:
                raise ValueError(f"{operation_id} has no requestBody block")
            prefix, body = block[:request_body_at], block[request_body_at:]
            model_name = REQUEST_MODEL_BY_OPERATION[operation_id].__name__
            body, replacements = REFERENCE_PATTERN.subn(
                rf"\g<1>{model_name}\g<2>", body, count=1
            )
            if replacements != 1:
                raise ValueError(f"{operation_id} requestBody did not contain one schema reference")
            block = prefix + body
        elif operation_id in NO_BODY_OPERATION_IDS:
            block = _remove_request_body(block, operation_id)
        if operation_id in RESPONSE_MODEL_BY_OPERATION:
            response_start = block.find("      responses:")
            if response_start < 0:
                raise ValueError(f"{operation_id} has no bounded response block")
            response_ends = [
                position
                for marker in ("      security:", "      requestBody:")
                if (position := block.find(marker, response_start + 1)) >= 0
            ]
            response_end = min(response_ends, default=len(block))
            prefix = block[:response_start]
            responses = block[response_start:response_end]
            suffix = block[response_end:]
            model_name = RESPONSE_MODEL_BY_OPERATION[operation_id].__name__
            responses, replacements = API_OBJECT_REFERENCE.subn(
                rf"\g<1>{model_name}\g<2>", responses, count=1
            )
            if replacements != 1:
                raise ValueError(f"{operation_id} did not contain one transitional response reference")
            block = prefix + responses + suffix
        parts[index] = block

    schemas = openapi["components"]["schemas"]
    schemas.pop("GenericObject", None)
    schemas.pop("ApiObject", None)
    all_models: set[type[BaseModel]] = set(REQUEST_MODEL_BY_OPERATION.values())
    all_models.update(RESPONSE_MODEL_BY_OPERATION.values())
    all_models.add(ProblemResponse)
    for model in sorted(all_models, key=lambda item: item.__name__):
        schema = model.model_json_schema(ref_template="#/components/schemas/{model}")
        for name, definition in schema.pop("$defs", {}).items():
            schemas[name] = definition
        schema_name = "Problem" if model is ProblemResponse else model.__name__
        schemas[schema_name] = schema

    updated = "".join(parts)
    schemes_start = updated.index("  securitySchemes:\n")
    component_schemas_start = updated.index("  schemas:\n", schemes_start)
    updated = (
        updated[:schemes_start]
        + "  securitySchemes:\n"
        + indent(yaml.safe_dump(session_security_schemes, sort_keys=False), "    ")
        + updated[component_schemas_start:]
    )
    component_start = updated.index("  schemas:\n")
    return updated[:component_start] + "  schemas:\n" + indent(
        yaml.safe_dump(schemas, sort_keys=False, allow_unicode=True, width=100), "    "
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write the generated OpenAPI file")
    args = parser.parse_args()
    generated = render_openapi()
    if args.write:
        WORKING_OPENAPI.write_text(generated, encoding="utf-8")
        print(f"Wrote {WORKING_OPENAPI.relative_to(ROOT)}")
        return 0
    if WORKING_OPENAPI.read_text(encoding="utf-8") != generated:
        print("Working OpenAPI is stale; run scripts/export_api_contracts.py --write")
        return 1
    print("Pydantic request/response contracts match the working OpenAPI.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
