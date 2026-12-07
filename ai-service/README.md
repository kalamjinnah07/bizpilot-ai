# BizPilot AI Service

An independent FastAPI service providing health checks and a read-only SQL business-intelligence foundation. It does not accept or execute model-generated SQL and does not provide AI-generated answers.

## Requirements

- Python 3.10 or newer

## Create an environment and install dependencies

From PowerShell:

```powershell
Set-Location C:\xampp\htdocs\bizpilot-ai\ai-service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Dependencies are installed in the project-local virtual environment, not globally.

## Configure and run

The service reads settings from process environment variables. `.env.example` lists the supported names and contains no credentials. Configure the database with a dedicated MariaDB account granted `SELECT` access only. For example, in PowerShell:

```powershell
$env:SERVICE_NAME = "BizPilot AI Service"
$env:SERVICE_HOST = "127.0.0.1"
$env:SERVICE_PORT = "8001"
$env:LOG_LEVEL = "info"
$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "3306"
$env:DB_NAME = "bizpilot_ai"
$env:DB_READONLY_USER = "<read-only database user>"
$env:DB_READONLY_PASSWORD = "<read-only database password>"
python -m app.main
```

Database credentials are never included in API responses or application logs. The SQL endpoint accepts only an approved query identifier; it does not accept SQL text or query parameters.

The service listens on `http://127.0.0.1:8001` by default. Health checks are available at:

- `GET /health`
- `GET /api/v1/health`
- `GET /api/v1/health/db` runs `SELECT 1` with the read-only account and returns `{"status": "ok" | "not_configured" | "unavailable"}` (HTTP 503 unless `ok`). It never returns driver errors or credentials.

The service refuses to start a database connection if `DB_READONLY_USER` or `DB_READONLY_PASSWORD` is empty, or if the user is `root`. Connections set `SESSION TRANSACTION READ ONLY` as defense in depth. Optional live tests (`tests/test_db_connection.py`) run only when both variables are set.

Both endpoints return the service status and configured service name. Interactive API documentation is available at `/docs`.

## Approved SQL queries

`POST /api/v1/sql/query` accepts a JSON body containing one `query_id`:

```json
{"query_id": "pending_invoices"}
```

Approved identifiers and status rules:

- `total_customers`: counts rows in `customers`.
- `pending_invoices`: counts invoices with `status = 'pending'` and no `paid_at`, and returns their summed amount.
- `overdue_invoices`: counts and sums unpaid invoices whose due date is before the current MariaDB date and whose status is `draft`, `pending`, or `overdue`.
- `completed_tasks`: counts tasks with `status = 'completed'`.
- `pending_tasks`: counts tasks with `status = 'todo'` or `status = 'in_progress'`.

The existing schema has no soft-delete columns, so no rows can be filtered by a deleted flag. Invoice amounts are aggregated as stored, matching the existing dashboard aggregate behavior.

Each successful response contains `query_id`, `data`, and `execution_status`. Unknown identifiers are rejected. The database connection module also provides `check_database_connection()` for a read-only `SELECT 1` connectivity check.

With the required database environment variables configured, check connectivity from the service directory without changing records:

```powershell
python -c "from app.db.connection import check_database_connection; print('connected' if check_database_connection() else 'unavailable')"
```

## Run tests

With the virtual environment active:

```powershell
python -m pytest
```

The SQLAlchemy/PyMySQL tests use mocked query results and do not require a live database.

## RAG document intelligence (Phase 3.0: foundations only)

RAG ("open-book answers") finds the most relevant pages of uploaded documents and answers using only those pages, citing document name and page. Phase 3.0 adds the building blocks only. There is **no PDF upload, SQLite storage, vector search or orchestration yet**, and no RAG endpoints.

Design principles:

- **Separate from SQL Intelligence.** `app/rag` never imports `app/sql` or `app/db` and never opens a MariaDB connection. A later orchestrator will be the only place where SQL and RAG meet.
- **No vendor lock-in.** Embeddings (`EmbeddingProvider`) and answer generation (`LLMProvider`) are separate interfaces so each can use a different vendor.
- **Offline by default.** `HashEmbeddingProvider` (deterministic, no download) and `FakeLLM` need no API key. `fastembed` is intentionally not installed yet; it will be added as an optional extra after a Python 3.14 compatibility check.
- **Local first.** `RAG_ALLOW_EXTERNAL_PROVIDERS=false` by default, so no document text leaves the machine.

Layout:

```
app/rag/
  embeddings/  base.py (EmbeddingProvider), hash_provider.py (HashEmbeddingProvider)
  llm.py       LLMProvider, FakeLLM
  ingestion/   (Phase 3.1-3.2: validation, storage, extraction, chunking)
  store/       (Phase 3.3: SQLite metadata, keyword and vector search)
```

Settings (all optional, see `.env.example`): `RAG_DATA_DIR`, `RAG_EMBEDDING_PROVIDER` (`hash`), `RAG_EMBEDDING_DIMENSION`, `RAG_LLM_PROVIDER` (`fake`), `RAG_ALLOW_EXTERNAL_PROVIDERS`, `RAG_MAX_UPLOAD_BYTES`, `RAG_MAX_PAGES`, `RAG_CHUNK_SIZE`, `RAG_CHUNK_OVERLAP`, `RAG_TOP_K`, `RAG_MIN_SCORE`. Runtime data is written under `data/`, which is git-ignored.

Planned phases: 3.1 upload and validation, 3.2 extraction and chunking, 3.3 embeddings, SQLite index and hybrid search, 3.4 access control and deletion, 3.5 cited answers, 3.6 hybrid SQL + RAG orchestrator.

### Phase 3.1: PDF upload, validation and safe storage

`POST /api/v1/documents` accepts one multipart field named `file`. Success returns `201` with `document_id`, display `filename`, `size_bytes`, `page_count`, `sha256`, `status`, `workspace_id` and `created_at`. No filesystem path is ever returned.

```powershell
curl.exe -F "file=@report.pdf;type=application/pdf" http://127.0.0.1:8001/api/v1/documents
```

Rules (limits come from `RAG_MAX_UPLOAD_BYTES`, default 10 MB, and `RAG_MAX_PAGES`, default 200):

| Rejection | HTTP | `detail.code` |
|---|---|---|
| Not `.pdf`, or first bytes are not `%PDF-` (Content-Type is ignored) | 415 | `unsupported_type` |
| Empty file | 422 | `empty_file` |
| Over the size limit | 413 | `too_large` |
| Unparseable or truncated PDF | 422 | `malformed_pdf` |
| Encrypted / password-protected | 422 | `encrypted_pdf` |
| Too many pages | 422 | `too_many_pages` |
| Catalog-level JavaScript, Launch action, additional actions or embedded files | 422 | `unsupported_pdf` |
| Same SHA-256 already uploaded by the same owner | 409 | `duplicate` (includes `existing_document_id`) |

Safety design:

- Files are stored as `<RAG_DATA_DIR>/uploads/<random-uuid>.pdf` (relative `RAG_DATA_DIR` resolves inside `ai-service/`). The original filename is sanitised for display only and never touches the filesystem. `data/` is git-ignored and is not served statically.
- The body is streamed in 64 KB chunks to a temporary `.part` file with the size limit enforced while reading. A small ASGI middleware also cuts oversized requests off early, because Starlette would otherwise spool the whole body before the handler runs.
- Temporary and committed files are removed if validation, storage, the repository or the client connection fails.
- PDFs are parsed with `pypdf` for validation only. Nothing is executed, rendered or text-extracted in this phase.

Limitations (prototype):

