import assert from 'node:assert/strict'
import http from 'node:http'
import type { AddressInfo } from 'node:net'
import { after, before, beforeEach, describe, test } from 'node:test'

// A stand-in for the Python service. No database and no real AI service are used.
interface Call { method: string; url: string; body: Buffer }
let calls: Call[] = []
let handler: (req: http.IncomingMessage, res: http.ServerResponse, call: Call) => void = () => undefined
const SECRET_URL_PART = 'internal-python-host'

const python = http.createServer((req, res) => {
  const chunks: Buffer[] = []
  req.on('data', (c: Buffer) => chunks.push(c))
  req.on('end', () => {
    const call = { method: req.method ?? '', url: req.url ?? '', body: Buffer.concat(chunks) }
    calls.push(call)
    handler(req, res, call)
  })
})
const json = (res: http.ServerResponse, status: number, body: unknown) => { res.writeHead(status, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(body)) }

const ANSWER = {
  query: 'q', status: 'answered', answer: 'Refunds within fourteen days [S1].', message: null, reason: null,
  citations: [{ marker: 'S1', document_name: 'handbook.pdf', document_id: 'doc-12345678', page_number: 2, chunk_index: 1, start_offset: 0, end_offset: 10, excerpt: 'Refund policy', secret_path: 'C:\\data\\x' }],
  retrieval: { embedding_model: 'hash', top_k: 5, min_score: 0.1, retrieved: 2, relevant: 1, sources: [] },
  generation: { provider: 'fake-extractive', model: 'fake-extractive-v1', is_generative_ai: false, llm_called: true, notice: 'Offline stand-in, not an AI model.' },
}
const happyPython: typeof handler = (_req, res, call) => {
  if (call.url === '/api/v1/documents') return json(res, 201, { document_id: 'doc-12345678', filename: 'handbook.pdf', page_count: 2, sha256: 'abc', workspace_id: 'demo' })
  if (call.url.endsWith('/index')) return json(res, 200, { document_id: 'doc-12345678', status: 'indexed', chunk_count: 3 })
  if (call.url === '/api/v1/rag/answer') return json(res, 200, ANSWER)
  if (call.url === '/health') return json(res, 200, { status: 'ok' })
  json(res, 404, {})
}

