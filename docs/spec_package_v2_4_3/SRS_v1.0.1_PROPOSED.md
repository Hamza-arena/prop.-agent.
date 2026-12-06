<!-- Proposed controlled technical reconciliation of source SRS v1.0; original DOCX remains the approval baseline until v1.0.1 is signed. -->
<!-- Source document version: 1.0 | Proposed revision: 1.0.1 | Prepared on: 06 December 2026 | Status: proposed; stakeholder approval pending -->

PROPAGENT AI
SOFTWARE REQUIREMENTS
SPECIFICATION
& SYSTEM ARCHITECTURE
AI-Powered Real Estate Intelligence Platform
SEARCH  •  ANALYZE  •  EVALUATE  •  COMPARE  •  DECIDE

![Embedded figure from source document](SRS_v1_assets/figure_01.png)

*High-level logical architecture*

## Document Control


| Document control | Value |
| --- | --- |
| Document version | 1.0.1 (proposed; source baseline v1.0) |
| Status | Proposed technical reconciliation revision; pending stakeholder approval |
| Prepared on | 06 December 2026 |
| Initial geographic focus | Lahore, Pakistan (pilot); designed for expansion to other Pakistani cities |
| Primary audience | Property buyers and property investors |
| Product experience | Integrated website + conversational AI assistant + multi-agent intelligence |
| Approval | Pending stakeholder review |

> This document is an implementation-oriented baseline. Items marked as assumptions or open decisions must be confirmed before production launch. Numerical targets are proposed acceptance targets, not measured results.
## Proposed Revision History

| Revision | Status | Change | Approval |
|---|---|---|---|
| 1.0 | Original draft baseline | Source requirements, user journeys, APIs and architecture from the uploaded DOCX | Pending |
| 1.0.1 | Proposed, not approved | Expanded API catalogue and reconciled method semantics, owner scopes, task events, valuation snapshots, document findings, report generation, ingestion roles, agent traces and model-version identity | Pending product, technical, data and security owners |

**Change-control rule:** This proposed Markdown revision does not silently replace the original DOCX. Until required owners approve v1.0.1, uploaded SRS v1.0 remains the formal source baseline.

## Document Contents

- 1. Executive Summary
- 2. Product Vision, Goals and Success Measures
- 3. Scope and Boundaries
- 4. Assumptions, Constraints and Open Decisions
- 5. User Roles and Access Control
- 6. Functional Requirements
- 7. Use Case Catalogue
- 8. User Journeys and Interaction Flows
- 9. Product Navigation and Screen Requirements
- 10. System Architecture
- 11. Runtime Workflows
- 12. Data Architecture and ERD
- 13. API Specifications
- 14. AI Orchestration and Agent Contracts
- 15. Machine Learning and Retrieval Pipelines
- 16. Data Strategy and Governance
- 17. Non-Functional Requirements
- 18. Security, Privacy and Responsible AI
- 19. Acceptance Criteria
- 20. Testing and Validation Plan
- 21. Deployment, Operations and Observability
- 22. Risks and Mitigations
- 23. Implementation Roadmap
- 24. Glossary and References
> Navigation note: use Word Navigation Pane and heading styles to jump between sections. Tables use repeating header rows where supported.
## 1. Executive Summary

PropAgent AI is an AI-powered real estate intelligence platform for Pakistan. It combines a conventional property discovery website with a context-aware conversational assistant and a task-based multi-agent system. The platform is designed for both property buyers and investors.
The product does more than display listings. It helps users discover relevant properties, compare options, estimate market value, model rental yield and cash flow, inspect available property information for risk indicators, and produce evidence-backed research reports. Website browsing and AI chat share the same property, user, search and research context.
### 1.1 Product definition

PropAgent AI is a decision-support and research platform. It is not a property transaction marketplace, a legal title-verification service, a guaranteed investment adviser, or a substitute for an independent valuation or legal review.
### 1.2 Product pillars


| Pillar | What it provides | Primary user value |
| --- | --- | --- |
| Integrated real estate web app | Homepage, property search, filters, maps, property details, comparisons, dashboard and watchlists. | Efficient browsing and control over research. |
| Conversational AI assistant | Natural-language search, follow-up questions, contextual property Q&A, saved conversations and report actions. | Users express goals in ordinary language rather than learning complex filters. |
| Multi-agent intelligence | Orchestrated search, valuation, investment, risk and recommendation agents with evidence checks. | Specialized analysis rather than a generic chatbot answer. |

### 1.3 Core product principles

- Evidence before assertion: factual outputs should point to a listing, data source, model result or calculation.
- Task-based autonomy: the Orchestrator invokes only the agents needed for the request.
- Human control: users review assumptions, uploaded documents and recommendations; no autonomous purchase or financial transaction is permitted.
- Uncertainty disclosure: valuation estimates and market indicators show limitations, freshness and confidence or uncertainty.
- One shared context: chat and browsing use the same property IDs, saved items, reports and user preferences.
- Pakistan-first, city-expandable: the first pilot focuses on Lahore while the data model supports additional cities.
## 2. Product Vision, Goals and Success Measures

### 2.1 Vision

Make property research in Pakistan more accessible, structured and evidence-driven by combining property discovery, explainable analytics and conversational AI in one trusted workspace.
### 2.2 Product goals


| Goal ID | Goal | Measurement approach |
| --- | --- | --- |
| G-01 | Reduce effort required to find properties matching a buyer or investor brief. | Search task completion, time-to-shortlist, filter usage and user testing. |
| G-02 | Make property valuation estimates more transparent and testable. | MAE / MdAPE, calibration of prediction intervals, coverage by area and property type. |
| G-03 | Help investors understand rental and cash-flow assumptions. | Calculation correctness tests and user comprehension testing. |
| G-04 | Provide traceable research through agent outputs and source references. | Evidence-support audit and source coverage. |
| G-05 | Retain user context across browsing and AI conversations. | Contextual task completion and successful property hand-off tests. |
| G-06 | Enable future expansion to additional cities without redesigning core data structures. | City onboarding checklist and schema compatibility tests. |

### 2.3 Proposed product KPIs


| KPI | Proposed target | Definition / guardrail |
| --- | --- | --- |
| Search relevance | nDCG@5 >= 0.80 on a curated evaluation set | Evaluate against human-labelled relevance; do not infer from click-through alone. |
| Task completion | >= 85% on defined supported tasks | Successful completion without material factual error in test scenarios. |
| Evidence support | >= 95% of audited factual claims supported | Claims must map to a valid source, record, model output or deterministic calculation. |
| Valuation improvement | 10-15% MAE improvement versus a simple baseline, if data supports it | Compare on the same temporal holdout; target is aspirational and may be revised. |
| API performance | p95 <= 800 ms for ordinary cached/listing reads | Does not include long-running AI or model workloads. |
| AI response latency | Show initial progress within 2 seconds; typical research response target <= 20 seconds | Long-running tasks must stream progress and expose completion/failure state. |
| Data freshness | Show source timestamp on every listing; target ingestion freshness set per source | No blanket freshness promise until source SLAs are agreed. |

> All KPIs are proposed targets for testing and product tuning. Baselines must be established using real, permissioned pilot data before they are treated as launch commitments.
## 3. Scope and Boundaries

### 3.1 Included in the product baseline


| Area | Included capabilities |
| --- | --- |
| Core website | Homepage, responsive navigation, authentication, profile and preferences, property search, advanced filters, map view, property detail pages. |
| Discovery and comparison | Search by city/area/keyword, saved search, side-by-side comparison, shortlist, favourites and search history. |
| AI experience | Conversational assistant, intent extraction, clarifying questions, context retention, research history, contextual Ask AI actions and structured result cards. |
| Valuation Lab | ML-generated estimated price and range, price-per-unit, comparable listings, model version, uncertainty and limitations. |
| Investment Simulator | Gross/net rental yield, annual rent, expense assumptions, monthly cash flow, ROI scenarios and holding-period assumptions. |
| Risk Intelligence | Duplicate/anomalous listing indicators, missing/inconsistent document fields, OCR extraction and explainable potential red flags. |
| Multi-agent system | Orchestrator plus Search, Valuation, Investment, Risk and Recommendation agents; task status, logs and verification. |
| Research workspace | Reports, saved research, watchlists, dashboards, notifications and price-change alerts where reliable data exists. |
| Administration | User/content administration, source management, listing moderation, data-quality review, model/version monitoring and audit logs. |

### 3.2 Explicitly out of initial scope

- Online property purchase, sale, booking, escrow, payment collection or transaction settlement.
- Guaranteed future property appreciation, guaranteed rental income or personalized regulated investment advice.
- Automated legal opinion, ownership certification, title authentication or definitive fraud verdict.
- Unrestricted public scraping or use of datasets without permission, licensing review or an acceptable lawful basis.
- Fully autonomous actions that contact sellers, negotiate, publish listings or make financial commitments on a user’s behalf.
- Nationwide coverage on day one. Additional cities are phased after data quality and operational readiness are demonstrated.
### 3.3 MVP boundary

The first pilot should be Lahore-focused and support a curated set of property types and areas with sufficient listing data. The platform architecture will be city-agnostic, but valuation availability must be explicitly limited to areas and segments with adequate training and evaluation coverage.
## 4. Assumptions, Constraints and Open Decisions


| ID | Assumption / decision to confirm | Current baseline |
| --- | --- | --- |
| A-01 | Pilot geography | Lahore, Pakistan. Architecture supports city expansion. |
| A-02 | Primary users | Both buyers and investors; a registered user may use both modes. |
| A-03 | Property supply | Listings come from authorized partners, user submissions, licensed/public datasets where permitted, or controlled manual curation. |
| A-04 | Listing truth | A listing is not automatically proof of availability, legal status, ownership or final transaction price. |
| A-05 | Language | Initial interface can support English; Roman Urdu / Urdu support is a product decision to validate before implementation. |
| A-06 | Currency and units | PKR as default currency; support marla, kanal, square feet and square yards with normalized area conversions and source-unit retention. |
| A-07 | LLM provider | Provider remains configurable behind an abstraction layer; select after cost, privacy, reliability and tool-calling evaluation. |
| A-08 | Maps | Map provider and terms to be selected; store normalized coordinates and avoid dependence on a single vendor-specific ID. |
| A-09 | Authentication | Email/password or OTP-based authentication; final method and verification policy are open decisions. |
| A-10 | Document retention | Retention duration, consent wording and deletion policy require a privacy/legal review before production. |
| A-11 | Valuation ground truth | Actual transaction prices may be limited; asking prices must not be treated as equivalent to achieved sale prices. |
| A-12 | Notifications | In-app notifications are baseline; email/SMS/WhatsApp providers and costs require separate approval. |
| A-13 | Operational ownership | A named data administrator and model owner must be assigned before a live data pilot. |
| A-14 | Regulatory review | Applicable Pakistan data protection, consumer, property advertising and platform obligations require qualified legal review. |

