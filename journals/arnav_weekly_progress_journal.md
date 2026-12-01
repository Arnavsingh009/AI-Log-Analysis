# Weekly Progress Journal — Arnav (Roll No: 1024160011)
**Project:** Autonomous AI-Driven SRE Log Triage & Incident Management System  
**Course:** UCS503 – Software Engineering Lab | **Group No:** 2

---

## Week 1 (Aug 3 – Aug 9): Project Selection & Architecture Ideation
- Participated in group brainstorming sessions to finalize the AI-powered log analysis and incident triage system concept.
- Formulated the core system goals, functional requirements, and time-to-value heuristics within an Agile delivery framework.
- Researched high-throughput backend architectures and non-blocking I/O frameworks suitable for high-volume log ingestion.
- Defined the baseline REST API contract, ingestion schemas, and technical constraints for staging deployments.

## Week 2 (Aug 10 – Aug 16): Core Pipeline Prototyping & Technology Evaluation
- Configured the local developer environment using Python virtual environments (`venv`) and dependency manifests (`requirements.txt`).
- Implemented the baseline FastAPI ingestion pipeline (`POST /api/v1/logs`) using Pydantic v2 data validation schemas.
- Built the synthetic microservice log generator script (`scripts/log_generator.py`) to simulate real-time production error streams across `auth-service`, `payment-service`, `order-service`, and `inventory-service`.
- Evaluated low-latency LLM inference engines (Groq API vs. local Ollama) and tested structured JSON diagnostic output formats.

## Week 3 (Aug 17 – Aug 23): Project Proposal Drafting & System Modeling
- Structured and authored the formal academic project proposal in LaTeX adhering to course formatting guidelines.
- Drafted sections for the Higher-Order Goal, Problem Statement, Solution Approach, and Primary Evaluation Metrics (Mean Time to Diagnosis / MTTR).
- Designed Level 0, Level 1, and Level 2 Data Flow Diagrams (DFDs) and Use Case diagrams modeling system boundaries and external actors.
- Reviewed and finalized the proposal with team members to ensure technical milestones aligned with the evaluation rubrics.

## Week 4 (Aug 24 – Sep 2): AI Triage Integration & Sprint 1 Review
- Implemented the asynchronous background task layer (`BackgroundTasks`) in FastAPI for non-blocking LLM root cause analysis (RCA).
- Integrated the Groq SDK client (`app/services/ai_service.py`) with regex JSON sanitization to parse raw exception stack traces into automated incident diagnosis summaries.
- Established initial incident state tracking (`Open` -> `Investigating` -> `Resolved`) and tested automated log classification across service modules.
- Prepared architectural diagrams and system workflow documentation for the initial milestone review and demo.

## Week 5 (Sep 19 – Sep 27): Database Persistence, Ingestion Hardening & SLA Metrics
- Transitioned incident persistence from ephemeral in-memory storage to a relational SQLite database using SQLAlchemy ORM (`app/database.py` and `app/models.py`).
- Refactored `app/main.py` ingestion routes to persist incoming errors with indexed SHA-256 signature hashes and asynchronously update database records upon diagnosis completion.
- Implemented the `GET /api/v1/metrics` telemetry endpoint to track pipeline throughput, active vs. resolved queues, and caching deduplication efficiency.
- Stabilized background worker concurrency and lifecycle execution across process reloads to prevent Python multiprocessing worker crashes.

## Week 6 (Sep 28 – Oct 11): High-Load Benchmarking & Cache Fallback Stabilization
- Developed the asynchronous load testing and benchmarking suite (`scripts/benchmark.py`) using `httpx.AsyncClient` to stress-test the ingestion gateway (`POST /api/v1/logs`) under concurrent burst conditions.
- Evaluated gateway performance metrics, recording an ingestion throughput of **150.99 req/s** with an average latency of **127.22 ms**, P95 latency of **338.50 ms**, and a **100% request success rate** across 200 concurrent payloads.
- Implemented in-memory dictionary fallback logic in `app/services/cache.py` to eliminate network socket hangs during offline execution and achieve sub-10 ms cache hit resolution.

## Week 7 (Oct 12 – Nov 1): Automated Integration Testing & Alerting Integration
- Built the automated end-to-end integration test suite (`tests/test_pipeline.py`) using `pytest` to validate ingestion schemas, telemetry endpoints, and incident state transitions.
- Mocked external Groq LLM inference calls within the test pipeline to verify non-blocking background triage workers and prevent API token exhaustion during test execution (5/5 tests passing in 2.23s).
- Integrated multi-channel webhook alerting (`app/services/alerting.py`) for `HIGH` and `CRITICAL` incidents to Slack and Discord with duplicate alert suppression.

## Week 8 (Nov 2 – Nov 18): Dashboard Authentication, UI Upgrade & Final Report
- Built the server-rendered live SRE telemetry dashboard (`app/templates/index.html`) using semantic HTML5, Tailwind CSS, and 3-second client-side polling (`fetch`).
- Added cookie-based operator session authentication (`/login`, `/logout`) and created `app/templates/login.html` to restrict dashboard access to authorized SRE personnel.
- Compiled all UML diagrams, empirical benchmark tables, and system documentation into the final LaTeX report and executive presentation deck ahead of final evaluation.