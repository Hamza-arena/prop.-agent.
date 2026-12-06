"""Executable validation tests for operation-specific v2.4.3 request schemas."""

from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from pydantic import ValidationError

from app.contracts import (
    REQUEST_MODEL_BY_OPERATION,
    RESPONSE_MODEL_BY_OPERATION,
    DocumentUploadInitRequest,
    IngestionTriggerRequest,
    PasswordResetConfirmRequest,
    PasswordResetStartRequest,
    ProfilePatchRequest,
    PropertyCompareRequest,
    RecommendationRequest,
    ReportCreateRequest,
    ScenarioCompareRequest,
)
from app.contracts.requests import (
    InvestmentCalculateRequest,
    PropertySearchFilters,
)
from app.contracts.responses import ProblemResponse, RiskFindingResponse

OPENAPI = (
    Path(__file__).resolve().parents[3]
    / "docs"
    / "openapi.yaml"
)


def test_property_compare_bounds_and_uuid_types() -> None:
    assert len(PropertyCompareRequest(property_ids=[uuid4(), uuid4()]).property_ids) == 2
    with pytest.raises(ValidationError):
        PropertyCompareRequest(property_ids=[uuid4()])


def test_profile_patch_rejects_unrecognized_fields() -> None:
    assert ProfilePatchRequest(buyer_investor_mode="investor").buyer_investor_mode == "investor"
    with pytest.raises(ValidationError):
        ProfilePatchRequest(is_admin=True)


def test_password_reset_contracts_enforce_email_and_token_bounds() -> None:
    assert PasswordResetStartRequest(email="person@example.com").email == "person@example.com"
    assert PasswordResetConfirmRequest(token="t" * 20, new_password="p" * 12)
    with pytest.raises(ValidationError):
        PasswordResetStartRequest(email="not-an-email")
    with pytest.raises(ValidationError):
        PasswordResetConfirmRequest(token="short", new_password="short")


def test_report_requires_at_least_one_source() -> None:
    with pytest.raises(ValidationError):
        ReportCreateRequest()
    assert ReportCreateRequest(property_ids=[uuid4()]).property_ids


def test_ingestion_contract_defaults_to_dry_run() -> None:
    request = IngestionTriggerRequest(source_ids=[uuid4()], reason="approved import")
    assert request.dry_run is True
    with pytest.raises(ValidationError):
        IngestionTriggerRequest(source_ids=[], reason="ok")


def test_scenario_comparison_bounds() -> None:
    assert len(ScenarioCompareRequest(scenario_ids=[uuid4(), uuid4()]).scenario_ids) == 2
    with pytest.raises(ValidationError):
        ScenarioCompareRequest(scenario_ids=[uuid4()])


def test_recommendation_uses_decimal_budget_and_typed_filters() -> None:
    request = RecommendationRequest(
        candidate_property_ids=[uuid4()],
        criteria={"purpose": "sale", "budget_max_pkr": "25000000.00", "area_ids": [str(uuid4())]},
    )
    assert request.criteria.budget_max_pkr == 25_000_000
    assert request.criteria.budget_max_pkr.as_tuple().exponent == -2
    with pytest.raises(ValidationError):
        RecommendationRequest(candidate_property_ids=[], criteria={"purpose": "sale"})


def test_document_upload_requires_explicit_consent() -> None:
    payload = {
        "file_name": "property.pdf",
        "content_type": "application/pdf",
        "size_bytes": 1,
        "purpose": "property_information_review",
        "consent": True,
        "consent_notice_version": "2026-01",
    }
    assert DocumentUploadInitRequest(**payload).consent is True
    with pytest.raises(ValidationError):
        DocumentUploadInitRequest(**(payload | {"consent": False}))


def test_executable_models_cover_the_named_openapi_request_schemas() -> None:
    openapi = yaml.safe_load(OPENAPI.read_text(encoding="utf-8"))
    schemas = openapi["components"]["schemas"]
    seen_operations: set[str] = set()
    for path, path_item in openapi["paths"].items():
        for method, operation in path_item.items():
            if method not in {"get", "post", "patch", "put", "delete"}:
                continue
            operation_id = operation["operationId"]
            body = operation.get("requestBody")
            if body is None:
                continue
            seen_operations.add(operation_id)
            model = REQUEST_MODEL_BY_OPERATION[operation_id]
            request_schema = body["content"]["application/json"]["schema"]
            assert request_schema["$ref"] == f"#/components/schemas/{model.__name__}", path
            assert model.__name__ in schemas
            assert set(model.model_fields) == set(schemas[model.__name__].get("properties", {}))
            required = {field for field, spec in model.model_fields.items() if spec.is_required()}
            assert required == set(schemas[model.__name__].get("required", []))
    assert seen_operations == set(REQUEST_MODEL_BY_OPERATION)
    assert len(seen_operations) == 48
    assert len(set(REQUEST_MODEL_BY_OPERATION.values())) == 45
    assert "GenericObject" not in schemas


