import { z } from 'zod'
import { env } from '../config/env.js'
import { ApiError } from '../errors/ApiError.js'

const UNAVAILABLE = 'The AI service is not available right now. Please try again later.'
const DOCUMENT_ID = /^[A-Za-z0-9-]{8,64}$/

const pythonUpload = z.object({ document_id: z.string().regex(DOCUMENT_ID), filename: z.string(), page_count: z.number().int() })
const pythonIndex = z.object({ chunk_count: z.number().int() })
const pythonAnswer = z.object({
  status: z.enum(['answered', 'insufficient_context', 'rejected']),
  answer: z.string().nullable(),
  message: z.string().nullable(),
  reason: z.string().nullable(),
  citations: z.array(z.object({
    marker: z.string(), document_name: z.string(), document_id: z.string(), page_number: z.number().int(),
    chunk_index: z.number().int(), excerpt: z.string(),
  })),
  retrieval: z.object({ retrieved: z.number().int(), relevant: z.number().int() }),
  generation: z.object({ provider: z.string(), model: z.string(), is_generative_ai: z.boolean(), llm_called: z.boolean(), notice: z.string().nullable().optional() }),
})

export const answerRequestSchema = z.object({
  query: z.string().trim().min(1, 'Enter a question.').max(500, 'The question must be 500 characters or fewer.'),
  topK: z.number().int().min(1).max(10).optional(),
}).strict()

export interface UploadedDocument { documentId: string; filename: string; pageCount: number; chunkCount: number; status: 'indexed' }
export interface AssistantAnswer {
  status: 'answered' | 'insufficient_context' | 'rejected'
  answer: string | null
  message: string | null
  reason: string | null
  citations: { marker: string; documentName: string; documentId: string; pageNumber: number; chunkIndex: number; excerpt: string }[]
  retrieval: { retrieved: number; relevant: number }
  generation: { provider: string; model: string; isGenerativeAi: boolean; llmCalled: boolean; notice: string | null }
}

const baseUrl = () => env.AI_SERVICE_URL.replace(/\/+$/, '')

/** Calls the Python service. Network failures and timeouts become a generic 503; nothing internal is leaked. */
async function callPython(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(`${baseUrl()}/api/v1${path}`, { ...init, redirect: 'error', signal: AbortSignal.timeout(env.AI_SERVICE_TIMEOUT_MS) })
  } catch {
    throw new ApiError(503, UNAVAILABLE)
  }
}

async function readJson(response: Response): Promise<unknown> {
  return response.json().catch(() => null)
}

function pythonMessage(body: unknown): string | null {
  const message = (body as { detail?: { message?: unknown } } | null)?.detail?.message
  return typeof message === 'string' && message.length > 0 && message.length <= 200 ? message : null
}

/** Maps a failed Python response to a safe ApiError. Only short, Python-authored validation messages are passed through. */
function toApiError(status: number, body: unknown, invalidInput: string, duplicateConflict = false): ApiError {
  if (status === 413) return new ApiError(413, pythonMessage(body) ?? 'The PDF is too large.')
  if (status === 400 || status === 415 || status === 422) return new ApiError(status === 415 ? 415 : 400, pythonMessage(body) ?? invalidInput)
  if (status === 409 && duplicateConflict) return new ApiError(409, 'This document has already been uploaded.')
  if (status === 409) return new ApiError(409, 'The document index is incompatible with the current AI configuration.')
  if (status === 502) return new ApiError(502, 'The AI provider could not produce an answer.')
  return new ApiError(503, UNAVAILABLE)
}

export async function uploadAndIndexDocument(file: { buffer: Buffer; originalname: string }): Promise<UploadedDocument> {
  const form = new FormData()
  form.append('file', new Blob([new Uint8Array(file.buffer)], { type: 'application/pdf' }), file.originalname)
  const upload = await callPython('/documents', { method: 'POST', body: form })
  const uploadBody = await readJson(upload)
  if (!upload.ok) throw toApiError(upload.status, uploadBody, 'The file is not a valid PDF.', true)
  const doc = pythonUpload.safeParse(uploadBody)
  if (!doc.success) throw new ApiError(503, UNAVAILABLE)

  const index = await callPython(`/documents/${doc.data.document_id}/index`, { method: 'POST' })
  const indexBody = await readJson(index)
  if (!index.ok) throw toApiError(index.status, indexBody, 'The document could not be indexed.')
  const indexed = pythonIndex.safeParse(indexBody)
  if (!indexed.success) throw new ApiError(503, UNAVAILABLE)
  return { documentId: doc.data.document_id, filename: doc.data.filename, pageCount: doc.data.page_count, chunkCount: indexed.data.chunk_count, status: 'indexed' }
}

export async function answerQuestion(input: z.infer<typeof answerRequestSchema>): Promise<AssistantAnswer> {
  const response = await callPython('/rag/answer', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query: input.query, ...(input.topK ? { top_k: input.topK } : {}) }),
  })
  const body = await readJson(response)
  if (!response.ok) throw toApiError(response.status, body, 'The question could not be processed.')
  const parsed = pythonAnswer.safeParse(body)
  if (!parsed.success) throw new ApiError(502, 'The AI service returned an unexpected response.')
  const r = parsed.data
  return {
    status: r.status, answer: r.answer, message: r.message, reason: r.reason,
    citations: r.citations.map((c) => ({ marker: c.marker, documentName: c.document_name, documentId: c.document_id, pageNumber: c.page_number, chunkIndex: c.chunk_index, excerpt: c.excerpt })),
    retrieval: { retrieved: r.retrieval.retrieved, relevant: r.retrieval.relevant },
    generation: { provider: r.generation.provider, model: r.generation.model, isGenerativeAi: r.generation.is_generative_ai, llmCalled: r.generation.llm_called, notice: r.generation.notice ?? null },
  }
}

export async function getAssistantStatus(): Promise<{ available: boolean }> {
  try {
    const response = await fetch(`${baseUrl()}/health`, { redirect: 'error', signal: AbortSignal.timeout(Math.min(env.AI_SERVICE_TIMEOUT_MS, 3000)) })
    return { available: response.ok }
  } catch {
    return { available: false }
  }
}
