# DocAnalyzer — Python & AI Backend Engineer Assessment

A Django REST Framework API that accepts a document (PDF / DOCX / TXT), extracts its text,
sends it to an LLM (Anthropic Claude or OpenAI), and returns a structured summary
(title, summary, keywords, language, word count). Authentication is disabled per spec.

## Table of Contents
- [Features](#features)
- [Architecture](#architecture)
- [Setup](#setup)
- [Environment Variables](#environment-variables)
- [Running the Project](#running-the-project)
- [API Reference](#api-reference)
- [Sample Requests](#sample-requests)
- [Error Handling](#error-handling)
- [Testing](#testing)
- [Docker](#docker)
- [Bonus Features Implemented](#bonus-features-implemented)
- [Project Structure](#project-structure)

## Features
- Upload PDF / DOCX / TXT documents via a REST endpoint
- Extracts text using PyPDF2 (with pdfplumber fallback for tricky PDFs), python-docx, and native file I/O
- Sends extracted text to an LLM and parses a strict structured JSON response
- Stores document metadata, extracted text, LLM output, and processing status in the database
- List + detail + retry + delete endpoints
- Graceful error handling for invalid files, empty documents, LLM/API failures, and malformed LLM JSON

## Architecture

```
Client
  │  POST /api/documents/upload/ (multipart file)
  ▼
DocumentUploadView ──► DocumentUploadSerializer (validates extension/size)
  │
  ▼
Document (DB row created, status=pending)
  │
  ▼
process_document()  ──►  extractors.py  (PDF/DOCX/TXT → plain text)
  │                          │
  │                          ▼
  │                     Document.extracted_text saved
  │
  ▼
  llm_service.py  (builds prompt from configurable template,
                    calls Anthropic/OpenAI with retry+backoff,
                    parses & validates JSON response)
  │
  ▼
Document marked completed (llm_title, llm_summary, llm_keywords, ...)
  or marked failed (error_message) if any step raises
```

If `USE_CELERY=True`, the same `process_document()` pipeline runs inside a
Celery task instead of inline in the request, and the upload endpoint
returns immediately with `status=pending` / HTTP 202.

## Setup

### 1. Clone & create a virtual environment
```bash
git clone <your-repo-url> docanalyzer
cd docanalyzer
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure environment variables
```bash
cp .env.example .env
# then edit .env and set at minimum:
#   GEMINI_API_KEY=...   (get one free at https://aistudio.google.com/apikey)
#
# LLM_PROVIDER defaults to "gemini". To use a different provider instead,
# set LLM_PROVIDER=anthropic (+ ANTHROPIC_API_KEY) or LLM_PROVIDER=openai
# (+ OPENAI_API_KEY).
```

### 4. Run migrations
```bash
python manage.py migrate
```

### 5. (Optional) Create a superuser to browse data in /admin/
```bash
python manage.py createsuperuser
```

### 6. Run the dev server
```bash
python manage.py runserver
```
The API is now available at `http://localhost:8000/api/`.

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `DEBUG` | Django debug mode | `True` |
| `SECRET_KEY` | Django secret key | dev key (change in prod) |
| `ALLOWED_HOSTS` | Comma-separated allowed hosts | `localhost,127.0.0.1` |
| `DB_ENGINE` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` | Database config | SQLite by default |
| `LLM_PROVIDER` | `gemini`, `anthropic`, or `openai` | `gemini` |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Gemini credentials/model | — |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | Anthropic credentials/model | — |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | OpenAI credentials/model | — |
| `LLM_TIMEOUT_SECONDS` | Per-request timeout | `30` |
| `LLM_MAX_RETRIES` | Retry attempts on transient failure | `3` |
| `LLM_RETRY_BACKOFF_SECONDS` | Base backoff (exponential) | `2` |
| `LLM_PROMPT_TEMPLATE_PATH` | Path to editable prompt file | `documents/prompts/analysis_prompt.txt` |
| `MAX_UPLOAD_SIZE_MB` | Max upload size | `10` |
| `USE_CELERY` | Process documents async via Celery | `False` |
| `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` | Redis connection | `redis://localhost:6379/0` |

See `.env.example` for the full annotated list.

## Running the Project

### Synchronous mode (default, simplest)
Just run the dev server — every upload is processed inline within the request:
```bash
python manage.py runserver
```

### Asynchronous mode (Celery bonus feature)
1. Set `USE_CELERY=True` in `.env`.
2. Start Redis (`redis-server`, or via Docker — see below).
3. In one terminal: `python manage.py runserver`
4. In another terminal: `celery -A docanalyzer worker --loglevel=info`

Uploads now return immediately (`202 Accepted`, `status: pending`) — poll
`GET /api/documents/<id>/` until `status` becomes `completed` or `failed`.

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/documents/upload/` | Upload a document (multipart, field name `file`) and process it |
| `GET` | `/api/documents/` | List all documents (paginated, `?status=` filter supported) |
| `GET` | `/api/documents/<id>/` | Get full details for a document |
| `POST` | `/api/documents/<id>/retry/` | Re-run extraction + LLM analysis |
| `DELETE` | `/api/documents/<id>/delete/` | Delete a document and its file |
| `GET` | `/api/health/` | Health check |

A ready-to-import Postman collection covering every endpoint is at `postman_collection.json`.

## Sample Requests

### Upload a document
```bash
curl -X POST http://localhost:8000/api/documents/upload/ \
  -F "file=@/path/to/resume.pdf"
```

**Response (201 Created):**
```json
{
  "id": 1,
  "original_filename": "resume.pdf",
  "file_type": "pdf",
  "file_size": 45210,
  "status": "completed",
  "error_message": "",
  "retry_count": 0,
  "extracted_text": "John Doe\nSoftware Engineer...",
  "llm_title": "Software Engineer Resume",
  "llm_summary": "A resume detailing 3 years of backend development experience...",
  "llm_keywords": ["Python", "Django", "REST API", "PostgreSQL"],
  "llm_language": "English",
  "llm_word_count": 512,
  "llm_raw_response": { "provider": "anthropic", "raw_text": "{...}" },
  "uploaded_at": "2026-08-17T10:00:00Z",
  "updated_at": "2026-08-17T10:00:05Z",
  "processing_started_at": "2026-08-17T10:00:01Z",
  "processed_at": "2026-08-17T10:00:05Z",
  "file_url": "http://localhost:8000/media/documents/2026/08/17/ab12cd34_resume.pdf"
}
```

### List documents
```bash
curl http://localhost:8000/api/documents/?status=completed
```

### Retry a failed document
```bash
curl -X POST http://localhost:8000/api/documents/1/retry/
```

## Error Handling

All error responses share one JSON envelope:
```json
{ "error": { "status_code": 400, "detail": "..." } }
```

Handled cases:
- **Invalid file type** (not pdf/docx/txt) → `400`
- **Empty file (0 bytes)** → `400`
- **Oversized file** (> `MAX_UPLOAD_SIZE_MB`) → `400`
- **Corrupted / unreadable / image-only documents** → document is still created but marked `status=failed` with `error_message` set (extraction happens after the row exists, so you can inspect what was attempted)
- **LLM API failures / timeouts** → automatic retry with exponential backoff (`LLM_MAX_RETRIES` attempts); if still failing, document is marked `failed`
- **Malformed / non-JSON LLM responses** → parsed defensively (strips markdown fences, extracts the first `{...}` block); if still unparseable, document is marked `failed`
- **Unknown document id** → `404`
- **Unhandled server errors** → caught centrally, logged with full traceback, `500` returned (no raw traceback ever leaks to the client)

## Testing

```bash
pytest
```

The suite covers:
- **Models** — status transitions (`mark_processing` / `mark_completed` / `mark_failed`), ordering, defaults
- **Extractors** — TXT (including encoding fallback), DOCX (paragraphs + tables), dispatch-by-type, error cases (empty/missing/unsupported)
- **LLM service** — JSON extraction/parsing tolerance, retry-on-timeout, no-retry-on-config-error, structured result shape
- **API** — upload (success, missing file, bad extension, empty file, LLM failure), list (+ status filter), detail (+404), retry, delete, health check

LLM calls are mocked in tests (`documents/tests/conftest.py`) so the suite runs
fully offline with no API key required.

## Docker

```bash
cp .env.example .env   # fill in your LLM API key
docker compose up --build
```

This starts three services:
- `web` — Django + Gunicorn on `:8000`
- `redis` — broker/result backend for Celery
- `celery_worker` — background worker (only does useful work if `USE_CELERY=True`)

The entrypoint script runs migrations and collects static files automatically on boot.

## Bonus Features Implemented

This project implements the following bonus enhancements (more than the required "any two"):

1. **Celery Background Processing** — toggle with `USE_CELERY`; see `documents/tasks.py` and `docker-compose.yml`.
2. **Docker Support** — `Dockerfile`, `docker-compose.yml`, `entrypoint.sh`.
3. **Unit Tests** — `documents/tests/` covering models, extractors, LLM service, and API endpoints.
4. **Retry Logic for LLM Calls** — exponential backoff in `documents/services/llm_service.py::_call_llm_with_retry`, configurable via `LLM_MAX_RETRIES` / `LLM_RETRY_BACKOFF_SECONDS` / `LLM_TIMEOUT_SECONDS`.
5. **Configurable Prompt Templates** — prompt lives in `documents/prompts/analysis_prompt.txt`, loaded at runtime via `LLM_PROMPT_TEMPLATE_PATH`, editable without touching code.
6. **Logging Middleware** — `documents/middleware.py::RequestLoggingMiddleware` logs every request's method/path/status/duration to console and `logs/requests.log`; application-level events (extraction/LLM steps) log to `logs/app.log`.

## Project Structure

```
docanalyzer/
├── docanalyzer/            # Project settings, urls, celery app
│   ├── settings.py
│   ├── urls.py
│   ├── celery.py
│   ├── wsgi.py / asgi.py
├── documents/               # Main app
│   ├── models.py            # Document model
│   ├── serializers.py       # Upload / List / Detail serializers
│   ├── views.py             # Upload / List / Detail / Retry / Delete views
│   ├── urls.py
│   ├── validators.py        # File extension/size/empty validators
│   ├── exceptions.py        # Central DRF exception handler
│   ├── middleware.py        # Request logging middleware
│   ├── tasks.py              # Celery task
│   ├── admin.py
│   ├── services/
│   │   ├── extractors.py    # PDF/DOCX/TXT text extraction
│   │   ├── llm_service.py   # LLM API calls, retry, JSON parsing
│   │   └── processing.py    # Orchestrates extraction → LLM → save
│   ├── prompts/
│   │   └── analysis_prompt.txt
│   ├── migrations/
│   └── tests/
│       ├── conftest.py
│       ├── test_models.py
│       ├── test_extractors.py
│       ├── test_llm_service.py
│       └── test_api.py
├── manage.py
├── requirements.txt
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── entrypoint.sh
├── pytest.ini
├── postman_collection.json
└── README.md
```