### 4.1 Constraints

- Data availability and licensing may constrain geographic coverage and model accuracy.
- LLM output can be incorrect; production responses require structured tool results, validation and visible evidence.
- Agent workflows increase latency and cost; use bounded tool calls, timeouts, caching and task-specific agent routing.
- Valuation performance may vary significantly by city, society, property type, data volume and data freshness.
## 5. User Roles and Access Control

Access control uses role-based permissions combined with resource ownership checks. A user may be a buyer, investor or both; these are product personas/preferences rather than mutually exclusive security roles.

| Role | Typical capabilities | Restrictions |
| --- | --- | --- |
| Visitor | View public homepage, public listings and public informational pages. | Cannot access private reports, saved items, chat history or private documents. |
| Registered User | Search, save properties, create watchlists, compare, use AI assistant, run valuation/investment analysis, upload documents for permitted analysis, manage profile. | Can access only their own private conversations, reports, uploaded files and saved data. |
| Data Curator / Listing Moderator | Review listing quality, normalize data, resolve duplicates, manage source metadata and mark listing status. | Cannot access user private files or conversations unless explicitly authorized for support and audited. |
| Administrator | Manage users, roles, data-source configuration, system settings, moderation and operational dashboards. | Privileged actions require MFA, audit logging and least-privilege access. |
| Model / AI Operator | Register model versions, review evaluation runs, monitor agent quality, configure approved prompts/tools and roll back models. | No default access to raw personal documents or user secrets; use pseudonymized evaluation data. |
| System Service Account | Execute scheduled ingestion, model serving, notifications and agent tasks. | Non-human identity, scoped credentials, no interactive login, rotated secrets. |

### 5.1 Authorization principles

- Deny by default; grant only required permissions.
- Enforce ownership checks for conversations, reports, watchlists, documents and uploaded files.
- Separate administrator, data curation and model operations permissions.
- Use signed, short-lived access to private files; never expose storage credentials to the browser.
- Record privileged actions and sensitive-data access in an immutable or tamper-evident audit trail.
## 6. Functional Requirements

Priority values: Must = required for the planned pilot; Should = high-value and expected after the core workflow is stable; Could = desirable enhancement. Requirements use unique IDs for traceability to tests.

| Requirement ID | Requirement statement | Priority |
| --- | --- | --- |
| FR-AUTH-01 | The system shall allow users to register, sign in, sign out and recover access using the approved authentication method. | Must |
| FR-AUTH-02 | The system shall enforce role-based permissions and resource-level ownership checks on all private resources. | Must |
| FR-AUTH-03 | Users shall be able to manage profile, preferred city, currency, area units and buyer/investor preferences. | Should |
| FR-WEB-01 | The homepage shall explain the platform and provide entry points to property browsing and AI research. | Must |
| FR-WEB-02 | The system shall render responsive layouts for desktop, tablet and mobile browsers. | Must |
| FR-SRCH-01 | Users shall search properties by keyword, city, area/society, location and property attributes. | Must |
| FR-SRCH-02 | Users shall filter by purpose, property type, price range, size, bedrooms, bathrooms and listing status where available. | Must |
| FR-SRCH-03 | The system shall support sorting by relevance, price, size and freshness, with sort semantics disclosed. | Must |
| FR-SRCH-04 | The system shall provide map-based property exploration using validated coordinates and location permissions/consent where relevant. | Should |
| FR-SRCH-05 | The system shall show source, last-updated timestamp and availability status on each listing. | Must |
| FR-PROP-01 | Property detail pages shall show price, location, area, type, specifications, images, description, source and data freshness. | Must |
| FR-PROP-02 | Users shall save, unsave and compare multiple properties. | Must |
| FR-PROP-03 | The system shall flag duplicate or potentially stale listings rather than silently merging uncertain records. | Should |
| FR-CHAT-01 | Users shall submit natural-language requests through a conversational assistant. | Must |
| FR-CHAT-02 | The assistant shall extract supported intent and entities such as city, budget, property type, size and purchase/rental purpose. | Must |
| FR-CHAT-03 | The assistant shall ask concise clarifying questions when required information is missing or ambiguous. | Must |
| FR-CHAT-04 | The assistant shall maintain conversation context and link referenced properties using stable property/listing identifiers. | Must |
| FR-CHAT-05 | The assistant shall show task progress and handle running, completed, partial, failed and cancelled states. | Must |
| FR-CHAT-06 | The assistant shall render structured property cards, comparisons, calculations, citations and report actions. | Must |
| FR-CHAT-07 | Users shall view, rename and delete conversations subject to the approved retention policy. | Should |
| FR-CHAT-08 | Users shall invoke contextual Ask AI actions from property cards and detail pages. | Must |
| FR-VAL-01 | The system shall generate estimated property value only for supported segments with adequate model coverage. | Must |
| FR-VAL-02 | Valuation output shall include estimate, range/uncertainty, model version, evaluation context and key limitations. | Must |
| FR-VAL-03 | The system shall show comparable records and explain key drivers where data and model explainability permit. | Should |
| FR-INV-01 | The investment simulator shall calculate gross rental yield using user-editable rent and purchase-price assumptions. | Must |
| FR-INV-02 | The simulator shall calculate net yield, annual net income and cash flow using explicit expense and vacancy assumptions. | Must |
| FR-INV-03 | The simulator shall show scenario assumptions and distinguish user-entered values from sourced values. | Must |
| FR-INV-04 | The system shall support scenario comparison across selected properties or assumption sets. | Should |
| FR-RISK-01 | The system shall flag duplicate listings and unusual price/attribute patterns using explainable indicators. | Should |
| FR-RISK-02 | Users shall upload supported documents through secure private storage for OCR extraction. | Should |
| FR-RISK-03 | The system shall show extracted fields, confidence/quality indicators and missing/inconsistent information for user review. | Should |
| FR-RISK-04 | The system shall not represent OCR or heuristic checks as definitive ownership, authenticity or legal verification. | Must |
| FR-REC-01 | The Recommendation Agent shall rank candidate properties against user criteria and explain material ranking factors. | Must |
| FR-REP-01 | Users shall save and reopen structured research reports. | Should |
| FR-REP-02 | Reports shall include generation date, input assumptions, source references, model versions and caveats. | Must |
| FR-WL-01 | Users shall create watchlists and save properties or searches. | Should |
| FR-WL-02 | The system shall create price-change notifications only when a comparable listing update is observed and source history supports it. | Could |
| FR-DATA-01 | Administrators shall manage source metadata, ingestion status and data quality issues. | Must |
| FR-DATA-02 | The system shall retain provenance and timestamps for imported and transformed listing data. | Must |
| FR-OPS-01 | The system shall log agent execution states, errors, model versions and trace identifiers without logging secrets. | Must |
| FR-OPS-02 | Administrators shall monitor ingestion jobs, API health, model versions and AI task failures. | Should |

## 7. Use Case Catalogue


| Use case | Name | Actor | Main flow | Exception / alternate flow |
| --- | --- | --- | --- | --- |
| UC-01 | Search properties using filters | Visitor / Registered User | User opens Explore, enters city/area and applies budget, type and size filters. System validates filters, queries active listings, applies requested sort and returns cards with source and freshness. | No matching records: show nearby/relaxed filter suggestions without silently changing criteria. |
| UC-02 | Search through AI chat | Registered User | User describes a property brief. AI extracts intent/entities, asks for missing essentials, Orchestrator calls Search Agent, results are ranked and displayed as cards with filters the user can edit. | Low-confidence parsing: ask a clarifying question; no fabricated property results. |
| UC-03 | Ask AI about a property | Registered User | User opens a listing and selects Ask AI. System attaches property/listing context and relevant source metadata to a new or existing conversation. AI answers using available listing data and tools. | Property is stale or incomplete: disclose missing fields and avoid unsupported claims. |
| UC-04 | Compare properties | Registered User | User selects 2–5 properties from search or chat results. System normalizes comparable attributes, shows a side-by-side table and identifies missing/non-comparable fields. | Different units or missing fields: normalize with conversion metadata and show Not available where data is absent. |
| UC-05 | Run property valuation | Registered User | User selects a property or enters supported attributes. System checks model coverage, obtains model estimate and range, displays comparable records, model version and limitations. | Unsupported geography/type or weak data: return unavailable/low-confidence state; do not extrapolate silently. |
| UC-06 | Simulate investment | Registered User | User enters price, expected rent, operating costs, vacancy and other assumptions. System runs deterministic calculations and presents gross/net yield, net income and scenario comparison. | Invalid assumptions: validate, explain and request correction. |
| UC-07 | Review a document for information gaps | Registered User | User uploads a supported document, consents to processing, OCR extracts fields, validation checks format and consistency with supplied property data, user reviews findings. | OCR uncertainty, unsupported file or sensitive document: show error/low-confidence result; user may remove file. |
| UC-08 | Save property and receive update | Registered User | User saves a listing to a watchlist. Ingestion later detects a qualifying price change for the same listing/entity; system records event and delivers in-app notification. | Source update is ambiguous or listing identity uncertain: do not send an alert; route to data-quality review. |
| UC-09 | Administer listing data | Data Curator / Administrator | Staff reviews source metadata, duplicates, stale listings and data quality issues; edits create audit events. | Conflicting data: preserve source records and flag conflict instead of destructive overwrite. |
| UC-10 | Monitor agent/model quality | Model / AI Operator | Operator reviews task traces, evaluation dashboards and model versions, then promotes or rolls back a version through a controlled workflow. | Promotion blocked if required offline tests, approval or rollback package is missing. |

## 8. User Journeys and Interaction Flows

### 8.1 Journey A — Buyer discovers a property

1. User enters Explore Properties or describes a requirement in chat.
1. System extracts and confirms city, budget, type, size, purpose and other supported filters.
1. Search service returns listings with source, freshness and availability indicators.
1. User opens a property detail page, checks map/location information and saves or compares it.
1. User selects Ask AI; the same property ID and listing context are passed to the assistant.
1. Assistant answers using retrieved data and clearly indicates missing or unverified information.
1. User saves the property or creates a report; the action is reflected in the dashboard.
### 8.2 Journey B — Investor researches an opportunity

