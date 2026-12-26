# Shortlist

Personal career management platform built as a modular full-stack application (`backend/` + `frontend/`).

**Live App:** [shortlist-workspace.vercel.app](https://shortlist-workspace.vercel.app/)  
*(The display name is kept in a single config setting in each app: `backend/app/core/config.py` and `frontend/src/app/core/config/app-settings.ts`.)*

## Project Status

**Complete** — all three planned modules are implemented, tested, and deployed. This project is finished and no further feature work is planned.

- **Module 1 — Career Dashboard:** Job application CRUD, search/filter/sort, change history, upcoming interviews, pending follow-ups, and recent AI activity.
- **Module 2 — AI Career Analyzer:** PDF/DOCX resume upload & versioning, evidence-based resume-to-JD matching, TF-IDF lexical relevance baseline, interview question generation & 5-criterion answer evaluation, and RAG Q&A over career documents with source citations and low-relevance refusal.
- **Module 3 — Career AI Agent:** Read-only conversational queries over scoped career data (with deterministic offline fallback when `LLM_API_KEY` is unset) and a 12-step LangGraph Job Opportunity Preparation workflow with persisted state and human-in-the-loop approval before saving learning tasks (`POST /agent/workflows` requires `LLM_API_KEY`).
- **Deployment & Auth:** Deployed on **Vercel** + **Render Free** + **Neon PostgreSQL** with optional single-user authentication (`AUTH_ENABLED=true`, `/login`). *(On Render Free, the backend sleeps when idle, so the first request may take a moment to wake up.)*

## Tech Stack

- **Backend:** Python 3.9+, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite (local) / PostgreSQL (cloud), `bcrypt`, Pytest, `pypdf`, `python-docx`, `python-multipart`
- **AI / RAG / Agent:** LangChain (`langchain-core`, `langchain-google-genai`), LangGraph (`langgraph`), Sentence Transformers (`all-MiniLM-L6-v2`, lazy-loaded) or Gemini embeddings (`models/gemini-embedding-001`), ChromaDB, optional `scikit-learn` TF-IDF relevance scorer (with pure-Python fallback)
- **Frontend:** Angular 21, TypeScript, Angular Material, RxJS, Reactive Forms, Vitest
- **CI & Deployment:** GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)), Vercel ([`frontend/vercel.json`](frontend/vercel.json)) + Render Free ([`render.yaml`](render.yaml)) + Neon PostgreSQL, and Oracle Cloud Always Free + Caddy HTTPS guide ([`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md))

## Prerequisites (Windows 10)

- Python 3.9+ (`py -3.9` on Windows if `python` points to the Microsoft Store alias)
- Node.js 24+ (or 20.19+ / 22.12+) and npm
- Optional for live AI features: a Google Gemini API key (`LLM_API_KEY`)

## Backend Setup & Run

```powershell
cd backend

# Create and populate the virtual environment (pre-built wheels avoid needing C++ Build Tools)
py -3.9 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-dev.txt

# Copy .env.example to .env and set LLM_API_KEY for live Gemini calls (never commit .env)
Copy-Item .env.example .env

# Run database migrations
.\.venv\Scripts\alembic.exe upgrade head

# Start the API server (default: http://127.0.0.1:8000, Swagger UI: /docs)
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

### Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `UPLOAD_DIR` | `./data/uploads` | Local storage for uploaded resumes & documents (outside DB) |
| `MAX_UPLOAD_SIZE_MB` | `5` | Max upload size per file |
| `CHROMA_DIR` | `./data/chroma` | Persistent ChromaDB vector store path |
| `LLM_PROVIDER` | `gemini` | Active LLM provider adapter |
| `LLM_API_KEY` | *(empty)* | API key for the configured LLM provider (never logged or stored in DB) |
| `LLM_MODEL` | `gemini-3.5-flash-lite` | Model name for structured generation |
| `EMBEDDING_PROVIDER` | `local` | `local` (`all-MiniLM-L6-v2` on CPU) or `gemini` (cloud, skips PyTorch for 512 MB hosts) |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Lightweight CPU Sentence Transformers model (used when `EMBEDDING_PROVIDER=local`) |
| `GEMINI_EMBEDDING_MODEL` | `models/gemini-embedding-001` | Gemini embedding model (used when `EMBEDDING_PROVIDER=gemini`) |
| `AGENT_MAX_RETRIES` | `2` | Bounded retry limit for retryable steps in the LangGraph preparation workflow |
| `AUTH_ENABLED` | `false` | Enable single-user authentication (`true` in public/cloud deployments) |
| `AUTH_USERNAME` | `admin` | Username when `AUTH_ENABLED=true` |
| `AUTH_PASSWORD_HASH` | *(empty)* | Bcrypt hash generated via `python -m app.core.auth` |
| `AUTH_SECRET_KEY` | *(empty)* | HMAC-SHA256 signing secret generated via `python -m app.core.auth` |
| `AUTH_TOKEN_TTL_HOURS` | `24` | Bearer token expiration window in hours |
| `LANGFUSE_ENABLED` | `false` | Enable optional Langfuse metadata tracing (`langfuse<5` on Python 3.9) |
| `LANGFUSE_PUBLIC_KEY` | *(empty)* | Optional Langfuse public key (never logged) |
| `LANGFUSE_SECRET_KEY` | *(empty)* | Optional Langfuse secret key (never logged) |
| `LANGFUSE_HOST` | `https://cloud.langfuse.com` | Langfuse host URL |

### Backend Tests

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

## Frontend Setup & Run

```powershell
cd frontend

# Install pinned dependencies
npm ci

# Start the dev server (default: http://localhost:4200)
npx ng serve
```

### Frontend Tests & Build

```powershell
cd frontend
npx ng test --watch=false
npx ng build
```

## API Endpoints (`/api/v1`)

### Health & Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Service health check (unauthenticated) |
| `POST` | `/auth/login` | Exchange username/password for a bearer token when `AUTH_ENABLED=true` |
| `GET` | `/auth/me` | Return auth configuration and current bearer token status |

All endpoints below require a valid bearer token when `AUTH_ENABLED=true`.

### Module 1 — Career Dashboard

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/jobs` | List applications with `search`, `status`, `sort_order`, `page`, `page_size` |
| `POST` | `/jobs` | Create an application (records `created` history entry) |
| `GET` | `/jobs/{id}` | View application details and history |
| `PUT` | `/jobs/{id}` | Update application fields (records status/field history) |
| `DELETE` | `/jobs/{id}` | Delete an application and cascade its history |
| `GET` | `/dashboard/stats` | Total count, counts by status, upcoming interviews, recently added, recent AI activity |
| `GET` | `/dashboard/follow-ups` | Pending follow-ups ordered by date with `is_overdue` flag |

### Module 2 — AI Career Analyzer

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/analyzer/resumes/upload` | Upload PDF/DOCX resume, extract text, store metadata & version |
| `GET` | `/analyzer/resumes` | List saved resumes (newest first, metadata only) |
| `DELETE` | `/analyzer/resumes/{id}` | Delete resume record and local file |
| `POST` | `/analyzer/documents/upload` | Upload PDF/DOCX/TXT/MD career doc, extract text, chunk & index in ChromaDB |
| `GET` | `/analyzer/documents` | List career documents (metadata only) |
| `DELETE` | `/analyzer/documents/{id}` | Delete document record, local file, and ChromaDB vectors |
| `POST` | `/analyzer/relevance-score` | Compute offline TF-IDF lexical relevance baseline without calling an LLM |
| `POST` | `/analyzer/resume-match` | Run evidence-based resume vs JD match and persist report |
| `GET` | `/analyzer/results` | List saved analysis reports (filterable by `analysis_type`, `job_application_id`) |
| `GET` | `/analyzer/results/{id}` | Retrieve a full analysis report |
| `POST` | `/analyzer/interview/questions` | Generate technical/behavioural/scenario/skill-gap questions and save session |
| `POST` | `/analyzer/interview/evaluate` | Evaluate an answer across all 5 PRD criteria and persist feedback |
| `GET` | `/analyzer/interview/sessions` | List saved interview practice sessions |
| `GET` | `/analyzer/interview/sessions/{id}` | Retrieve a session with its questions and evaluated answers |
| `POST` | `/analyzer/knowledge/query` | RAG Q&A over career documents with source citations and low-relevance refusal |

### Module 3 — Career AI Agent

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/agent/chat` | Send a natural-language request using scoped read-only tools (offline fallback if `LLM_API_KEY` is unset) |
| `GET` | `/agent/conversations` | List saved agent conversations (newest first) |
| `GET` | `/agent/conversations/{id}` | Retrieve a conversation with its ordered message history |
| `POST` | `/agent/workflows` | Start the 12-step LangGraph Job Opportunity Preparation workflow (pauses at approval; requires `LLM_API_KEY`) |
| `GET` | `/agent/workflows` | List workflow runs and statuses (newest first) |
| `GET` | `/agent/workflows/{id}` | Retrieve full workflow progress, skill gaps, RAG notes, plan, and proposed tasks |
| `POST` | `/agent/workflows/{id}/approve` | Approve selected proposed learning tasks and persist them (resumes paused workflow) |
| `POST` | `/agent/workflows/{id}/reject` | Reject proposed tasks without writing any learning task records |
| `GET` | `/agent/tasks` | List approved learning tasks (optional `status` filter: `pending`, `in_progress`, `completed`) |
| `PATCH` | `/agent/tasks/{id}` | Update a learning task's status (`completed_at` set/cleared automatically) |

## Configuration, Privacy & Security Notes

- Never commit `.env` files or local data (`backend/data/` is gitignored).
- Enable `AUTH_ENABLED=true` with a bcrypt password hash and HMAC signing secret before exposing the app publicly.
- Extracted text sent to external LLM providers is disclosed via a banner in the `/analyzer` UI.
- Uploaded content and pasted job descriptions are wrapped in escaped `<untrusted_*>` delimiters to mitigate prompt injection.
- Document contents and API keys are never logged.
- Deleting a career document removes its DB record, disk file, and ChromaDB vectors.
- Agent chat is restricted to scoped read-only tools; writing learning tasks requires explicit human approval (`approved=True` / `POST /agent/workflows/{id}/approve`) and no unrestricted SQL or arbitrary commands are exposed.
- All automated tests use dummy data only.

## Evaluation Harness (Offline & Optional Live)

- **Traditional job relevance scorer (TF-IDF):** `backend/app/services/relevance_scorer.py` (internal service, zero LLM calls; uses `scikit-learn` locally with a pure-Python fallback on lightweight cloud hosts).
- **RAG evaluation runner:** runs against dummy career notes (`backend/evals/rag_eval_dataset.json`) in an isolated temp SQLite DB + ChromaDB store without logging raw document contents.

```powershell
cd backend

# Offline check (zero API cost, deterministic doubles)
.\.venv\Scripts\python.exe scripts/run_rag_eval.py --mode offline --format markdown

# Real embeddings + ChromaDB with stubbed LLM answers
.\.venv\Scripts\python.exe scripts/run_rag_eval.py --mode local-embeddings --format markdown

# Live end-to-end evaluation (requires LLM_API_KEY in backend/.env)
.\.venv\Scripts\python.exe scripts/run_rag_eval.py --mode live --format json --output data/rag_eval_report.json

# Optional RAGAS LLM-as-judge evaluation (install backend/requirements-eval.txt locally first)
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-eval.txt
.\.venv\Scripts\python.exe scripts/run_rag_eval.py --mode live --with-ragas --format markdown --output data/rag_eval_ragas_report.md
```

*(Built-in `answer_faithfulness` and `answer_relevance` use deterministic lexical/TF-IDF grounding proxies so evaluation runs offline on modest hardware. Optional `ragas==0.2.15` lives strictly in `backend/requirements-eval.txt` — never installed on Render Free or CI — and scores `faithfulness`, `answer_relevancy`, and `context_precision` using your existing Gemini key with no OpenAI key required.)*

## MCP Tool Server (Stdio, Zero New Dependencies)

`backend/scripts/mcp_server.py` exposes the 4 scoped PRD Section 6.6 tools over standard MCP JSON-RPC 2.0 `stdio` (compatible with Python 3.9 without requiring Python 3.11+ for the official `mcp` SDK):

- `get_job_applications` (read-only)
- `search_career_documents` (read-only RAG search)
- `get_interview_history` (read-only session summaries)
- `create_learning_tasks` (requires explicit `approved: true`; unapproved calls are rejected)

```json
{
  "mcpServers": {
    "shortlist": {
      "command": "<repo-path>/backend/.venv/Scripts/python.exe",
      "args": ["<repo-path>/backend/scripts/mcp_server.py"]
    }
  }
}
```

## Scope Notes

The project is concluded as implemented. The following optional items were intentionally left outside the finished deployment:

- Optional `langfuse<5` SDK install for live Langfuse cloud delivery (privacy-safe metadata tracing and structured JSON logs remain active in `backend/app/core/observability.py`).
- Migration from the zero-dependency stdio MCP server to the official Python `mcp` SDK (requires upgrading the backend runtime from Python 3.9 to 3.11+).
- Docker packaging (current deployment runs via Vercel + Render Free + Neon PostgreSQL, and CI runs in [`.github/workflows/ci.yml`](.github/workflows/ci.yml)).