def test_money_requests_are_strict_and_exact() -> None:
    request = InvestmentCalculateRequest(purchase_price_pkr="85000000.25")
    assert request.purchase_price_pkr.as_tuple().exponent == -2
    with pytest.raises(ValidationError):
        InvestmentCalculateRequest(purchase_price_pkr=0)


def test_hard_search_filter_ranges_are_validated_before_ranking() -> None:
    PropertySearchFilters(price_min_pkr="1000000", price_max_pkr="2000000")
    with pytest.raises(ValidationError):
        PropertySearchFilters(price_min_pkr="2000000", price_max_pkr="1000000")


def test_executable_models_cover_every_generic_openapi_response() -> None:
    openapi = yaml.safe_load(OPENAPI.read_text(encoding="utf-8"))
    schemas = openapi["components"]["schemas"]
    seen_operations: set[str] = set()
    for path, path_item in openapi["paths"].items():
        for method, operation in path_item.items():
            if method not in {"get", "post", "patch", "put", "delete"}:
                continue
            operation_id = operation["operationId"]
            response_model = RESPONSE_MODEL_BY_OPERATION.get(operation_id)
            if response_model is None:
                continue
            seen_operations.add(operation_id)
            response_refs = [
                response["content"]["application/json"]["schema"]["$ref"]
                for response in operation["responses"].values()
                if response.get("content", {})
                .get("application/json", {})
                .get("schema", {})
                .get("$ref")
            ]
            assert f"#/components/schemas/{response_model.__name__}" in response_refs, path
            assert set(response_model.model_fields) == set(
                schemas[response_model.__name__].get("properties", {})
            )
    assert seen_operations == set(RESPONSE_MODEL_BY_OPERATION)
    assert len(seen_operations) == 99
    assert len(set(RESPONSE_MODEL_BY_OPERATION.values())) == 69
    assert "ApiObject" not in schemas


def test_response_contracts_preserve_safety_and_problem_details() -> None:
    finding = RiskFindingResponse(
        id=uuid4(),
        finding_type="missing_field",
        severity="medium",
        score="0.25",
        explanation="A field is absent from the submitted document.",
        status="needs_review",
        created_at="2026-01-01T00:00:00Z",
    )
    assert finding.score.as_tuple().exponent == -2
    assert finding.status == "needs_review"

    with pytest.raises(ValidationError):
        RiskFindingResponse(
            id=uuid4(),
            finding_type="missing_field",
            severity="medium",
            score="1.5",
            explanation="Out of range.",
            status="fraud",
            created_at="2026-01-01T00:00:00Z",
        )

    assert ProblemResponse(
        title="Validation failed",
        status=422,
        code="invalid_request",
        trace_id="trace",
        field_errors=[{"field": "email", "code": "invalid", "message": "Invalid value"}],
    )


def test_openapi_has_no_dangling_or_transitional_schema_references() -> None:
    openapi = yaml.safe_load(OPENAPI.read_text(encoding="utf-8"))
    schemas = openapi["components"]["schemas"]
    assert not {"GenericObject", "ApiObject"} & set(schemas)
    assert set(ProblemResponse.model_fields) == set(schemas["Problem"].get("properties", {}))

    def collect_refs(value: object) -> list[str]:
        if isinstance(value, dict):
            found = [value["$ref"]] if isinstance(value.get("$ref"), str) else []
            return found + [ref for nested in value.values() for ref in collect_refs(nested)]
        if isinstance(value, list):
            return [ref for nested in value for ref in collect_refs(nested)]
        return []

    references = collect_refs(openapi)
    for reference in references:
        if reference.startswith("#/components/schemas/"):
            target = reference.rsplit("/", 1)[-1]
            assert target in schemas, reference


def test_session_auth_uses_cookies_and_csrf_for_mutations() -> None:
    openapi = yaml.safe_load(OPENAPI.read_text(encoding="utf-8"))
    schemes = openapi["components"]["securitySchemes"]
    assert set(schemes) == {"SessionCookie", "CsrfToken"}
    assert schemes["SessionCookie"]["in"] == "cookie"
    assert schemes["CsrfToken"]["name"] == "X-CSRF-Token"

    operations = {
        operation["operationId"]: (method, operation)
        for path_item in openapi["paths"].values()
        for method, operation in path_item.items()
        if method in {"get", "post", "patch", "put", "delete"}
    }
    for operation_id, (method, operation) in operations.items():
        if method in {"post", "patch", "put", "delete"}:
            assert any("CsrfToken" in requirement for requirement in operation["security"]), operation_id
    for operation_id in (
        "post_auth_logout",
        "post_auth_refresh",
        "post_chat_conversations_by_id_refresh_context",
        "post_risk_listing_by_id",
    ):
        assert "requestBody" not in operations[operation_id][1]
    assert "access_token" not in openapi["components"]["schemas"]["AuthSessionResponse"]["properties"]