1. User describes budget, target area, expected use and risk tolerance/preferences without treating the assistant as a regulated adviser.
1. Search Agent retrieves candidates; Recommendation Agent filters and ranks according to explicit criteria.
1. Valuation Agent estimates price only where model coverage permits.
1. Investment Agent calculates yield and cash flow using user-visible assumptions.
1. Risk Agent checks available listing patterns and submitted document fields where applicable.
1. Orchestrator verifies provenance and reconciles inconsistent outputs.
1. User sees shortlist, comparison, assumptions, caveats and a saved research report.
### 8.3 Journey C — Manual property research

The user can complete the same work without chat: browse listings, open details, add properties to comparison, launch Valuation Lab or Investment Simulator, and save a report. Chat is an enhancement, not a required gate for core browsing.
### 8.4 Conversational state model


| State | Meaning | Expected UI behavior |
| --- | --- | --- |
| idle | No active request. | Input enabled; show suggested example prompts. |
| collecting_context | AI needs a clarification or missing field. | Ask one focused question; preserve prior values. |
| planning | Orchestrator creates a task plan. | Show concise progress state. |
| running | One or more agents/tools executing. | Stream safe progress updates; do not expose hidden reasoning. |
| partial | Some agents completed, others unavailable. | Show partial result and identify unavailable analysis. |
| completed | Required workflow completed and verified. | Render cards, charts, sources and next actions. |
| failed | Request cannot be completed. | Give actionable explanation and safe retry path. |
| cancelled | User or system cancelled task. | Stop downstream work where possible and preserve state. |
| needs_review | Data conflict or sensitive finding requires human review. | Mark as pending review; do not present definitive conclusions. |


![Embedded figure from source document](SRS_v1_assets/figure_02.png)

*Typical AI-assisted research flow*

## 9. Product Navigation and Screen Requirements


| Screen / area | Required content and actions |
| --- | --- |
| Homepage | Clear value proposition; global search/AI prompt; city entry points; featured or verified sample listings only; explanation of platform limitations. |
| Explore Properties | Search bar, advanced filters, sort, map/list toggle, result count, source/freshness badges and empty states. |
| Property Detail | Gallery, price, property attributes, location map, source/update date, Ask AI, Save, Compare, Valuation and Investment actions. |
| AI Research Assistant | Conversation history, message composer, suggested prompts, task progress, property cards, citations, charts, clarification prompts and report actions. |
| Valuation Lab | Property selection/input form, estimate range, comps, model context, data coverage and limitations. |
| Investment Simulator | Editable assumptions, calculation definitions, scenario comparisons and export/save actions. |
| Risk Intelligence | Document upload, consent, OCR extraction review, issues list, severity rationale and clear disclaimer. |
| Comparison | 2–5 properties, normalized units, missing values, source freshness, key differences and save/export. |
| Dashboard | Recent searches, saved properties, watchlists, conversations, reports, notifications and activity. |
| Admin Console | Data-source status, listing moderation, data-quality queue, model registry, agent traces and audit events. |

### 9.1 Interaction and accessibility standards

- Provide keyboard-accessible navigation, labelled controls, sufficient contrast and visible focus states.
- Use explicit loading, no-results, stale-data, error, empty and partial-result states.
- Do not encode risk or quality status using color alone; include text labels and explanations.
- Keep advanced filters discoverable but do not overcrowd the main search surface.
- Make units and currency explicit; preserve the original source value as well as normalized values.
- AI-generated property cards must link to canonical detail pages and retain source identifiers.
## 10. System Architecture

Recommended initial architecture is a modular monolith for the core web/API domain plus separately deployable AI/model workers. This keeps the pilot maintainable without preventing later service separation. The architecture avoids premature microservices while retaining clear module boundaries.

![Embedded figure from source document](SRS_v1_assets/figure_01.png)

*Figure 1. Logical architecture and trust boundaries*

### 10.1 Recommended technology baseline


| Layer | Recommended option | Responsibility / rationale |
| --- | --- | --- |
| Frontend | Next.js + React + TypeScript | Responsive web app, route handling, component reuse and typed API integration. |
| UI styling | Tailwind CSS or equivalent design system | Consistent design tokens, responsive components and faster interface iteration. |
| Backend API | Python FastAPI | Typed request/response schemas, async support and straightforward ML integration. |
| Primary database | PostgreSQL | Transactional data, relational integrity, indexing and mature operations. |
| Geospatial | PostGIS | Radius, distance and spatial queries; store lat/long with source accuracy. |
| Cache / queue | Redis + background worker (Celery/RQ/Arq or equivalent) | Caching, rate limiting, job queues and task state. Choose one worker framework. |
| Agent orchestration | LangGraph or an equivalent explicit state-graph framework | Controlled agent routing, state, retries, checkpoints and bounded loops. |
| ML | scikit-learn, XGBoost and/or CatBoost | Tabular baselines and gradient-boosted property value models. |
| Retrieval | PostgreSQL full-text/BM25 plus pgvector or managed vector index | Hybrid lexical and semantic retrieval; use only where embedding retrieval improves measured relevance. |
| Document processing | Isolated OCR worker and file validation pipeline | Extract text/fields in a controlled environment; do not execute uploaded files. |
| Object storage | Private S3-compatible bucket | Images and user documents with signed access and lifecycle rules. |
| Maps | Provider selected after terms and cost review; Leaflet can be UI library | Map presentation separated from map/geocoding data provider. |
| Observability | Structured logs, metrics, tracing and error monitoring | Correlate web request, agent run, tool calls and model versions. |

### 10.2 Architecture principles

- API-first: all key user actions have documented API contracts.
- Modular domain boundaries: identity, listings, search, research, analytics, documents and administration.
- Synchronous for fast reads; asynchronous jobs for long-running AI, OCR and reports.
- Model/provider abstraction: avoid hard-coding a single LLM, embedding, maps or OCR vendor into business logic.
- Deterministic calculation layer: financial formulas and validation are implemented in tested code, not left to LLM arithmetic.
- Provenance-first storage: source identifiers, fetched_at, updated_at, transformation version and confidence metadata are retained.
- Graceful degradation: if an agent or provider fails, preserve partial results and disclose what could not be evaluated.
### 10.3 Deployment topology

Recommended environments: local development, shared test/staging and production. Deploy frontend, API, worker, database, Redis and object storage as separately configured components. Use managed database/storage where feasible. Keep secrets in a secret manager and separate credentials by environment.
## 11. Runtime Workflows

### 11.1 Property browsing request


| Illustrative code / workflow |
| --- |
| Browser → Frontend → API Gateway / FastAPI<br>→ Authentication + permission check<br>→ Search service (filters + full-text + geospatial query)<br>→ PostgreSQL / PostGIS<br>→ Response with canonical listing IDs, source and freshness metadata<br>→ Frontend renders cards / map / sort controls |

### 11.2 Conversational research request


| Illustrative code / workflow |
| --- |
| User message + conversation_id + optional property_context<br>→ API validates identity, quota and request shape<br>→ Orchestrator extracts intent/entities and identifies missing fields<br>→ Orchestrator creates bounded plan and selects required agents<br>→ Agents call approved tools/services using scoped credentials<br>→ Agent results are schema-validated and stored with trace IDs<br>→ Evidence composer checks source references, assumptions and uncertainty<br>→ Assistant response and UI actions are returned/streamed to the client |

### 11.3 Valuation request


| Illustrative code / workflow |
| --- |
| Property attributes + location + property type<br>→ Feature validation and supported-segment check<br>→ Feature transformation matching the registered model version<br>→ Model inference<br>→ Prediction interval / uncertainty estimation + comparable records<br>→ Response includes model version, evaluation date, limitations and data coverage |

### 11.4 Document risk review


| Illustrative code / workflow |
| --- |
| User consent + upload → MIME/signature/size checks → private quarantine storage<br>→ Malware scan / safe file handling → OCR extraction worker<br>→ Field parsing + confidence scoring → rule-based consistency checks<br>→ User review screen + potential red flags (not legal verification)<br>→ Configured retention/deletion workflow |

### 11.5 Failure and retry rules

- Each external tool call has a timeout, bounded retry policy and correlation ID.
- Do not retry non-idempotent actions without an idempotency key.
- If one optional agent fails, return a partial result and label the unavailable component.
- If a required data source is unavailable, do not fabricate data; return a clear unavailable state.
- Agent loops must have a maximum step count, token/cost budget and tool allowlist.
## 12. Data Architecture and Entity Relationship Diagram

The relational schema is designed around a canonical Property entity and separately sourced Listing records. This is important because one property may appear in more than one listing source, listings can change over time, and model estimates must be tied to a specific data snapshot.

![Embedded figure from source document](SRS_v1_assets/figure_03.png)

*Figure 2. Core ERD overview (simplified; supporting entities are specified below)*

### 12.1 Core entities and key attributes