- **No authentication.** Every upload belongs to one documented demo identity (`demo-user` / `demo-workspace`, see `app/rag/access.py`). There is no per-user isolation; this is not multi-user security.
- Document metadata lives in an in-memory repository, so it is lost on restart while files remain on disk, and duplicate detection resets. SQLite arrives in Phase 3.3.
- Parsing runs in-process (bounded by the size and page limits) rather than in a sandboxed child process. Active-content checks cover the document catalog only, not per-page actions.
- Orphaned `.part` files from a hard process kill are not swept yet.
- There are no list, get or delete endpoints yet.

### Phase 3.2: PDF text extraction and page-aware chunking

`GET /api/v1/documents/{document_id}/text` extracts and chunks an already-uploaded PDF **on demand** and returns what the later indexing phases will consume. It is read-only: nothing is stored, and the uploaded file is never modified. Query parameters: `include_text` (default `false`; adds page and chunk text) and `page` (one-based; limits `pages` and `chunks` to that page, while `summary` still covers the whole document).

The response contains `document` (the upload metadata, no filesystem paths), `summary` (`pages_total`, `pages_with_text`, `pages_needing_ocr`, `pages_failed`, `chunk_count`, `ocr_performed: false`), the effective `chunk_size` / `chunk_overlap`, a `pages` list (`page_number`, `status` of `ok`, `needs_ocr` or `error`, `char_count`, `chunk_count`) and a `chunks` list (`document_id`, `chunk_index`, `page_number`, `start_offset`, `end_offset`, `char_count`).

Behaviour:

- **Extraction** uses `pypdf` through a `PdfExtractor` interface (`PypdfExtractor`). Pages are extracted separately and numbered from 1, exactly as in a PDF viewer.
- **Normalisation** applies NFC, removes control characters, soft hyphens and zero-width spaces (joiners are kept for scripts that need them), collapses runs of spaces, keeps line breaks, and turns runs of blank lines into one paragraph break.
- **No usable text**: a page with fewer than 3 letters or digits is marked `needs_ocr` and produces no chunks. **OCR is not implemented.** A page whose extraction raised an error is marked `error`; other pages are unaffected.
- **Chunking** uses `RAG_CHUNK_SIZE` and `RAG_CHUNK_OVERLAP`. Each page is chunked on its own, so a chunk never spans two pages. Splits prefer paragraph breaks, then sentence ends (including CJK and Devanagari full stops), then lines, then words, with a hard cut as a last resort that keeps combining marks attached to their letter. Overlap starts at a word boundary where possible. `text == page_text[start_offset:end_offset]` always holds, offsets are character positions in that page's normalised text, and `chunk_index` is sequential across the document.
- **Safety**: the file is located only through the server-generated `<uuid>.pdf` name, and its SHA-256 is re-checked against the value recorded at upload, so a changed file is refused. Extraction has per-page (500k) and per-document (5M) character caps.

| Situation | HTTP | `detail.code` |
|---|---|---|
| Unknown id, or a document owned by another identity | 404 | `not_found` |
| `page` beyond the document | 404 | `page_not_found` |
| File missing from storage, or changed since upload | 410 | `file_unavailable` |
| Unreadable PDF or extraction failure | 422 | `extraction_failed` |

Limitations: results are recomputed on every request (nothing is cached or persisted), scanned pages are only flagged, the demo-workspace limitation from Phase 3.1 still applies (there is no real per-user isolation), and extraction runs in-process rather than in a sandboxed child process. Text order follows pypdf's reading order, which can be imperfect for multi-column layouts and tables.

## Phase 3.3: persistent SQLite index, embeddings and hybrid retrieval

Documents, extracted pages, chunks, keyword index and vectors now live in one local SQLite file, `<RAG_DATA_DIR>/rag.sqlite3` (default `ai-service/data/`, git-ignored). **Nothing is stored in MariaDB**, and `app/rag` still never imports `app/sql` or `app/db`. Document metadata therefore survives restarts (this replaces the Phase 3.1 in-memory repository).

