# ADR 0003: Single Database with PostgreSQL 16 + pgvector

## Status
Accepted

## Context
The system needs relational storage (properties, locations, valuations, audit logs) and vector similarity search (multilingual property embeddings).

## Decision
Use PostgreSQL 16 with the `pgvector` extension (`pgvector/pgvector:pg16`) as the single database for both structured records and vector embeddings.

## Consequences
- Eliminates operational overhead and cross-store synchronization bugs of a separate vector database.
- Enables transactional consistency between canonical property records and their embeddings.