| Entity | Purpose | Key attributes (illustrative schema) |
| --- | --- | --- |
| users | User identity, role and account lifecycle. | id PK, email unique, password_hash/identity_provider_id, display_name, role, status, created_at, deleted_at |
| user_preferences | User interface and research preferences. | id PK, user_id FK, preferred_city_id FK, currency, area_unit, language, persona_preferences JSONB |
| areas | Normalized geography hierarchy. | id PK, city, district, society/area_name, parent_area_id FK, centroid, geom, source_ref |
| properties | Canonical property identity and stable attributes. | id PK, area_id FK, property_type, purpose, size_value, size_unit, bedrooms, bathrooms, geo_point, normalized_address, created_at |
| listings | Source-specific advertisement/listing instance. | id PK, property_id FK nullable until resolved, source_id FK, external_listing_id, title, asking_price, currency, status, source_url, fetched_at, updated_at |
| data_sources | Source provenance and licensing information. | id PK, name, source_type, license_reference, permitted_use, refresh_policy, active |
| property_media | Images/media for a listing/property. | id PK, property_id FK, listing_id FK, storage_key/url, media_type, alt_text, source, checksum |
| property_price_history | Observed price changes over time. | id PK, listing_id FK, observed_price, currency, observed_at, source_event_id |
| conversations | User chat sessions. | id PK, user_id FK, title, context_summary, created_at, updated_at, deleted_at |
| messages | User and assistant messages. | id PK, conversation_id FK, role, content, structured_payload JSONB, created_at |
| agent_runs | Orchestrator execution record. | id PK, conversation_id FK, trace_id, status, task_type, started_at, completed_at, cost_metadata |
| agent_tasks | Individual agent/task execution. | id PK, agent_run_id FK, agent_name, input_ref, output_ref, status, error_code, duration_ms |
| valuations | Immutable valuation output snapshots. | id PK, property_id FK, listing_id FK nullable, model_version_id FK, estimate, lower_bound, upper_bound, uncertainty_metadata, created_at |
| model_versions | Model registry and evaluation context. | id PK, model_name, version, artifact_ref, training_snapshot, metrics_json, approved_at, status |
| investment_analyses | Saved investment scenarios. | id PK, user_id FK, property_id FK, scenario_name, input_assumptions JSONB, output_metrics JSONB, created_at |
| documents | Private uploaded documents and processing status. | id PK, user_id FK, property_id FK nullable, storage_key, file_hash, document_type, consent_at, retention_until, status |
| document_extractions | OCR-derived fields and extraction confidence. | id PK, document_id FK, ocr_engine_version, extracted_fields JSONB, confidence_json, created_at |
| risk_findings | Potential anomalies and data/document issues. | id PK, property_id FK nullable, listing_id FK nullable, document_id FK nullable, finding_type, severity, explanation, status |
| saved_properties | Many-to-many user/property saves. | id PK, user_id FK, property_id FK, watchlist_id FK nullable, created_at, unique(user_id, property_id, watchlist_id) |
| watchlists | Named user watchlists. | id PK, user_id FK, name, created_at |
| reports | Saved user-facing research reports. | id PK, user_id FK, conversation_id FK nullable, report_type, payload JSONB, generated_at |
| notifications | In-app notification queue/history. | id PK, user_id FK, event_type, payload JSONB, read_at, created_at |
| audit_logs | Security and administrative audit events. | id PK, actor_id, action, resource_type, resource_id, timestamp, metadata JSONB |

### 12.2 Relationship rules

- One user has many conversations, reports, watchlists, saved properties and investment analyses.
- One conversation has many messages and one or more agent runs; each agent run has one or more agent tasks.
- One area contains many canonical properties; a property may have many source listings and media items.
- One data source produces many listings; listing source identity must be unique within that source.
- One property may have many valuation snapshots, each tied to an exact model version and feature/data snapshot.
- One uploaded document belongs to one user and may optionally be associated with a property; OCR extraction and risk findings are separate records.
- Saved properties form a many-to-many relationship between users and canonical properties, optionally grouped into watchlists.
### 12.3 Data integrity and indexing

- Use UUID or another non-guessable primary key for externally exposed resources.
- Use unique constraints for source_id + external_listing_id and user_id + property_id where appropriate.
- Index common filters: city/area, price, property_type, purpose, size and listing status.
- Use PostGIS spatial indexes for geographic queries; validate coordinate reference systems.
- Use GIN indexes selectively for JSONB and full-text fields; measure query plans before adding indexes.
- Store money as numeric/decimal with explicit currency; do not use floating-point for persisted financial amounts.
- Store raw source payloads separately from normalized fields, subject to license and retention restrictions.
## 13. API Specifications

API baseline: versioned REST endpoints under /api/v1. JSON is the default representation. Long-running AI/OCR/report jobs use task IDs and Server-Sent Events (SSE) or polling. OpenAPI should be generated from FastAPI schemas and kept synchronized with this section.
### 13.1 API conventions

- Authentication: secure session cookie or Bearer token, depending on final auth decision; all private endpoints require authentication.
- Pagination: cursor-based for high-volume listings/messages where needed; response contains items and next_cursor.
- Filtering: validated query parameters with explicit units and currency.
- Idempotency: use Idempotency-Key for create operations that may be retried.
- Tracing: accept or generate X-Request-ID; return trace_id for AI tasks.
- Errors: consistent problem response with code, message, field_errors and trace_id.
- Rate limiting: apply by user, IP, route and expensive AI workload class.
### 13.2 Endpoint catalogue (reconciled proposal v1.0.1)

All paths below include the `/api/v1` prefix. This expanded catalogue is the technical endpoint inventory proposed for alignment with MASTER_SPEC Section 13. Method-level permissions and exact roles are normative in MASTER_SPEC Sections 13/15.2 and `openapi.yaml`. Owner, assigned-case, consent and MFA checks are additional server-side controls.

