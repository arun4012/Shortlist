# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Primary — Active Job Seeker:** An individual applying across multiple companies who tracks application status, interviews, follow-up dates, job descriptions, and recruiter details.
- **Secondary — Career Transitioner:** An individual moving into a new technology or domain who compares job requirements against existing skills, identifies learning gaps, and follows structured preparation plans.
- **Secondary — Interview Candidate:** An individual preparing for technical, behavioural, and scenario-based interviews who practices answers, reviews structured feedback across five criteria, and saves preparation sessions.

## Product Purpose

Consolidate personal job application tracking, resume and job-description analysis, interview preparation, document-grounded Q&A, and approval-gated career workflows into a single web workspace with three core modules:

1. **Career Dashboard** — Job application CRUD, search/filter/sort, status overview, upcoming interviews, pending follow-ups, and recent AI activity.
2. **AI Career Analyzer** — PDF/DOCX resume upload and versioning, evidence-based resume-to-JD matching, interview question generation and five-criterion answer evaluation, and RAG Q&A over uploaded career documents with source references.
3. **Career AI Agent** — Read-only conversational queries over scoped career data and a 12-step LangGraph preparation workflow that pauses for human approval before creating learning tasks.

Success means job seekers can track every opportunity accurately, compare skills honestly against job descriptions without fabricated experience, practice interviews with actionable feedback, and keep full control before the agent modifies any records.

## Positioning

Instead of splitting job tracking, resume matching, interview practice, and document notes across disconnected tools, this platform unifies all three workflows over one personal career dataset with strict evidence honesty (distinguishing demonstrated experience from missing or unevidenced skills) and mandatory human approval before the AI agent writes records.

## Operating Context

- Initially single-user, operating locally on modest hardware (Windows 10, 8 GB RAM, no dedicated GPU) or deployed via low-cost free-tier hosting (Vercel + Render Free + Neon PostgreSQL, or Oracle Cloud Always Free VPS with Caddy).
- Users switch between structured data management (scanning application tables, dates, CTC, follow-ups, and status), reading dense AI analysis reports and source citations, drafting interview answers, and reviewing conversational agent output and proposed task batches.
- Optional live LLM integration via configurable provider (default Gemini `gemini-3.5-flash-lite`); chat includes an offline fallback when `LLM_API_KEY` is unset, while preparation workflows require a configured LLM key.
- Optional single-user login (`AUTH_ENABLED=true`) protects cloud/public deployments.

## Capabilities and Constraints

- **In scope (PRD v2.0):** Three primary navigation sections only (`Dashboard`, `AI Career Analyzer`, `Career AI Agent`), plus job create/detail/edit views and login.
- **Out of scope:** Separate LMS, interview, or document apps; automated third-party portal applications; autonomous recruiter messaging; multiple independent AI agents; enterprise multi-tenant management; real-time recruitment analytics; automated salary negotiation; mobile app.
- **Technical constraints:** Frontend uses Angular 21, TypeScript, Angular Material, RxJS, Reactive Forms, and Vitest (no new frontend dependencies without explicit user approval). Backend uses Python, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite/PostgreSQL, LangChain, LangGraph, Sentence Transformers, and ChromaDB.
- **Security & privacy constraints:** Secrets live in environment variables only; uploaded documents and pasted JDs are treated as untrusted input; document contents are never logged; external LLM disclosure is required before analysis; all record-changing agent actions require explicit user approval; delete operations require confirmation; tests use dummy data only.
- **Explicitly undecided:** Future multi-user, MCP, and observability rollout.

## Brand Commitments

- **Display name:** `"Shortlist"` (kept in a single config setting: `frontend/src/app/core/config/app-settings.ts` and `backend/app/core/config.py`). Neutral folder names (`frontend`, `backend`) are required.
- **Incumbent visual commitment (user confirmed):** Keep the clean light Angular Material identity while refining hierarchy, typography, spacing, states, and cross-module consistency.

## Evidence on Hand

- Product requirements: `docs/PRD.md` (v2.0, December 24, 2026).
- Deployment and architecture documentation: `README.md`, `docs/DEPLOYMENT.md`.
- Implemented frontend application: `frontend/src/` (all three modules plus single-user login and job CRUD views).
- No real user testimonials, pricing, benchmarks, or customer case studies exist on hand; do not fabricate any.

## Product Principles

1. **Evidence over fabrication:** Never invent experience or hide uncertainty; distinguish demonstrated, self-reported, learning, and missing skills, and refuse unsupported RAG answers clearly.
2. **Human approval first:** The AI agent reads only from scoped tools during chat and always pauses for explicit approval before persisting learning tasks.
3. **One unified workspace:** Keep navigation focused on the three core modules so job tracking, analysis, and agent workflows feel cohesive rather than stitched together.
4. **Lightweight & resilient:** Handle slow/unavailable AI services, missing keys, empty datasets, and constrained hardware gracefully with clear recovery paths.

## Accessibility & Inclusion

- Maintain WCAG AA text contrast (`>= 4.5:1`) for body text, badges, and controls.
- Provide visible keyboard focus rings, logical tab order, accessible names/roles for alerts and status updates, and `prefers-reduced-motion` support.
- Support responsive desktop and mobile web viewports cleanly.
