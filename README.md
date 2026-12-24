# CareerOS AI

Personal career management platform built as a modular full-stack application (`backend/` + `frontend/`).  
*(“CareerOS AI” is a temporary internal display name, kept in a single config setting in each app: `backend/app/core/config.py` and `frontend/src/app/core/config/app-settings.ts`.)*

## Current Status

- **Module 1 — Career Dashboard:** Implemented (steps 1–9).
- **Module 2 — AI Career Analyzer:** Not started.
- **Module 3 — Career AI Agent:** Not started.

## Tech Stack (Module 1)

- **Backend:** Python 3.9+, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite, Pytest
- **Frontend:** Angular 21, TypeScript, Angular Material, RxJS, Reactive Forms, Vitest

## Prerequisites (Windows 10)

- Python 3.9+ (`py -3.9` on Windows if `python` points to the Microsoft Store alias)
- Node.js 24+ (or 20.19+ / 22.12+) and npm

## Backend Setup & Run

```powershell
cd d:\CareerOS\backend

# Create and populate the virtual environment (pre-built wheels avoid needing C++ Build Tools)
py -3.9 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-dev.txt

# Optional: copy .env.example to .env to override APP_DISPLAY_NAME, DATABASE_URL, CORS_ORIGINS
Copy-Item .env.example .env

# Run database migrations
.\.venv\Scripts\alembic.exe upgrade head

# Start the API server (default: http://127.0.0.1:8000, Swagger UI: /docs)
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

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

## Module 1 API Endpoints (`/api/v1`)

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/jobs` | List applications with `search`, `status`, `sort_order`, `page`, `page_size` |
| `POST` | `/jobs` | Create an application (records `created` history entry) |
| `GET` | `/jobs/{id}` | View application details and history |
| `PUT` | `/jobs/{id}` | Update application fields (records status/field history) |
| `DELETE` | `/jobs/{id}` | Delete an application and cascade its history |
| `GET` | `/dashboard/stats` | Total count, counts by status, upcoming interviews, recently added, AI activity slot |
| `GET` | `/dashboard/follow-ups` | Pending follow-ups ordered by date with `is_overdue` flag |

## Configuration & Security Notes

- Never commit `.env` files or local SQLite databases (`backend/data/` is gitignored).
- All tests use dummy data only.
- Application history logs field labels only (never raw job description or note text).
- Job descriptions and notes render strictly as plain text in the UI.
