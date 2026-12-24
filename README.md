# Subsplit

Full-stack starter with a Next.js frontend and a FastAPI backend.

## Structure

- `frontend/` — Next.js (App Router, TypeScript, Tailwind CSS)
- `backend/` — FastAPI (Python 3.12, managed with `uv`)

## Getting started

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Runs at http://localhost:3000.

### Backend

```bash
cd backend
uv sync
uv run backend
```

Runs at http://localhost:8000 (API docs at http://localhost:8000/docs).

Useful commands:

```bash
uv run pytest
uv run ruff check .
```