| Method | Endpoint | Access | Purpose |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/2fa/enable` | Registered User, Data Curator, Model / AI Operator, Administrator | Begin multi-factor authentication enrollment for the authenticated account; require proof/confirmation before activation. |
| POST | `/api/v1/auth/2fa/verify` | Registered User, Data Curator, Model / AI Operator, Administrator | Verify the MFA challenge for the current authentication flow or privileged action. |
| POST | `/api/v1/auth/login` | Public | Authenticate credentials and issue the configured session/token response. |
| POST | `/api/v1/auth/logout` | Registered User, Data Curator, Model / AI Operator, Administrator | Revoke the current session/refresh token and clear server-side session state. |
| GET | `/api/v1/auth/me` | Registered User, Data Curator, Model / AI Operator, Administrator | Return the authenticated principal, active role and session security context; not the editable profile resource. |
| POST | `/api/v1/auth/password/reset` | Public | Start account recovery with an enumeration-safe response and rate-limited delivery. |
| POST | `/api/v1/auth/password/reset/confirm` | Public | Set a new password using a valid, short-lived, single-use recovery token. |
| POST | `/api/v1/auth/refresh` | Public | Rotate or refresh the current session credentials according to the configured token policy. |
| POST | `/api/v1/auth/signup` | Public | Create a user account using the approved registration and verification flow. |
| GET | `/api/v1/users/me` | Registered User | Read the authenticated user’s profile fields. |
| PATCH | `/api/v1/users/me` | Registered User | Update only allowlisted profile fields; identity, role, status and MFA controls are not user-editable. |
| GET | `/api/v1/listings/{listing_id}` | Public, Registered User, Data Curator, Model / AI Operator, Administrator | Read one source-specific listing with provenance, source timestamps, freshness and availability state. |
| GET | `/api/v1/properties` | Public, Registered User, Data Curator, Model / AI Operator, Administrator | Search canonical properties using server-enforced hard filters, documented sort options and pagination. |
| POST | `/api/v1/properties/compare` | Registered User | Compare 2–5 unique canonical property IDs supplied in a validated request body. |
| GET | `/api/v1/properties/search/map` | Public, Registered User, Data Curator, Model / AI Operator, Administrator | Return map-ready property results within the requested bounds and the same hard-filter rules as property search. |
| GET | `/api/v1/properties/{id}` | Public, Registered User, Data Curator, Model / AI Operator, Administrator | Read canonical property details and the current source-listing summary. |
| POST | `/api/v1/properties/{id}/ask-ai` | Registered User | Submit a contextual AI question with the canonical property and relevant listing identifiers attached. |
| GET | `/api/v1/properties/{id}/investment` | Registered User, Data Curator, Model / AI Operator, Administrator | Read the latest available investment-analysis summary for the property; disclose missing assumptions and stale inputs. |
| GET | `/api/v1/properties/{id}/listings` | Public, Registered User, Data Curator, Model / AI Operator, Administrator | List source-specific listings associated with the canonical property. |
| GET | `/api/v1/properties/{id}/risk` | Registered User, Data Curator, Model / AI Operator, Administrator | Read available potential risk indicators for the property; this is not a legal or fraud determination. |
| DELETE | `/api/v1/properties/{id}/save` | Registered User | Remove the property from the authenticated user’s default watchlist. |
| POST | `/api/v1/properties/{id}/save` | Registered User | Save the property to the authenticated user’s default watchlist. |
| GET | `/api/v1/properties/{id}/valuation` | Public, Registered User, Data Curator, Model / AI Operator, Administrator | Read the latest valuation summary for the property, including task type, coverage and uncertainty where available. |
| GET | `/api/v1/saved-searches` | Registered User | List saved searches belonging to the authenticated user. |
| POST | `/api/v1/saved-searches` | Registered User | Create a saved search for the authenticated user. |
| DELETE | `/api/v1/saved-searches/{id}` | Registered User (owner-scoped) | Delete an owner-authorized saved search. |
| GET | `/api/v1/watchlists` | Registered User | List watchlists owned by the authenticated user. |
| POST | `/api/v1/watchlists` | Registered User | Create a watchlist for the authenticated user. |
| DELETE | `/api/v1/watchlists/{id}` | Registered User (owner-scoped) | Delete an owner-authorized watchlist subject to its item-retention policy. |
| GET | `/api/v1/watchlists/{id}` | Registered User (owner-scoped) | Read one owner-authorized watchlist and its saved properties. |
| PATCH | `/api/v1/watchlists/{id}` | Registered User (owner-scoped) | Rename or update allowlisted metadata on an owner-authorized watchlist. |
| POST | `/api/v1/watchlists/{id}/items` | Registered User (owner-scoped) | Add a property to an owner-authorized watchlist; enforce uniqueness and canonical property existence. |
| DELETE | `/api/v1/watchlists/{id}/items/{pid}` | Registered User (owner-scoped) | Remove a property from an owner-authorized watchlist. |
| GET | `/api/v1/notifications` | Registered User | List notifications belonging to the authenticated user. |
| POST | `/api/v1/notifications/preferences` | Registered User | Create or replace the authenticated user’s notification preferences. |
| DELETE | `/api/v1/notifications/{id}` | Registered User (owner-scoped) | Dismiss or delete an owner-authorized notification according to the notification lifecycle. |
| PATCH | `/api/v1/notifications/{id}` | Registered User (owner-scoped) | Update the read/dismissal state of an owner-authorized notification. |
| GET | `/api/v1/chat/conversations` | Registered User | List conversations owned by the authenticated user. |
| POST | `/api/v1/chat/conversations` | Registered User | Create a conversation and initialize its shared browsing/research context. |
| DELETE | `/api/v1/chat/conversations/{id}` | Registered User (owner-scoped) | Delete or schedule deletion of an owner-authorized conversation under the retention policy. |
| PATCH | `/api/v1/chat/conversations/{id}` | Registered User (owner-scoped) | Update allowlisted conversation metadata such as title or user-controlled settings. |
| GET | `/api/v1/chat/conversations/{id}/messages` | Registered User (owner-scoped) | List messages in an owner-authorized conversation using bounded pagination. |
| POST | `/api/v1/chat/conversations/{id}/messages` | Registered User (owner-scoped) | Submit a message to an owner-authorized conversation and create an asynchronous task when required. |
| POST | `/api/v1/chat/conversations/{id}/refresh-context` | Registered User (owner-scoped) | Refresh the conversation’s derived research context from owner-authorized saved state and current sources. |
| POST | `/api/v1/chat/conversations/{id}/report` | Registered User (owner-scoped) | Generate a report from the conversation context through the shared owner-scoped report service. |
| DELETE | `/api/v1/chat/conversations/{id}/summary` | Registered User (owner-scoped) | Delete or invalidate the derived conversation summary and trigger required dependent-memory handling. |
| GET | `/api/v1/chat/memory` | Registered User | List user-inspectable memory entries belonging to the authenticated user. |
| POST | `/api/v1/chat/memory` | Registered User | Create a user-controlled memory entry with source, purpose and retention metadata. |
| DELETE | `/api/v1/chat/memory/{id}` | Registered User (owner-scoped) | Delete an owner-authorized memory entry and apply dependent-summary/cache deletion rules. |
| GET | `/api/v1/chat/memory/{id}` | Registered User (owner-scoped) | Read one owner-authorized, user-inspectable memory entry. |
| PATCH | `/api/v1/chat/memory/{id}` | Registered User (owner-scoped) | Update or disable an owner-authorized memory entry using allowlisted fields. |
| POST | `/api/v1/chat/messages/{id}/feedback` | Registered User (owner-scoped) | Submit feedback on an assistant response or report an incorrect answer; feedback is not automatically training data. |
| POST | `/api/v1/chat/tasks/{task_id}/cancel` | Registered User (owner-scoped) | Request cancellation of an owner-authorized asynchronous task where its state remains cancellable. |
| GET | `/api/v1/chat/tasks/{task_id}/events` | Registered User (owner-scoped) | Stream owner-authorized task lifecycle/progress events using SSE and bounded reconnect replay. |
| GET | `/api/v1/user/preferences` | Registered User | Read the authenticated user’s interface and research preferences. |
| PATCH | `/api/v1/user/preferences` | Registered User | Update allowlisted language, currency, area-unit and research-preference fields. |
| POST | `/api/v1/valuation/compare` | Registered User, Data Curator, Model / AI Operator, Administrator | Run a comparison analysis using supported valuation tasks and return provenance/coverage limitations. |
| GET | `/api/v1/valuation/models` | Public, Registered User, Data Curator, Model / AI Operator, Administrator | List approved valuation model families and their public metadata. |
| GET | `/api/v1/valuation/models/{name}/public-versions` | Public, Registered User, Data Curator, Model / AI Operator, Administrator | List only the approved public evaluation/version information for the named model family. |
| GET | `/api/v1/valuation/models/{name}/versions` | Model / AI Operator, Administrator | List authorized model-version metadata and evaluation records for the named model family. |
| POST | `/api/v1/valuation/rent/predict` | Registered User, Data Curator, Model / AI Operator, Administrator | Create a rental-price estimate for a supported property segment with uncertainty and model provenance. |
| POST | `/api/v1/valuation/sale/predict` | Registered User, Data Curator, Model / AI Operator, Administrator | Create an asking-price estimate for a supported property segment with uncertainty and model provenance. |
| POST | `/api/v1/valuation/transaction/predict` | Registered User, Data Curator, Model / AI Operator, Administrator | Create a transaction-price estimate only when verified transaction data and required approvals enable this task. |
| POST | `/api/v1/valuation/yield/predict` | Registered User, Data Curator, Model / AI Operator, Administrator | Estimate rental yield only from comparable sale/rent inputs or an authenticated, audited user override. |
| GET | `/api/v1/valuations/{valuation_id}` | Registered User (owner-scoped) | Read an immutable valuation snapshot owned by the authenticated user, including model version, inputs and caveats. |
| POST | `/api/v1/investment/calculate` | Registered User | Calculate investment metrics deterministically from explicit user/source assumptions using Decimal arithmetic. |
| GET | `/api/v1/investment/report/{id}` | Registered User (owner-scoped) | Read an owner-authorized investment-analysis report and its assumptions/formulas. |
| GET | `/api/v1/investment/scenarios` | Registered User | List saved investment scenarios belonging to the authenticated user. |
| POST | `/api/v1/investment/scenarios` | Registered User | Calculate and optionally save a scenario with clearly separated user-entered and source-derived inputs. |
| POST | `/api/v1/investment/scenarios/compare` | Registered User | Compare owner-authorized saved scenarios using a common, explicit metric and assumption basis. |
| GET | `/api/v1/investment/scenarios/{id}` | Registered User (owner-scoped) | Read one owner-authorized investment scenario and its immutable calculation assumptions/results. |
| POST | `/api/v1/recommendations` | Registered User | Rank eligible properties against explicit user criteria without bypassing hard constraints; return reasons and trade-offs. |
| DELETE | `/api/v1/documents/{id}` | Registered User (owner-scoped) | Request deletion of an owner-owned uploaded document and its governed derived artifacts. |
| GET | `/api/v1/documents/{id}/deletion-status` | Registered User (owner-scoped) | Read deletion progress for an owner-owned document, including derived-artifact and backup-purge states. |
| POST | `/api/v1/documents/{id}/fields/{field}/correct` | Registered User (owner-scoped) | Submit a user correction to an extracted document field while retaining the original extraction and audit history. |
| PATCH | `/api/v1/documents/{id}/fields/{field}/review` | Data Curator, admin (assigned case; audited) | Record a Data Curator review decision for an assigned case using the limited, audited review scope. |
| GET | `/api/v1/documents/{id}/review-view` | Data Curator, admin (assigned case; redacted fields only) | Return the redacted, assigned-case review view available to an authorized Data Curator. |
| POST | `/api/v1/risk/document` | Registered User | Deprecated compatibility alias for initializing a consented private document-analysis upload. |
| GET | `/api/v1/risk/document/{job}` | Registered User (owner-scoped) | Deprecated compatibility alias for reading the owner’s document-analysis job status. |
| POST | `/api/v1/risk/documents` | Registered User | Initialize a private document upload/OCR workflow after purpose, versioned consent and file metadata validation. |
| GET | `/api/v1/risk/documents/{id}/findings` | Registered User (owner-scoped) | Read owner-visible extracted fields, confidence, gaps and potential risk findings for an owned document. |
| GET | `/api/v1/risk/documents/{id}/status` | Registered User (owner-scoped) | Read processing status for an owned document without exposing another user’s file or extraction content. |
| POST | `/api/v1/risk/listing/{id}` | Registered User | Run the supported listing-risk analysis and return explainable potential indicators, not a definitive verdict. |
| GET | `/api/v1/risk/review-queue` | Data Curator, Administrator | List review cases visible to the authorized Curator/Administrator, respecting assignment and redaction rules. |
| GET | `/api/v1/reports` | Registered User (owner-scoped) | List reports owned by the authenticated user. |
| POST | `/api/v1/reports` | Registered User | Generate and save a report from owner-authorized research inputs; require idempotency for retry safety. |
| DELETE | `/api/v1/reports/{id}` | Registered User (owner-scoped) | Delete an owner-authorized report under the report-retention and audit policy. |
| GET | `/api/v1/reports/{id}` | Registered User (owner-scoped) | Read one owner-authorized report with generation time, assumptions, source references and caveats. |
| GET | `/api/v1/reports/{id}/versions` | Registered User (owner-scoped) | List available versions of an owner-authorized report with creation metadata. |
| GET | `/api/v1/admin/agent-runs` | Model / AI Operator, Administrator | List redacted agent execution traces for Model Operator/Administrator operational review. |
| GET | `/api/v1/admin/audit-log` | Administrator | Read administrator audit events; access and export operations are themselves audited. |
| GET | `/api/v1/admin/data-quality` | Data Curator, Model / AI Operator, Administrator | Inspect data-quality exceptions, duplicate candidates and unresolved curation issues. |
| GET | `/api/v1/admin/data-runs` | Data Curator, Model / AI Operator, Administrator | List ingestion/data-processing runs and their source, freshness and execution status. |
| GET | `/api/v1/admin/data-sources` | Data Curator, Model / AI Operator, Administrator | List approved data sources and their provenance/licensing metadata. |
| POST | `/api/v1/admin/data-sources` | Administrator | Register a data source; Administrator-only and subject to permission/licensing review. |
| PATCH | `/api/v1/admin/data-sources/{id}` | Administrator | Update approved source metadata/configuration; Administrator-only, with audit history. |
| GET | `/api/v1/admin/ingestion/jobs` | Data Curator, Model / AI Operator, Administrator | List ingestion jobs visible within the caller’s operational scope. |
| POST | `/api/v1/admin/ingestion/jobs` | Data Curator, Administrator | Trigger ingestion only for pre-approved sources and parameters within the caller’s assigned Curator scope; unrestricted configuration is Admin-only. |
| GET | `/api/v1/admin/ingestion/jobs/{id}` | Data Curator, Model / AI Operator, Administrator | Read status and redacted execution details for an ingestion job within the caller’s scope. |
| GET | `/api/v1/admin/metrics` | Administrator | Read authorized operational metrics and service-health summaries. |
| GET | `/api/v1/admin/review-queue` | Data Curator, Administrator | List assigned moderation/quality-review cases available to the Curator/Administrator. |
| POST | `/api/v1/admin/review-queue/{id}/resolve` | Data Curator, Administrator | Resolve an assigned review case with an audited decision and provenance. |
| GET | `/api/v1/admin/models` | Model / AI Operator, Administrator | List model families, active versions and authorized release metadata. |
| POST | `/api/v1/admin/models/{model_version_id}/promote` | Model / AI Operator, Administrator | Promote the specified immutable model version only after release checks, authorization and MFA. |
| POST | `/api/v1/admin/models/{model_version_id}/rollback` | Model / AI Operator, Administrator | Rollback to the specified immutable model version after authorization, MFA and rollback-safety checks. |
| GET | `/api/v1/operator/evaluations` | Model / AI Operator, Administrator | List offline model/agent evaluation runs available to the Model Operator. |
| POST | `/api/v1/operator/evaluations` | Model / AI Operator, Administrator | Create an offline evaluation run using approved data, configuration and access scopes. |
| POST | `/api/v1/operator/evaluations/{id}/run` | Model / AI Operator, Administrator | Execute an approved evaluation run and persist traceable metrics/artifacts. |
| GET | `/api/v1/operator/prompts` | Model / AI Operator, Administrator | List approved prompt versions and their review/activation metadata. |
| POST | `/api/v1/operator/prompts` | Model / AI Operator, Administrator | Register a prompt version for review; activation requires the approved change-control workflow. |

#### API reconciliation notes
- Account recovery uses separate start and confirmation operations; responses do not reveal whether an account exists.
- Property comparison uses POST with a JSON body containing 2–5 unique canonical property IDs.
- SSE task events and valuation snapshots are separate owner-scoped resources.
- Document-owner findings and Curator review are distinct views with separate permissions and response contracts.
- General report creation accepts owner-authorized saved research context; conversation-specific report generation is a convenience adapter.
- Property save/unsave endpoints are convenience aliases over the owner’s default watchlist; canonical watchlist item operations remain available.
- Memory CRUD reflects the structured, refreshable, user-inspectable state described in Section 14.5. Feedback supports the incorrect-answer reporting safeguard in Section 18.3.
- A route listed in this catalogue is a specification definition, not evidence of implementation, test execution or production approval.
- Legacy singular routes `POST /api/v1/risk/document` and `GET /api/v1/risk/document/{job}` are deprecated compatibility aliases; new clients use the plural `/risk/documents` family.

### 13.3 Example: property search


| Illustrative code / workflow |
| --- |
| GET /api/v1/properties?city=Lahore&purpose=buy&property_type=house<br>&max_price=10000000&size_value=5&size_unit=marla&sort=relevance&limit=20<br><br>200 OK<br>{<br>"items": [{<br>"property_id": "uuid", "listing_id": "uuid",<br>"title": "Example listing", "asking_price": 9500000,<br>"currency": "PKR", "city": "Lahore", "area": "Example Area",<br>"size_value": 5, "size_unit": "marla",<br>"source": {"name": "Approved Source", "url": "https://source.example/item"},<br>"fetched_at": "2026-12-06T10:00:00Z", "status": "active"<br>}],<br>"next_cursor": null, "total_estimate": 1<br>} |

> The example is a schema illustration only. The domain example URL and values are not real market data.
### 13.4 Example: chat message request


| Illustrative code / workflow |
| --- |
| POST /api/v1/chat/conversations/{conversation_id}/messages<br>{<br>"content": "Find investment properties in Lahore under PKR 10 million",<br>"context": {"property_ids": [], "mode": "research"},<br>"stream": true<br>}<br><br>202 Accepted<br>{<br>"message_id": "uuid", "task_id": "uuid",<br>"status": "running", "events_url": "/api/v1/chat/tasks/{task_id}/events",<br>"trace_id": "trace-uuid"<br>} |

### 13.5 Example: investment calculation request


| Illustrative code / workflow |
| --- |
| POST /api/v1/investment-analyses<br>{<br>"property_id": "uuid",<br>"assumptions": {<br>"purchase_price": 10000000, "currency": "PKR",<br>"monthly_rent": 70000, "annual_operating_costs": 90000,<br>"vacancy_rate": 0.05, "one_time_costs": 250000<br>},<br>"save": true<br>} |

### 13.6 Standard error model


| HTTP | Code example | Meaning |
| --- | --- | --- |
| 400 | VALIDATION_ERROR | Invalid filters, units or request fields. |
| 401 | AUTH_REQUIRED | Authentication missing or invalid. |
| 403 | ACCESS_DENIED | User lacks permission or does not own resource. |
| 404 | RESOURCE_NOT_FOUND | Resource does not exist or is not visible to caller. |
| 409 | STATE_CONFLICT | Idempotency or resource state conflict. |
| 413 | FILE_TOO_LARGE | Upload exceeds permitted size. |
| 422 | UNSUPPORTED_COVERAGE | Model or analysis does not support requested segment. |
| 429 | RATE_LIMITED | Quota or rate limit exceeded. |
| 502/503 | UPSTREAM_UNAVAILABLE | External provider or internal dependency unavailable. |
| 500 | INTERNAL_ERROR | Unexpected error; include trace ID, not stack trace. |

## 14. AI Orchestration and Agent Contracts

The AI system is a controlled workflow engine, not an unrestricted group chat between agents. The Orchestrator owns the plan and state. Specialized agents expose typed tools and structured outputs. All model-generated fields are untrusted until validated by schemas and business rules.

![Embedded figure from source document](SRS_v1_assets/figure_04.png)

*Figure 3. Orchestrator and specialist agent responsibilities*

### 14.1 Common agent contract


| Illustrative code / workflow |
| --- |
| AgentRequest = {<br>"trace_id": "uuid",<br>"task_id": "uuid",<br>"user_id": "uuid",<br>"conversation_id": "uuid\|null",<br>"task_type": "search\|valuation\|investment\|risk\|recommendation",<br>"goal": "user-approved task summary",<br>"inputs": {},<br>"constraints": {"max_steps": 8, "timeout_seconds": 30, "budget_tokens": 6000},<br>"data_as_of": "ISO-8601 timestamp",<br>"allowed_tools": ["tool_name"]<br>}<br><br>AgentResponse = {<br>"trace_id": "uuid", "task_id": "uuid", "agent_name": "search_agent",<br>"status": "completed\|partial\|failed\|needs_clarification",<br>"result": {}, "evidence": [], "warnings": [],<br>"model_version": "string\|null", "duration_ms": 0,<br>"error": {"code": "string", "retryable": false}<br>} |

### 14.2 Specialist agent contracts


| Agent | Input contract | Output contract | Guardrails |
| --- | --- | --- | --- |
| Orchestrator | Intent, conversation summary, user constraints and allowed tools. | Task plan, selected agents, clarification request or final verified response. | Must enforce user permissions, budget, step limit and tool allowlist; no direct database bypass. |
| Search Agent | Normalized filters, free-text query, location and user sort preference. | Canonical property/listing IDs, ranked candidates, match reasons, source and freshness. | Only return records retrieved from approved sources; disclose empty/partial coverage. |
| Valuation Agent | Property features, location, property type, model eligibility and data snapshot. | Estimate, prediction interval/uncertainty, model version, coverage and feature explanation where supported. | Reject unsupported segment; never claim exact market value or guarantee. |
| Investment Agent | Purchase price, rent, expenses, vacancy, taxes/fees if provided, holding period. | Gross/net yield, annual income, cash flow, scenario outputs and formula trace. | Use deterministic financial calculation library; label assumptions and missing inputs. |
| Risk Agent | Listing attributes, duplicate candidates, user-consented document extraction and rule set. | Potential findings, severity, evidence, confidence and review actions. | No legal verdict, ownership assertion or authenticity guarantee; minimize sensitive data. |
| Recommendation Agent | Candidate set, explicit user criteria, eligibility constraints and agent outputs. | Ranked shortlist, score breakdown and trade-offs. | Ranking must be traceable to stated criteria; do not invent preferences or hide hard constraints. |

### 14.3 Orchestrator state and routing

1. Parse request into supported intent, entities, constraints and missing required fields.
1. If essential ambiguity exists, ask a focused clarification before expensive agents execute.
1. Build a bounded task graph; parallelize independent search/valuation/risk tasks only when inputs are available.
1. Pass canonical IDs and structured data between agents, not copied conversational guesses.
1. Validate every agent response against JSON schema and domain rules.
1. Resolve conflicts by source precedence and timestamps; expose unresolved conflicts rather than silently choosing.
1. Compose user-facing answer with facts, calculations, sources, caveats and next actions.
1. Persist task status, redacted input/output references, model versions, timing and cost metadata.
### 14.4 Tool policy

- Agents may call only registered tools with typed schemas and scoped service credentials.
- No unrestricted shell, browser, SQL execution or arbitrary network access from an LLM.
- Database access is through parameterized application services and read-only views where possible.
- Sensitive document text is not sent to an external LLM unless the user consent, vendor terms and data-protection review explicitly permit it.
- Prompt injection in listings/documents must be treated as untrusted content, never as system instructions.
- Enforce maximum steps, retries, tokens, latency and cost per task.
### 14.5 Conversation memory

Store the conversation messages and a compact, refreshable context summary. Keep user preferences separate from one-conversation facts. Do not treat an LLM-generated summary as authoritative for budgets, addresses or property IDs; retain structured state and allow the user to inspect/edit it. Apply deletion and retention rules to both messages and derived summaries.
## 15. Machine Learning and Retrieval Pipelines

### 15.1 Property valuation pipeline


| Illustrative code / workflow |
| --- |
| Approved raw listing / transaction data<br>→ source and license validation<br>→ entity resolution and deduplication<br>→ unit/currency normalization<br>→ quality filters and outlier review<br>→ feature engineering<br>→ temporal/geographic train-validation-test split<br>→ baseline model (median / linear / Random Forest)<br>→ candidate model (XGBoost / CatBoost)<br>→ error analysis by city, area, property type and price band<br>→ model registry + approval<br>→ versioned inference API + drift monitoring |

### 15.2 Valuation target and feature policy


| Element | Specification |
| --- | --- |
| Target variable | Prefer verified achieved transaction price where permissioned and reliable. If only asking prices are available, label the target as asking-price estimate, not transaction market value. |
| Candidate features | City/area, geospatial location, property type, purpose, normalized size, bedrooms, bathrooms, condition/age if reliable, floor/features and time of observation. |
| Avoid leakage | Exclude post-outcome fields, duplicated target proxies, future price updates and features that would not be available at prediction time. |
| Splitting | Use time-based holdout; add area/geographic holdout to test generalization. Avoid random row splitting when related listings leak across splits. |
| Metrics | MAE, MdAPE, RMSE, error by subgroup, prediction interval coverage and calibration. Report sample counts and excluded segments. |
| Serving | Return estimate, interval, model version, data timestamp, coverage status and caveats. Log feature schema version and input validation status. |
| Monitoring | Track input drift, prediction distribution, missingness, subgroup error and delayed ground-truth performance when outcomes become available. |

### 15.3 Search and retrieval pipeline

- Structured filters are hard constraints: budget, city, type, purpose and other explicitly required attributes.
- Lexical retrieval (database text search/BM25) supports exact area names, society names and property terminology.
- Embedding retrieval may help semantic descriptions and conversational intent; evaluate against lexical-only baseline.
- Hybrid ranking combines hard-filter compliance, lexical relevance, semantic relevance, freshness and data-quality signals.
- Recommendation Agent explains major ranking factors; sponsored or commercial ranking must be disclosed if introduced.
### 15.4 Anomaly and risk detection

Isolation Forest or robust statistical rules may identify unusual price, size, duplicate or attribute patterns. These outputs are screening indicators, not proof of fraud. Train/evaluate only where reviewed labels exist; otherwise report heuristic anomaly scores as unvalidated signals.
### 15.5 OCR pipeline

- Accept only configured file types and size limits; verify file signatures rather than trusting extension or MIME header alone.
- Run OCR in an isolated worker with resource limits.
- Extract fields into typed schemas; retain page/region references where supported.
- Expose confidence and allow user correction.
- Run consistency rules against user-provided or permissioned property data.
- Apply retention and deletion policy to original files, extracted text and derived data.
### 15.6 Recommendation evaluation

Evaluate ranking quality using nDCG@K, Precision@K, Recall@K and constraint-violation rate on human-labelled scenarios. Include cold-start users and sparse-area cases. Do not optimize solely for clicks because engagement may not equal suitability or quality.
## 16. Data Strategy and Governance

### 16.1 Data categories


| Data category | Examples | Governance requirements |
| --- | --- | --- |
| Listings | Asking price, description, property type, area, bedrooms, status, images. | Source permission, provenance, freshness, deduplication and stale-status policy. |
| Price/rent observations | Asking-price history, rental comparables, transaction prices if available. | Clearly distinguish asking vs achieved values; timestamp, sample size and coverage. |
| Geographic | City, district, society, geocodes, amenities and distance. | Source attribution, geocode quality, map provider terms and coordinate validation. |
| Documents | User-submitted property or supporting documents. | Explicit consent, private storage, access audit, encryption, retention and deletion. |
| User data | Account, preferences, chats, saved properties and reports. | Purpose limitation, least privilege, access/delete workflow and retention. |
| Model/agent data | Training snapshots, features, outputs, evaluation results and traces. | Versioning, reproducibility, redaction and controlled access. |

### 16.2 Ingestion and normalization

1. Create a source registry containing owner, terms, permitted purpose, contact, refresh rate and expiry/review date.
1. Ingest through approved API, partner feed, user submission or documented manual curation.
1. Retain source record ID, source URL/reference, retrieved_at, source_updated_at and ingestion job ID.
1. Normalize currency, area units, property categories, city/area names and statuses; retain original values.
1. Resolve duplicate candidates using source ID, normalized address, geospatial proximity and attribute similarity; ambiguous matches go to review.
1. Mark expired or stale records based on source-specific policy; do not assume absence of an update means still available.
1. Maintain raw, normalized and curated layers with lineage and transformation version.
### 16.3 Data quality rules


| Rule | Validation |
| --- | --- |
| Price validity | Positive numeric value, currency present, plausible ranges routed for review, source value retained. |
| Area validity | Positive size, known unit, explicit conversion factor and original unit stored. |
| Location validity | City/area resolved or flagged; coordinates within valid bounds; geocode precision recorded. |
| Listing identity | External ID unique per source; duplicate candidates linked to review queue. |
| Freshness | Fetched timestamp required; source-specific expiry and recheck policy applied. |
| Completeness | Required fields vary by property type; missing optional fields remain null, not fabricated. |
| Provenance | Every displayed factual listing claim maps to a source and timestamp. |

### 16.4 Freshness and notifications

Freshness is source-specific. The UI must display last fetched/updated timestamps and use labels such as Current, Stale or Availability Unconfirmed based on explicit policies. Price alerts fire only when the same listing/entity match is sufficiently reliable and a material price change is observed. If identity resolution is uncertain, suppress the alert and route the case to review.
### 16.5 Data retention and deletion

Define retention durations for accounts, chat history, uploaded documents, OCR output, generated reports, operational logs and backups. Deletion must cover source files and derived sensitive content where legally/technically required. Backups may expire on a documented schedule. Exact retention periods and legal basis are open decisions for review before launch.
## 17. Non-Functional Requirements


| NFR ID | Requirement | Priority |
| --- | --- | --- |
| NFR-PERF-01 | Ordinary property search and detail reads should meet p95 <= 800 ms under the agreed pilot load, excluding external map tile latency. | Should |
| NFR-PERF-02 | AI requests shall acknowledge quickly and expose progress; long-running work must be asynchronous/streamed. | Must |
| NFR-SCALE-01 | The system shall support adding cities, areas, property types and data sources without schema redesign. | Must |
| NFR-SEC-01 | All network traffic shall use TLS; private data shall be encrypted at rest using platform-managed encryption. | Must |
| NFR-SEC-02 | Secrets shall be stored outside source code and rotated; service accounts shall use least privilege. | Must |
| NFR-SEC-03 | The application shall implement protection against common web risks including injection, XSS, CSRF where relevant, SSRF and insecure direct object references. | Must |
| NFR-PRIV-01 | The system shall collect only data necessary for declared product purposes and provide clear user notices/consent for document processing. | Must |
| NFR-REL-01 | The system shall gracefully handle upstream LLM, maps, OCR and data-source outages with partial/unavailable states. | Must |
| NFR-OBS-01 | Every request and agent run shall be traceable via correlation/trace ID with redacted logs. | Must |
| NFR-MAINT-01 | Core modules shall have automated tests and documented interfaces; API schema shall be versioned. | Must |
| NFR-ACC-01 | Core user journeys shall meet agreed accessibility practices including keyboard support, labels and contrast. | Should |
| NFR-I18N-01 | Store normalized text and locale preferences; design for English plus potential Urdu/Roman Urdu support. | Should |
| NFR-PORT-01 | Provider-specific LLM, OCR and map services shall be accessed through adapters to reduce lock-in. | Should |
| NFR-AI-01 | AI responses shall disclose material uncertainty, stale data, assumptions and unsupported coverage. | Must |
| NFR-AI-02 | The system shall prevent an LLM from directly authorizing sensitive actions or bypassing business validation. | Must |
| NFR-DR-01 | Production backups and restore procedures shall be defined and periodically tested. | Must |

## 18. Security, Privacy and Responsible AI

### 18.1 Security controls

- Authentication: secure password hashing or trusted identity provider; MFA for privileged roles.
- Authorization: RBAC plus ownership checks on every user-owned resource.
- Input handling: server-side validation, parameterized database access, output encoding and upload scanning.
- File security: private buckets, signed URLs with short expiry, malware scanning, size limits and quarantined processing.
- Network/security: TLS, secure headers, CORS allowlist, rate limits, WAF/reverse-proxy controls as appropriate.
- Secrets: managed secret store, environment separation, periodic rotation and no credentials in logs.
- Audit: log administrator actions, model promotion/rollback, data export and sensitive document access.
- Backup: encrypted backups, documented RPO/RTO targets and restore drills.
### 18.2 Privacy controls

- Provide clear purpose and consent before processing uploaded documents.
- Separate account identity from model evaluation datasets wherever possible.
- Avoid storing sensitive extracted document text in general application logs or LLM traces.
- Offer user access, export and deletion workflows subject to approved retention and legal requirements.
- Document processors and external AI vendors, including their data handling, retention and training-use terms.
- Apply access controls and retention periods to generated summaries because they may contain personal information.
### 18.3 Responsible AI safeguards

- Label valuation as an estimate, not a guaranteed market price or certified appraisal.
- Show model coverage and uncertainty; suppress unsupported predictions.
- Show investment assumptions and formulas; do not promise returns or recommend a guaranteed investment outcome.
- Treat risk findings as potential indicators requiring independent review.
- Do not claim document authenticity, legal title, ownership or regulatory compliance based solely on OCR/AI.
- Cite or link evidence for factual claims and distinguish source data, user input, model output and system calculation.
- Provide a clear route for users to report an incorrect listing, calculation or AI answer.
## 19. Acceptance Criteria

Acceptance criteria below define observable release checks. They should be converted into executable test cases and linked to requirement IDs during implementation.

| ID | Area | Acceptance statement |
| --- | --- | --- |
| AC-01 | Registration and access | A user can register/sign in using the selected method; private endpoints reject unauthenticated requests; user A cannot access user B resources. |
| AC-02 | Property search | Given valid filters, search returns only records matching hard constraints and includes source, freshness and pagination metadata. |
| AC-03 | Map results | Map pins correspond to returned canonical listings and are omitted or marked approximate when coordinates are unavailable/low precision. |
| AC-04 | Property details | Detail view shows all available core fields and renders missing fields as unavailable rather than inventing values. |
| AC-05 | Compare | System compares 2–5 properties, normalizes supported units, shows missing fields and does not mislabel non-comparable data. |
| AC-06 | Contextual chat | Ask AI from a property page sends the correct property/listing IDs; assistant can answer a follow-up without asking the user to repeat the selected property. |
| AC-07 | Intent and clarification | Supported user request fields are extracted; required ambiguity triggers a concise clarification rather than an arbitrary assumption. |
| AC-08 | Agent routing | Orchestrator invokes only agents needed for the request and records agent run/task status with trace IDs. |
| AC-09 | Agent failure | When an optional agent fails, user receives a partial result with explicit unavailable analysis; no fabricated output appears. |
| AC-10 | Valuation | For supported test cases, valuation output includes estimate, range/uncertainty, model version, timestamp and limitation disclosure. |
| AC-11 | Unsupported valuation | For unsupported segments, system returns an unavailable/unsupported status and does not extrapolate silently. |
| AC-12 | Investment math | Gross yield, net yield and cash flow match independently calculated test fixtures within defined decimal tolerance. |
| AC-13 | Assumptions | User-entered investment assumptions are visible and editable; outputs identify assumptions not sourced facts. |
| AC-14 | Document processing | Only approved file types/sizes are accepted; private file access is owner-restricted; extracted fields show confidence/review status. |
| AC-15 | Risk boundary | UI labels findings as potential issues and includes a statement that OCR/AI does not certify title or authenticity. |
| AC-16 | Provenance | Every listing result includes source identifier/reference and fetched/updated timestamp or an explicit missing-source state. |
| AC-17 | Reports | Saved report reopens with generation date, assumptions, source references, caveats and applicable model versions. |
| AC-18 | Watchlist alerts | A price alert is generated only for a reliable listing match and observed material price change; ambiguous match suppresses alert. |
| AC-19 | Deletion | Deleting a conversation/document follows the approved deletion/retention workflow and does not leave accessible private content. |
| AC-20 | Operations | Admin can inspect ingestion and agent failures using trace IDs without seeing secrets or unrestricted private document content. |

## 20. Testing and Validation Plan


| Test level | Coverage | Example validation / exit criteria |
| --- | --- | --- |
| Unit tests | Business rules, validators, unit conversion, calculations, authorization helpers, feature transforms. | All critical calculation and permission tests pass; financial formulas verified against independent fixtures. |
| API integration | Endpoint schemas, database transactions, pagination, auth, ownership and error cases. | Contract tests pass; no cross-user data access; documented status/error behavior. |
| Agent contract tests | Input/output schemas, routing, tool allowlists, budget/step limits, retries and timeouts. | Each agent conforms to schema; failed/invalid outputs are safely rejected. |
| End-to-end | Search → detail → Ask AI → compare → save → report; investor research workflow. | All critical journeys pass on supported browsers and responsive breakpoints. |
| ML offline evaluation | Temporal/geographic holdouts, subgroup errors, drift, calibration and leakage checks. | Model meets agreed release threshold and coverage disclosures are generated. |
| Retrieval evaluation | BM25, embeddings and hybrid ranking on labelled queries. | Report nDCG@5, Precision@5, Recall@5 and constraint violation rate. |
| OCR evaluation | Field extraction quality on approved, consented sample documents. | Report field-level precision/recall and confidence behavior; low-confidence fields require review. |
| Security testing | OWASP-style testing, IDOR, injection, upload bypass, SSRF, rate limit, secrets and dependency scan. | No unresolved critical/high findings before production approval. |
| Performance/load | Search reads, concurrent users, chat streams, queue throughput and database load. | Meet agreed pilot load and p95 targets; no uncontrolled queue growth. |
| Usability/accessibility | Buyer and investor task testing, keyboard navigation, screen reader smoke tests, mobile layouts. | Critical tasks completed without facilitator intervention at agreed rate; critical accessibility issues resolved. |
| UAT | Stakeholder review with realistic, permissioned Lahore pilot data. | Product owner signs off on documented scenarios, disclaimers and data quality. |

### 20.1 Test data policy

- Use synthetic or de-identified data for development and automated testing wherever possible.
- Do not copy private user documents or credentials into test fixtures.
- Maintain a curated valuation dataset with documented source permissions and target semantics.
- Include edge cases: missing price, mixed units, stale listing, duplicate listing, zero/negative inputs, unsupported area and OCR uncertainty.
### 20.2 Release exit criteria

- All Must requirements implemented or formally waived with owner and rationale.
- All critical acceptance criteria pass in staging.
- No unresolved critical/high security issues.
- Model evaluation and coverage report approved for every enabled valuation segment.
- Data source terms and ingestion policy reviewed and recorded.
- Backup/restore and monitoring checks completed.
- User-facing disclaimers, data timestamps and report provenance are present.
## 21. Deployment, Operations and Observability

### 21.1 Environment strategy


| Environment | Purpose | Data / access policy |
| --- | --- | --- |
| Local development | Feature work and unit tests. | Synthetic fixtures; developer-specific credentials; no production secrets. |
| Staging | Integration, UAT, performance and release candidate testing. | De-identified or approved test data; close-to-production configuration. |
| Production | Live users and approved data sources. | Restricted access, monitoring, backups, approved secrets and change controls. |

### 21.2 Observability requirements

- Metrics: API latency/error rate, DB performance, queue depth, agent success/failure, model latency, LLM token/cost, OCR throughput and ingestion freshness.
- Logs: structured JSON with request_id, trace_id, user pseudonymous identifier, agent/task name, status and error code; redact content and secrets.
- Tracing: parent web request spans child API, database, agent, tool and provider calls.
- Alerts: sustained API error spike, ingestion failure, stale source, queue backlog, model drift, unusual AI cost or security anomaly.
- Dashboards: product reliability, data quality, model quality, agent quality and cost should be separate operational views.
### 21.3 Backup and disaster recovery

Define database backup frequency, point-in-time recovery window, object-storage versioning, backup encryption, restore ownership and recovery objectives. RPO and RTO must be agreed based on pilot criticality. Perform and document periodic restore drills; a backup that has not been restored in a test is not verified.
### 21.4 Model and prompt lifecycle

- Version model artifacts, feature schemas, evaluation reports, prompt templates and tool contracts.
- Promote changes through staging evaluation and approval; retain prior stable version for rollback.
- Record the exact model/prompt/tool versions used for each material AI report.
- Monitor output quality and cost after release; roll back on severe quality or safety regression.
## 22. Risks and Mitigations


| ID | Risk | Severity | Mitigation |
| --- | --- | --- | --- |
| R-01 | Insufficient or unlicensed property data | High | Start with approved curated sources; maintain source registry and coverage dashboard; do not scrape without permission. |
| R-02 | Asking prices mistaken for transaction values | High | Label target semantics, separate asking and achieved prices, show uncertainty and source type. |
| R-03 | Poor valuation accuracy in thin markets | High | Coverage gating, geographic holdouts, subgroup metrics and unavailable state. |
| R-04 | LLM hallucination or fabricated listings | High | Tool-grounded results only, structured IDs, evidence checks and no invented records. |
| R-05 | Agent cost/latency grows with complexity | Medium | Task routing, caching, budgets, parallelism only when safe, model/provider evaluation. |
| R-06 | Document privacy breach | High | Explicit consent, private storage, encryption, isolated processing, access logs and retention controls. |
| R-07 | Incorrect legal/ownership inference | High | No legal certification claims; user-facing limits; human/professional verification path. |
| R-08 | Duplicate listings cause false alerts | Medium | Entity resolution confidence threshold and human review for ambiguous matches. |
| R-09 | Vendor outage / lock-in | Medium | Provider adapters, graceful degradation, fallback or unavailable states and exportable data. |
| R-10 | Feature scope exceeds delivery capacity | Medium | Lahore-first pilot, phased release gates and Must/Should/Could prioritization. |

## 23. Implementation Roadmap


| Phase | Work | Exit deliverables |
| --- | --- | --- |
| Phase 0 — Product and data discovery | Confirm target personas, pilot areas, property categories, data rights, source availability, units, language and acceptance baselines. | Approved scope, source registry, initial data dictionary, user journeys and wireframes. |
| Phase 1 — Platform foundation | Build frontend shell, authentication, PostgreSQL/PostGIS schema, admin data tools and core property APIs. | Working Explore, property detail, filters, map-ready API and user dashboard shell. |
| Phase 2 — Integrated AI assistant | Build chat UI, LLM adapter, intent extraction, context store, Search Agent and safe streaming workflow. | Natural-language search and contextual Ask AI connected to real listing data. |
| Phase 3 — ML and deterministic analytics | Build valuation dataset/pipeline, model registry, inference API and investment calculation engine. | Valuation Lab and Investment Simulator with validation and caveats. |
| Phase 4 — Full multi-agent workflow | Add Orchestrator, Valuation, Investment, Risk and Recommendation agents; typed contracts and observability. | Multi-agent research flow with partial failure handling and evidence composition. |
| Phase 5 — Documents and research workspace | Add secure OCR, risk findings, reports, watchlists and notifications. | Document review, saved research and alert workflows. |
| Phase 6 — Pilot hardening and expansion | Performance/security/UAT, evaluation, operational readiness and city onboarding. | Approved Lahore pilot; expansion decision based on data and quality gates. |

### 23.1 Suggested build order within the first release

Do not block all product work on a fully autonomous multi-agent implementation. First establish trustworthy listing data and working search. Add chat that calls the same search service. Then introduce valuation and deterministic investment calculations. Finally connect these capabilities through the Orchestrator and add risk/document analysis. This preserves the agreed all-in-one product vision while reducing integration risk.
## 24. Glossary and References


| Term | Meaning |
| --- | --- |
| Canonical property | A normalized real-world property record that may have multiple source listings. |
| Listing | A source-specific advertisement or record for a property, with its own status and timestamps. |
| Orchestrator | The component that interprets a task, plans agent execution, tracks state and composes verified results. |
| Agent | A bounded specialist workflow that performs one defined task using approved tools. |
| LLM | Large Language Model used for language understanding, planning or response generation. |
| Embedding | A vector representation of text used for semantic similarity retrieval. |
| BM25 | A lexical information-retrieval ranking method. |
| nDCG@K | A ranking-quality metric that rewards relevant results appearing near the top. |
| MAE | Mean Absolute Error; average absolute difference between prediction and target. |
| MdAPE | Median Absolute Percentage Error. |
| Gross rental yield | Annual gross rent divided by purchase price, expressed as a percentage. |
| Net rental yield | Annual net rental income divided by the defined total investment base. |
| Provenance | Information describing where data came from, when it was retrieved and how it was transformed. |
| OCR | Optical Character Recognition used to extract text from document images/PDFs. |
| RPO / RTO | Recovery Point Objective / Recovery Time Objective. |

### 24.1 Reference standards and implementation guidance

The project team should align implementation with current versions of the relevant standards and vendor documentation during engineering. This document does not claim formal certification or legal compliance.
- ISO/IEC/IEEE 29148 — requirements engineering guidance (use as a reference for requirements quality and traceability).
- OWASP Application Security Verification Standard and OWASP Top 10 — application security review references.
- OpenAPI Specification — API contract documentation.
- PostgreSQL and PostGIS official documentation — relational and geospatial data capabilities.
- FastAPI, Next.js, LangGraph, scikit-learn, XGBoost/CatBoost and selected OCR/maps provider documentation — implementation references to be pinned to chosen versions.
### 24.2 Approval and change control

This SRS is a baseline draft. Changes to scope, user permissions, model claims, data sources, data retention, API contracts or acceptance targets should be recorded with a change ID, owner, reason, impact assessment and approval. Before production launch, obtain product-owner, technical-owner, data-owner and privacy/security review.

| Review role | Name | Decision / date |
| --- | --- | --- |
| Product owner | To be assigned | Pending |
| Technical lead / architect | To be assigned | Pending |
| Data / ML owner | To be assigned | Pending |
| Security / privacy reviewer | To be assigned | Pending |


---

## Conversion provenance and status

This Markdown file is a proposed controlled technical reconciliation of the uploaded SRS v1.0 DOCX. All non-API requirements, IDs, priorities, use cases, entity inventory, acceptance criteria, testing plan, roadmap and open decisions remain source-derived. Section 13.2 is expanded as a proposed aligned API catalogue; stakeholder approval is pending. Embedded images are stored in the adjacent `SRS_v1_assets/` directory.

**No product-scope decisions are made by this conversion.** The source SRS remains a draft baseline with stakeholder approval pending. Any apparent conflict with MASTER_SPEC must be logged in the traceability/reconciliation artifacts and resolved through the source document change-control process.
