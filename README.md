# CareerOS AI

Personal career management platform built as a modular full-stack application (`backend/` + `frontend/`).  
*(“CareerOS AI” is a temporary internal display name, kept in a single config setting in each app: `backend/app/core/config.py` and `frontend/src/app/core/config/app-settings.ts`.)*

## Current Status

- **Module 1 — Career Dashboard:** Implemented and verified.
- **Module 2 — AI Career Analyzer:** Implemented and verified (offline tests with fake LLM/embedder + real SQLite & ChromaDB; live Gemini requires `LLM_API_KEY`).
- **Module 3 — Career AI Agent:** Not started.

## Tech Stack (Modules 1 & 2)

- **Backend:** Python 3.9+, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite, Pytest, `pypdf`, `python-docx`, `python-multipart`
- **AI / RAG:** LangChain (`langchain-core`, `langchain-google-genai`), Sentence Transformers (`all-MiniLM-L6-v2`, lazy-loaded), ChromaDB (persistent local store)
- **Frontend:** Angular 21, TypeScript, Angular Material, RxJS, Reactive Forms, Vitest

## Prerequisites (Windows 10)

- Python 3.9+ (`py -3.9` on Windows if `python` points to the Microsoft Store alias)
- Node.js 24+ (or 20.19+ / 22.12+) and npm
- Optional for live AI features: a Google Gemini API key (`LLM_API_KEY`)

## Backend Setup & Run

```powershell
cd d:\CareerOS\backend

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

### Module 2 Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `UPLOAD_DIR` | `./data/uploads` | Local storage for uploaded resumes & documents (outside DB) |
| `MAX_UPLOAD_SIZE_MB` | `5` | Max upload size per file |
| `CHROMA_DIR` | `./data/chroma` | Persistent ChromaDB vector store path |
| `LLM_PROVIDER` | `gemini` | Active LLM provider adapter |
| `LLM_API_KEY` | *(empty)* | API key for the configured LLM provider (never logged or stored in DB) |
| `LLM_MODEL` | `gemini-2.5-flash` | Model name for structured generation |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Lightweight CPU Sentence Transformers model (lazy-loaded on first use) |

### Backend Tests

```powershell
cd d:\CareerOS\backend
.\.venv\Scripts\pytest.exe -v
```

## Frontend Setup & Run

```powershell
cd d:\CareerOS\frontend

# Install pinned dependencies
npm ci

# Start the dev server (default: http://localhost:4200)
npx ng serve
```

### Frontend Tests & Build

```powershell
cd d:\CareerOS\frontend
npx ng test --watch=false
npx ng build
```

## API Endpoints (`/api/v1`)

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
| `POST` | `/analyzer/resume-match` | Run evidence-based resume vs JD match and persist report |
| `GET` | `/analyzer/results` | List saved analysis reports (filterable by `analysis_type`, `job_application_id`) |
| `GET` | `/analyzer/results/{id}` | Retrieve a full analysis report |
| `POST` | `/analyzer/interview/questions` | Generate technical/behavioural/scenario/skill-gap questions and save session |
| `POST` | `/analyzer/interview/evaluate` | Evaluate an answer across all 5 PRD criteria and persist feedback |
| `GET` | `/analyzer/interview/sessions` | List saved interview practice sessions |
| `GET` | `/analyzer/interview/sessions/{id}` | Retrieve a session with its questions and evaluated answers |
| `POST` | `/analyzer/knowledge/query` | RAG Q&A over career documents with source citations and low-relevance refusal |

## Configuration, Privacy & Security Notes

- Never commit `.env` files or local data (`backend/data/` is gitignored).
- Extracted text sent to external LLM providers is disclosed via a banner in the `/analyzer` UI.
- Uploaded content and pasted job descriptions are wrapped in escaped `<untrusted_*>` delimiters to mitigate prompt injection.
- Document contents and API keys are never logged.
- Deleting a career document removes its DB record, disk file, and ChromaDB vectors.
- All automated tests use dummy data only.
