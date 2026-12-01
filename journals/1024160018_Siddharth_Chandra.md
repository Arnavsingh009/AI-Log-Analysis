# Weekly Progress Journal — Siddharth Chandra (Roll No: 1024160018)
**Project:** Autonomous AI-Driven SRE Log Triage & Incident Management System  
**Course:** UCS503 – Software Engineering Lab | **Group No:** 2

---

## Week 1 (Aug 3 – Aug 9): Problem Formulation & System Requirements
- Collaborated in team ideation sessions to identify key observability bottlenecks in distributed microservice environments.
- Defined functional requirements for automated log triage, deduplication, and real-time incident lifecycle tracking.
- Investigated asynchronous Python web frameworks and lightweight embedded databases suitable for rapid prototype deployment.
- Established Git repository structure, branching conventions, and Agile sprint milestones with the team.

## Week 2 (Aug 10 – Aug 16): API Schema Design & Synthetic Traffic Simulation
- Co-designed the REST API endpoints and JSON payload schemas (`app/schemas.py`) using Pydantic v2 for strict request validation.
- Assisted in building and testing the synthetic log traffic generator (`scripts/log_generator.py`) to produce realistic multi-service error bursts.
- Conducted prompt engineering experiments with the Groq API to enforce structured JSON responses containing root cause, affected file, and suggested fixes.
- Verified API response codes (`200 OK`, `202 Accepted`, `422 Unprocessable Entity`) using FastAPI's interactive Swagger documentation (`/docs`).

## Week 3 (Aug 17 – Aug 23): Proposal Documentation & Data Flow Modeling
- Co-authored the LaTeX project proposal, focusing on system scope, architectural overview, and non-functional performance targets.
- Created Data Flow Diagrams (DFD Level 0, Level 1, and Level 2) mapping data movement between microservices, the triage engine, cache, and SRE operators.
- Documented user roles, external interfaces, and operational workflows for the project selection and analysis phases.
- Reviewed proposal formatting and technical clarity with team members prior to submission.

## Week 4 (Aug 24 – Sep 2): Signature Deduplication & UML Sequence Modeling
- Implemented stack trace normalization utilities to strip dynamic timestamps, memory addresses, and request IDs before hashing.
- Developed the deterministic SHA-256 signature hashing mechanism (`app/services/cache.py`) to group duplicate runtime exceptions.
- Designed the UML Sequence Diagram and Swimlane Activity Diagram illustrating cache hit fast-paths versus cache miss LLM inference flows.
- Participated in Sprint 1 integration testing and milestone demonstration.

## Week 5 (Sep 19 – Sep 27): Relational Database Modeling & Incident APIs
- Designed the `IncidentModel` relational schema (`app/models.py`) using SQLAlchemy ORM with indexed `signature_hash` columns for fast lookups.
- Implemented database session lifecycle management (`app/database.py`) and verified persistent storage of incident diagnostics in SQLite (`incidents.db`).
- Built and tested `GET /api/v1/incidents` and `PATCH /api/v1/incidents/{id}/status` endpoints to support incident filtering and status transitions (`Open` -> `Investigating` -> `Resolved`).
- Verified data consistency across concurrent background worker updates.

## Week 6 (Sep 28 – Oct 11): Concurrency Benchmarking & Performance Analysis
- Assisted in executing high-load burst benchmarks (`scripts/benchmark.py`) with 200 concurrent HTTP requests against the FastAPI ingestion gateway.
- Analyzed throughput (~151 req/s), average latency (127.22 ms), and P95 tail latency (338.50 ms) metrics to confirm non-blocking ingestion behavior.
- Validated sub-10 ms cache hit latency and deduplication ratios under simulated cascading outage storms.
- Documented empirical performance metrics and engineering takeaways for the final evaluation report.

## Week 7 (Oct 12 – Nov 1): Live Frontend Dashboard & Webhook Alerting
- Designed and implemented the dark-mode SRE monitoring dashboard (`app/templates/index.html`) using Tailwind CSS and vanilla JavaScript polling.
- Built real-time KPI telemetry cards (Total Logs Ingested, Active vs. Resolved Incidents, Deduplication Ratio, Cache Hits/Misses).
- Integrated Slack and Discord rich-embed webhook notifications (`app/services/alerting.py`) for `HIGH` and `CRITICAL` severity incidents.
- Tested real-time UI updates and interactive status dropdown controls during simulated outage runs.

## Week 8 (Nov 2 – Nov 18): Search/Status Filtering, Testing & Final Presentation
- Added client-side microservice search and status filtering (`All`, `Open`, `Investigating`, `Resolved`) to the live incident stream UI.
- Verified automated integration test execution (`tests/test_pipeline.py`) and end-to-end system stability across clean environment setups.
- Co-authored the final LaTeX project report chapters, presentation slides (`AI_Log_Triage_Presentation.pptx`), and 10-week Gantt chart for final viva evaluation.