New endpoints (all under `/api/v1`, all using the single demo identity):

| Endpoint | Purpose |
|---|---|
| `POST /documents/{id}/index?force=false` | Extract, chunk, embed and store a document. Safe to repeat: an unchanged document returns `already_indexed`; `force=true` rebuilds it in place without duplicates. |
| `POST /rag/search` | Body `{"query", "top_k"?, "min_score"?}`. Returns ranked passages with `document_name`, `document_id`, `page_number`, `chunk_index`, offsets, `text`, the fused `score`, and the separate `vector_score` / `keyword_score` and ranks. **Retrieval only: no answer is generated and no LLM is called.** |
| `DELETE /documents/{id}` | Removes the document, pages, chunks, keyword entries, vectors and the stored file. Deleted documents can never appear in search. |

How retrieval works:

1. **Keyword search** uses SQLite FTS5 (BM25, accent- and case-insensitive). The query is reduced to quoted word tokens, so FTS operators in user input have no effect. Chinese/Japanese text without spaces is tokenised poorly by FTS5; the vector side is what covers it.
2. **Vector search** computes exact cosine similarity with NumPy in bounded batches, behind a `VectorStore` interface (`app/rag/store/vector_base.py`). The SQLite implementation is brute force, which is fine for tens of thousands of chunks.
3. **Reciprocal Rank Fusion** merges the two rankings: `score = sum(1 / (rrf_k + rank))`, `rrf_k = 60`. `top_k` and `min_score` apply as described below.
4. **Access control**: owner and workspace are filtered inside every SQL query (keyword, vector and the final text lookup). This is still the prototype demo identity, not real multi-user security.

`top_k` defaults to `RAG_TOP_K`. `min_score` (default `RAG_MIN_SCORE`) is a **cosine floor on vector candidates before fusion**; keyword matches are not filtered by it because they already need real term matches. The RRF `score` is only meaningful for ordering. Cosine values depend on the model, so tune `min_score` per model (for example, `bge` models score unrelated text far above 0.1).

Embedding model safety: the first indexed chunk locks the index to one `model_id` and dimension (stored in `index_meta`, and with every vector). Indexing or searching with a different model or dimension is refused (HTTP 409 on search, `embedding_model_mismatch` on indexing) rather than mixing vectors, and a refused re-index leaves the old index untouched. To switch models deliberately, call `SqliteChunkIndex.reset_index()` and re-index every document (there is no endpoint for that yet).

### Embedding providers: read this honestly

- **`hash` (default)** is `HashEmbeddingProvider`, a deterministic bag-of-words hashing trick for tests and demos. **It is not semantic**: it only recognises shared words, so it cannot match synonyms or paraphrases. Hybrid retrieval with it behaves like keyword search plus a word-overlap score. Do not present its results as semantic search.
- **`fastembed`** (`RAG_EMBEDDING_PROVIDER=fastembed`) is a local ONNX model through `FastEmbedProvider`: no API key, no external API. Default model `BAAI/bge-small-en-v1.5` (384 dimensions, about 67 MB, English). A multilingual option is `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` via `RAG_FASTEMBED_MODEL` (larger download). The model is downloaded once from the Hugging Face hub into `<RAG_DATA_DIR>/models` and **only when `RAG_ALLOW_MODEL_DOWNLOAD=true`**; otherwise only cached files are used. `RAG_ALLOW_EXTERNAL_PROVIDERS` stays `false`; no paid or remote embedding API is implemented.