interface AnswerData { status: string; answer: string | null; citations: unknown[]; generation: { isGenerativeAi: boolean; notice: string | null } }
let base = ''
let server: http.Server
const pdfBytes = (extra = '') => Buffer.from(`%PDF-1.4\n${extra}\n%%EOF`)
const pdfForm = (content: Buffer | string = pdfBytes(), name = 'handbook.pdf', type = 'application/pdf') => {
  const form = new FormData()
  form.append('file', new Blob([content as BlobPart], { type }), name)
  return form
}
const upload = (form: FormData) => fetch(`${base}/api/assistant/documents`, { method: 'POST', body: form })
const ask = (body: unknown) => fetch(`${base}/api/assistant/answer`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

before(async () => {
  await new Promise<void>((resolve) => python.listen(0, '127.0.0.1', resolve))
  process.env.AI_SERVICE_URL = `http://127.0.0.1:${(python.address() as AddressInfo).port}`
  process.env.AI_SERVICE_TIMEOUT_MS = '1500'
  process.env.AI_UPLOAD_MAX_BYTES = '4096'
  const { app } = await import('../src/app.js')
  server = app.listen(0, '127.0.0.1')
  await new Promise<void>((resolve) => server.once('listening', resolve))
  base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`
})
after(() => { server.close(); python.close(); python.closeAllConnections() })
beforeEach(() => { calls = []; handler = happyPython })

describe('POST /api/assistant/documents', () => {
  test('uploads, then indexes automatically, and returns a whitelisted summary', async () => {
    const response = await upload(pdfForm())
    assert.equal(response.status, 201)
    const body = await response.json() as { success: boolean; data: Record<string, unknown> }
    assert.deepEqual(body.data, { documentId: 'doc-12345678', filename: 'handbook.pdf', pageCount: 2, chunkCount: 3, status: 'indexed' })
    assert.deepEqual(calls.map((c) => `${c.method} ${c.url}`), ['POST /api/v1/documents', 'POST /api/v1/documents/doc-12345678/index'])
    assert.ok(!JSON.stringify(body).includes('sha256'))
  })

  test('rejects a wrong extension, MIME type, fake PDF bytes, empty files and oversize files without calling Python', async () => {
    const cases: [string, FormData, number][] = [
      ['extension', pdfForm(pdfBytes(), 'notes.txt'), 415],
      ['mime', pdfForm(pdfBytes(), 'a.pdf', 'text/plain'), 415],
      ['magic bytes', pdfForm('MZ not a pdf'), 400],
      ['empty', pdfForm(Buffer.alloc(0)), 400],
      ['too large', pdfForm(pdfBytes('x'.repeat(5000))), 413],
    ]
    for (const [label, form, status] of cases) {
      const response = await upload(form)
      assert.equal(response.status, status, label)
      assert.equal(((await response.json()) as { success: boolean }).success, false, label)
    }
    assert.equal(calls.length, 0)
  })

  test('rejects a missing file, extra fields and multiple files', async () => {
    assert.equal((await upload(new FormData())).status, 400)
    const extra = pdfForm(); extra.append('note', 'hi')
    assert.equal((await upload(extra)).status, 400)
    const two = pdfForm(); two.append('file', new Blob([pdfBytes()], { type: 'application/pdf' }), 'b.pdf')
    assert.equal((await upload(two)).status, 400)
    assert.equal(calls.length, 0)
  })

  test('a PDF that Python rejects returns a clear 400', async () => {
    handler = (_req, res) => json(res, 422, { detail: { code: 'invalid_pdf', message: 'The PDF is encrypted.' } })
    const response = await upload(pdfForm())
    assert.equal(response.status, 400)
    assert.equal(((await response.json()) as { error: { message: string } }).error.message, 'The PDF is encrypted.')
  })

  test('Python errors and stack text never reach the client', async () => {
    handler = (_req, res) => json(res, 500, { detail: `Traceback C:\\secret\\${SECRET_URL_PART} password=hunter2` })
    const response = await upload(pdfForm())
    const text = await response.text()
    assert.equal(response.status, 503)
    assert.ok(!text.includes('Traceback') && !text.includes('hunter2') && !text.includes(SECRET_URL_PART) && !text.includes('127.0.0.1'))
  })

  test('uploading a duplicate document returns a clear 409', async () => {
    handler = (_req, res) => json(res, 409, { detail: { code: 'duplicate', message: 'This document has already been uploaded.' } })
    const response = await upload(pdfForm())
    assert.equal(response.status, 409)
    assert.equal(((await response.json()) as { error: { message: string } }).error.message, 'This document has already been uploaded.')
    assert.equal(calls.length, 1) // no indexing attempt after a duplicate
  })

  test('an incompatible index (409 while indexing) is reported as such, not as a duplicate', async () => {
    handler = (req, res, call) => (call.url.endsWith('/index') ? json(res, 409, { detail: { code: 'embedding_model_mismatch', message: 'x' } }) : happyPython(req, res, call))
    const response = await upload(pdfForm())
    assert.equal(response.status, 409)
    assert.match(((await response.json()) as { error: { message: string } }).error.message, /index is incompatible/)
  })

  test('an indexing failure after a successful upload is reported, not hidden', async () => {
    handler = (req, res, call) => (call.url.endsWith('/index') ? json(res, 503, { detail: { code: 'embedding_unavailable', message: 'x' } }) : happyPython(req, res, call))
    assert.equal((await upload(pdfForm())).status, 503)
  })
})

describe('POST /api/assistant/answer', () => {
  test('returns the answer with whitelisted camelCase citations and the provider notice', async () => {
    const response = await ask({ query: '  How many refund days?  ', topK: 3 })
    assert.equal(response.status, 200)
    const { data } = await response.json() as { data: AnswerData }
    assert.equal(data.status, 'answered')
    assert.deepEqual(data.citations, [{ marker: 'S1', documentName: 'handbook.pdf', documentId: 'doc-12345678', pageNumber: 2, chunkIndex: 1, excerpt: 'Refund policy' }])
    assert.equal(data.generation.isGenerativeAi, false)
    assert.equal(data.generation.notice, 'Offline stand-in, not an AI model.')
    assert.ok(!JSON.stringify(data).includes('secret_path'))
    assert.deepEqual(JSON.parse(calls[0].body.toString()), { query: 'How many refund days?', top_k: 3 })
  })

  test('passes insufficient_context through without inventing an answer', async () => {
    handler = (_req, res) => json(res, 200, { ...ANSWER, status: 'insufficient_context', answer: null, message: 'Not enough information.', reason: 'no_relevant_sources', citations: [] })
    const { data } = await (await ask({ query: 'capital of France?' })).json() as { data: AnswerData }
    assert.equal(data.status, 'insufficient_context')
    assert.equal(data.answer, null)
    assert.deepEqual(data.citations, [])
  })

  test('validates the request before contacting Python', async () => {
    for (const body of [{}, { query: '' }, { query: '   ' }, { query: 'x'.repeat(501) }, { query: 5 }, { query: 'ok', topK: 0 }, { query: 'ok', topK: 11 }, { query: 'ok', topK: 'a' }, { query: 'ok', extra: true }]) {
      assert.equal((await ask(body)).status, 400, JSON.stringify(body).slice(0, 40))
    }
    assert.equal(calls.length, 0)
  })

  test('malformed JSON is a 400, not a 500', async () => {
    const response = await fetch(`${base}/api/assistant/answer`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{bad' })
    assert.equal(response.status, 400)
  })

  test('a malformed Python reply is a safe 502, not fabricated output', async () => {
    handler = (_req, res) => json(res, 200, { status: 'answered', answer: 'x' })
    assert.equal((await ask({ query: 'hello' })).status, 502)
  })

  test('Python provider failure (502) and errors (500) map to safe statuses', async () => {
    handler = (_req, res) => json(res, 502, { detail: { code: 'llm_failed', message: 'x' } })
    assert.equal((await ask({ query: 'hello' })).status, 502)
    handler = (_req, res) => json(res, 503, { detail: { code: 'llm_unavailable', message: 'x' } })
    assert.equal((await ask({ query: 'hello' })).status, 503)
  })

  test('an incompatible index (409) on answer is reported as incompatible', async () => {
    handler = (_req, res) => json(res, 409, { detail: { code: 'embedding_model_mismatch', message: 'x' } })
    const response = await ask({ query: 'hello' })
    assert.equal(response.status, 409)
    assert.match(((await response.json()) as { error: { message: string } }).error.message, /index is incompatible/)
  })

  test('a slow Python service times out as a 503', async () => {
    handler = () => undefined // never responds
    const started = Date.now()
    const response = await ask({ query: 'hello' })
    assert.equal(response.status, 503)
    assert.ok(Date.now() - started < 5000)
  })
})

describe('Python service unavailable', () => {
  test('connection refused gives a generic 503 with no internal URL', async () => {
    const dead = http.createServer(); await new Promise<void>((r) => dead.listen(0, '127.0.0.1', r))
    const port = (dead.address() as AddressInfo).port
    await new Promise((r) => dead.close(r))
    const { env } = await import('../src/config/env.js')
    const previous = env.AI_SERVICE_URL
    env.AI_SERVICE_URL = `http://127.0.0.1:${port}`
    try {
      for (const response of [await ask({ query: 'hello' }), await upload(pdfForm())]) {
        const text = await response.text()
        assert.equal(response.status, 503)
        assert.ok(!text.includes(String(port)) && !text.includes('127.0.0.1') && !text.includes('ECONNREFUSED'))
      }
      const status = await (await fetch(`${base}/api/assistant/status`)).json() as { data: { available: boolean } }
      assert.equal(status.data.available, false)
    } finally {
      env.AI_SERVICE_URL = previous
    }
  })

  test('status reports available when Python is healthy', async () => {
    const status = await (await fetch(`${base}/api/assistant/status`)).json() as { data: { available: boolean } }
    assert.equal(status.data.available, true)
  })
})

describe('existing API is unaffected', () => {
  test('the health route and unknown routes still behave', async () => {
    assert.equal((await fetch(`${base}/api/health`)).status, 200)
    assert.equal((await fetch(`${base}/api/nope`)).status, 404)
  })
})
