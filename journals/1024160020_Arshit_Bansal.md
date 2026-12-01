# Weekly Progress Journal — Arshit Bansal (Roll No: 1024160020)
**Project:** Autonomous AI-Driven SRE Log Triage & Incident Management System  
**Course:** UCS503 – Software Engineering Lab | **Group No:** 2

---

## Week 5 (Sep 19 – Sep 27): Onboarding, Codebase Audit & Persistence Verification
- Reviewed the existing FastAPI ingestion architecture, Pydantic validation schemas, and Groq AI triage service to align with ongoing sprint deliverables.
- Audited SQLAlchemy ORM models (`app/models.py`) and database session handling (`app/database.py`) to verify relational persistence of incident records and SHA-256 signatures.
- Tested incident lifecycle transitions (`Open` -> `Investigating` -> `Resolved`) across database commits and server restarts.
- Assisted in validating telemetry counter accuracy on the `GET /api/v1/metrics` endpoint.

## Week 6 (Sep 28 – Oct 11): UML Architecture Diagrams & Stress Test Verification
- Designed and refined the UML Class Diagram (`SRE_Class_Diagram`) and UML Deployment Diagram (`Deployment Diagram`) mapping application components, external cloud APIs, and runtime nodes.
- Created the UML Collaboration Diagram illustrating numbered message exchanges between `IngestionGateway`, `IncidentPipeline`, `CacheService`, and `LLMTriageService`.
- Assisted in running concurrent burst load benchmarks (`scripts/benchmark.py`) and verifying zero dropped requests (100% success rate across 200 concurrent payloads).

## Week 7 (Oct 12 – Nov 1): Integration Test Suite & Alerting Validation
- Contributed to expanding and verifying functional black-box and integration test cases in `tests/test_pipeline.py` (`TC-01` through `TC-05`).
- Verified HTTP 422 schema validation error handling for malformed log payloads and confirmed deterministic SHA-256 cache hit deduplication under mocked LLM inference.
- Tested severity-based webhook alert dispatching (`app/services/alerting.py`) and verified duplicate alert suppression during repeated error bursts.

## Week 8 (Nov 2 – Nov 18): Dashboard Login UI, Final Report Compilation & Viva Prep
- Tested session-based operator authentication (`/login` and `/logout`) and verified dashboard UI responsiveness across search and status filters.
- Formatted and compiled the final LaTeX project report, integrating all UML diagrams, database schema tables, and empirical test benchmarks.
- Participated in final end-to-end live demonstration rehearsals and prepared documentation artifacts for the end-semester evaluation.
