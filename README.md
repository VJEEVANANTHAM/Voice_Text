# Interview Assistant API

Upload a resume, then use one of two independent conversations. In **answer** mode, send an interviewer's question to get a first-person draft. In **practice** mode, the assistant asks a question, assesses the candidate's reply and asks a follow-up. Review generated claims before using them.

## Run locally on Windows

Use Python 3.12 and PowerShell in the project root. Skip virtual environment creation if you already have one.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set `GEMINI_API_KEY` in `.env`. Existing key-only files work. Start one worker from the project root.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Start the React JavaScript frontend in a second terminal.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open the URL Vite prints (normally http://localhost:5173). Register, upload a resume and choose Live answers or Practice. The first upload may download the local MiniLM encoder. Use localhost or HTTPS for microphone access. Browser speech recognition may send audio to a browser service. Each final transcript is submitted automatically. Text replies appear after generation. For deployment, proxy /api/* to FastAPI with /api stripped and serve frontend/dist after npm run build.

## Accounts and usage

[Swagger UI](http://127.0.0.1:8000/docs) exposes POST /register and /login with JSON fields username and password. Enter the returned bearer token under Authorize. Logins expire after 24 hours or DELETE /logout. Each user can upload one active resume via POST /resumes. Delete it with DELETE /session before replacing it. Legacy anonymous session tokens cannot access account endpoints.

SQLite creates users, logins and daily_usage inside DATA_DIR/history.sqlite3 on startup. Passwords use salted scrypt hashes. GET /usage returns account totals and daily rows by UTC date. Deleting a resume retains usage. The Usage tab shows 7 or 30 days ending on a selectable date.

Set INPUT_USD_PER_MILLION, OUTPUT_USD_PER_MILLION and CACHE_USD_PER_MILLION in .env to the selected model's rates and restart. Input includes cached reads. Estimated USD equals (uncached input ? input rate + cached reads ? cache rate + output ? output rate) / 1,000,000. Missing rates for consumed tokens or missing metadata mark cost incomplete. Known costs retain the rates used at generation time. Counts cover successful web model responses including those blocked by output filtering. They exclude CLI activity, failed calls, retries without metadata and any additional provider fees.

## API limits

- Upload a text PDF (up to 20 pages), DOCX or UTF-8 TXT. Maximum file size is 5 MiB and extracted text must have 30–50,000 characters. Scans require OCR before upload.
- Chat accepts up to 2,000 characters per message. Omit `message` only to start practice. The response includes `mode`, `response` and zero-based `retrieved_chunks` for debugging. Retrieval matches are not verified citations.
- **GET /history** defaults to answer mode. Each mode retains the latest six exchanges in chronological order, including the practice starter. **DELETE /session** removes both histories and indexed chunks and keeps the account signed in.
- HTTP 401 indicates a missing or invalid session, 413 a size limit, 415 an unsupported format and 422 invalid input. A 502 indicates blocked model output. For 503 check model downloads, storage permissions, provider access and server logs.

## Providers

Use `LLM_PROVIDER=gemini` and `GEMINI_MODEL=gemini-3.5-flash` for development. For the requested GPT-6.2 deployment set these values in the server environment and restart.

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=replace-with-your-key
OPENAI_MODEL=gpt-6.2-sol
```

Confirm access in the [OpenAI model catalog](https://developers.openai.com/api/docs/models) or [Gemini model catalog](https://ai.google.dev/gemini-api/docs/models). Model IDs are configurable. Switching providers keeps the local vector index and history, so the new provider can receive earlier turns. Obtain consent before switching or start new sessions.

## Backend layout and data flow

| File | Responsibility |
| --- | --- |
| backend/main.py | FastAPI routes, bearer authentication and request validation |
| backend/rag/ingestion.py | Extract text, check content, split with LangChain into 600-character chunks with 90-character overlap, embed locally and store in ChromaDB |
| backend/rag/query.py | Embed the latest input with recent context, filter by session, retrieve up to four chunks, build LangChain messages and call the model |
| backend/providers.py | Cached Gemini, OpenAI and local embedding clients |
| backend/guards.py | Normalize text, mask likely contact details, reject common injection and credential patterns and limit output length |
| backend/storage.py | Persistent ChromaDB index, SQLite histories and per-process locking |
| tests/test_backend.py | API tests using a real temporary Chroma store |

The original `main.py` microphone CLI and `pdf_extra.py` experiment are separate from the HTTP service. The API takes text turns. It does not record or transcribe audio.

## Privacy and deployment

The application retains extracted chunks and conversation text under `DATA_DIR` (default `./data`). It does not archive uploaded files. Tokens are stored as SHA-256 digests. The selected provider receives retrieved text, recent turns and the current message. Guardrails are heuristic. They can miss personal information, prompt injection and fabricated claims. Review and redact resumes before upload.

This is a single-process backend for local testing. Before exposing it publicly, restrict public registration, enforce rate and request-size limits before multipart parsing, isolate document parsing, configure HTTPS, encrypt storage and define retention and backup deletion policies. A bearer token grants full session access. The embedded stores lack cross-store transactions and multi-worker coordination. Use a shared database, Chroma server and distributed locking for multiple workers.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
# Optional integration run with the actual local encoder
$env:TEST_MINILM='1'
.\.venv\Scripts\python.exe -m pytest -q
```

Both runs use simulated chat replies and incur no LLM charges. The default run also substitutes a deterministic encoder.
