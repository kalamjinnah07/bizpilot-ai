# BizPilot API

## Setup

1. Copy `.env.example` to `.env` and replace only the local database values. `.env` is ignored by Git.
2. Create the empty database named by `DB_NAME`, for example: `CREATE DATABASE bizpilot_ai CHARACTER SET utf8mb4;`.
3. Install dependencies: `npm.cmd install`.
4. Create tables: `npm.cmd run db:setup`.
5. Add clearly labelled demo records: `npm.cmd run seed`.
6. Start the API: `npm.cmd run dev`.

The frontend origin defaults to `http://localhost:5173`; change `FRONTEND_URL` only when the frontend is served elsewhere.

## API

`GET /api/health` returns the service health and does not connect to MySQL, so it can be used for deployment checks.

## AI Assistant gateway (Phase 3.5)

The browser never talks to the Python AI service. These routes proxy to it:

- `GET /api/assistant/status` – whether the AI service is reachable.
- `POST /api/assistant/documents` – multipart field `file`: one PDF, up to `AI_UPLOAD_MAX_BYTES` (10 MB). Checked for extension, MIME type and `%PDF-` bytes, uploaded to Python, then indexed automatically.
- `POST /api/assistant/answer` – `{ "query": "...", "topK": 5 }`. Returns the answer, validated citations and provider information.

Configure `AI_SERVICE_URL` (default `http://127.0.0.1:8001`, the Python service's default port), `AI_SERVICE_TIMEOUT_MS` and `AI_UPLOAD_MAX_BYTES` in `backend/.env`. Keep the Python service bound to localhost. There is no authentication: all documents live in one shared demo workspace.

Run the gateway tests with `npm test` (Node's built-in runner; the Python service is mocked).