**FastEmbed status on the development machine: blocked, not usable.** `fastembed` 0.9.1 and all its dependencies have Python 3.14 binary wheels and install without conflicts, but `import onnxruntime` fails on this machine (Windows 10 build 18363, Visual C++ runtime 14.29): version 1.32.0 crashes the interpreter with a segmentation fault, and 1.24.4 / 1.25.1 fail with "DLL initialization routine failed". A newer Microsoft Visual C++ Redistributable is the likely, but untested, fix. The packages were therefore uninstalled again; the environment is exactly the Phase 3.2 one. The adapter is written and unit-tested against a fake `TextEmbedding`, but **it has never run against the real library or model here**. To avoid a native crash taking the API down, the adapter first runs `python -c "import onnxruntime"` in a child process and reports a safe `503 embedding_unavailable` if that fails; uploads, text inspection and keyword-free operations keep working. To try it on a healthy machine: `pip install -r requirements-fastembed.txt`, then set `RAG_EMBEDDING_PROVIDER=fastembed` and `RAG_ALLOW_MODEL_DOWNLOAD=true` for the first run.

### Tests and limitations

All Phase 3.3 tests use temporary SQLite files and the hash embedder; none call the network. Limitations: brute-force vector search (no approximate index), recomputation on `force` only, no endpoint to list documents or reset the index, no concurrency lock around simultaneous indexing of the same document (the final state is still consistent), FTS5 tokenisation is weak for unspaced CJK, and the real FastEmbed path is unverified (see above).

## Phase 3.4: answer generation with verified citations

`POST /api/v1/rag/answer` with `{"query": "...", "top_k": 5}` (`top_k` 1-20, optional `min_score`).

Pipeline: hybrid retrieval, then a relevance gate, then the model, then citation validation.

- **Status** is `answered`, `insufficient_context` or `rejected`.
  - `insufficient_context`: nothing relevant was retrieved. The model is **not called**.
  - `rejected`: the model's draft failed validation and is withheld. `reason` is one of `empty_answer`,
    `answer_too_long`, `invalid_citations`, `no_citations`, `unverified_page_reference`,
    `unverified_source_reference`.
- **Citations** (document name, document ID, page number, chunk index, offsets, excerpt) are built from the
  retrieved chunks. Model text is only used to learn which `[S#]` markers were used, and unknown markers are rejected.
- **Response** also carries `retrieval` (counts, sources, scores, term coverage) and `generation`
  (provider, model, `is_generative_ai`, `llm_called`, notice).
- Document text is HTML-escaped inside `<source>` blocks and fake `[S#]` markers are neutralised, so a document
  cannot close a block or forge a source. The system prompt tells the model to treat sources as untrusted.

### Providers (be honest about what is real)

- Default `RAG_LLM_PROVIDER=fake` uses `ExtractiveFakeLLM`: it quotes the best-matching sentence from the
  sources. **It is not an AI model**; responses say so in `generation.notice`.
- `RAG_LLM_PROVIDER=openai_compatible` uses any `/chat/completions` server (Ollama, LM Studio, vLLM, hosted).
  Set `RAG_LLM_BASE_URL`, `RAG_LLM_MODEL` and, if needed, `RAG_LLM_API_KEY` (never logged). Non-loopback hosts
  need `RAG_ALLOW_EXTERNAL_PROVIDERS=true`. **This adapter was tested only against mocked HTTP; it has never
  been run against a real LLM.**
- Limits: `RAG_ANSWER_MAX_CHARS`, `RAG_ANSWER_MAX_CONTEXT_CHARS`, `RAG_ANSWER_MAX_SOURCES`,
  `RAG_ANSWER_MIN_TERM_COVERAGE`, `RAG_ANSWER_MIN_VECTOR_SCORE`, `RAG_LLM_TIMEOUT_SECONDS`, `RAG_LLM_MAX_TOKENS`.

### Limitations

- The relevance gate is a lexical heuristic. "Who is the CEO of Nova Labs?" can pass if "Nova Labs" appears in a
  document that never names a CEO. With a real model, the `INSUFFICIENT_CONTEXT` instruction is the second defence.
- Validation proves citations point at retrieved chunks. It does not prove the prose is factually true.
- With `HashEmbeddingProvider` the vector side is not semantic; FastEmbed is unavailable on this machine.
