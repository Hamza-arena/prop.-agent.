# ADR-0030: Replace transitional generic API request contracts

- **Status:** Accepted for implementation under the user's full-authority instruction.
- **Baseline:** PropAgent Aligned Specification Package v2.4.3.
- **Context:** The package defines 110 method-level operations, but 43 request bodies point to the permissive `GenericObject` schema and 99 JSON responses point to the permissive `ApiObject` schema. The existing source copy remains preserved under `docs/spec_package_v2_4_3/`. The request/response fields are not fully enumerated in the source OpenAPI; the SRS describes their workflows, and the existing Python services/schemas provide some validated inputs.

## Options considered

1. Keep `GenericObject` and wait for a separately approved field-by-field API supplement. This avoids inferred fields but leaves the requested executable contracts incomplete.
2. Derive strict operation-specific request models from the endpoint purpose, SRS workflow, and existing service inputs; include only fields with a documented or code-backed purpose, reject unknown fields, and preserve route/permission/role metadata. **Recommended and selected** because v2.4.3 explicitly marks these generic schemas transitional and requires replacement before runtime contract tests.
3. Replace each placeholder with an empty model or a model whose fields are all optional. This would pass superficial schema checks while failing to validate useful requests.

## Decision and limits

- Use operation-ID keyed Pydantic v2 models with `extra="forbid"` and executable range/relationship validation.
- Keep the original package OpenAPI unchanged as the source artifact. Refine the working `docs/openapi.yaml` with the executable models; static sync compares operation inventory, permissions, roles, and source-SRS parity rather than requiring generated schemas to remain byte-identical to the package's transitional OpenAPI.
- For operations whose target is fully identified by the path or session, use an explicit empty-object contract rather than an unbounded object.
- Do not add fields solely to make a guessed implementation convenient. Fields inferred from existing business services are limited to their accepted inputs. Record future material API changes through the SRS change-control process.
- Define explicit response models for all 99 JSON response operations using the SRS entity attributes, existing service output schemas, and required privacy/limitations fields. The 10 successful DELETE operations remain bodyless; the task-events SSE route remains a stream rather than a JSON response.
- This ADR does not claim route handlers, authentication, ownership enforcement, or runtime API behavior are implemented.

## Consequences

- Client payloads become strict and bounded; previously accepted arbitrary JSON keys will be rejected by the executable contract.
- Decimal fields are used for PKR amounts and rate assumptions; handlers must avoid converting money to binary floats.
- Source-package checks retain the original document while validating that the working contract refinement preserves all method/path/permission/role declarations.

## Verification

- Every OpenAPI request-body operation maps to exactly one Pydantic model; commands carried entirely by path/session have no artificial JSON body.
- No request operation references `GenericObject` after refinement.
- Every JSON response operation maps to exactly one Pydantic model; no response operation references `ApiObject` after refinement.
- Contract tests exercise request/response mapping, boundaries, unknown-field rejection, hard-filter ranges, red-flag status, consent, exact-money parsing, and typed problem details.
- Runtime HTTP validation remains a later Phase 0 gate and is not implied by model-level tests.
