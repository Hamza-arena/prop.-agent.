# ADR-0028: Backend architecture baseline

- **Status:** Accepted for implementation by the user’s explicit instruction to use package v2.4.3 as the updated baseline and grant full authority.
- **Context:** The workspace `AGENTS.md` has a Flask default. The user-selected `PropAgent_Aligned_Spec_Package_v2.4.3.zip` specifies a modular FastAPI monolith and separately deployable workers. Existing code contains both Flask and FastAPI dependencies and DB support.
- **Options considered:** (1) Keep Flask and translate the v2.4.3 contracts; (2) align the backend with the v2.4.3 FastAPI modular monolith; (3) keep two parallel web applications during transition.
- **Decision:** Option 2. Preserve existing behavior with characterization tests and migrate incrementally. Do not delete the current Flask surface until parity and acceptance are demonstrated.
- **Consequences:** New executable API contracts target FastAPI/Pydantic v2 as specified by the selected baseline. Existing user changes and existing data must be preserved. This decision does not imply product-owner, data-owner, or privacy/security approval of unresolved SRS assumptions.
- **Review gate:** Revisit if an authorized project owner changes the selected specification baseline or if characterization exposes an unacceptable migration risk.
