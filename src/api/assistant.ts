import type { AssistantAnswer, UploadedDocument } from '../types/assistant'

// The browser only ever talks to the Node API. The Python AI service URL is configured on the server.
const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:4000/api'
const UPLOAD_TIMEOUT_MS = 60_000
const ANSWER_TIMEOUT_MS = 45_000
const STATUS_TIMEOUT_MS = 8_000

export const MAX_PDF_BYTES = 10 * 1024 * 1024

interface ApiSuccess<T> { success: true; data: T }
interface ApiFailure { success: false; error?: { message?: string } }

export class AssistantApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'AssistantApiError'
    this.status = status
  }
}

async function request<T>(path: string, init: RequestInit, timeoutMs: number): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${apiBaseUrl}${path}`, { ...init, signal: AbortSignal.timeout(timeoutMs) })
  } catch (error) {
    const timedOut = error instanceof DOMException && error.name === 'TimeoutError'
    throw new AssistantApiError(timedOut ? 'The request timed out. Please try again.' : 'Unable to reach the BizPilot server. Check your connection and try again.', 0)
  }
  const body = await response.json().catch(() => null) as ApiSuccess<T> | ApiFailure | null
  if (!response.ok || !body || !body.success) {
    const message = body && 'error' in body ? body.error?.message : undefined
    throw new AssistantApiError(message ?? 'The assistant request failed.', response.status)
  }
  return body.data
}

export function uploadDocument(file: File): Promise<UploadedDocument> {
  const form = new FormData()
  form.append('file', file)
  return request<UploadedDocument>('/assistant/documents', { method: 'POST', body: form }, UPLOAD_TIMEOUT_MS)
}

export function askQuestion(query: string): Promise<AssistantAnswer> {
  return request<AssistantAnswer>('/assistant/answer', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query }) }, ANSWER_TIMEOUT_MS)
}

export async function getAssistantStatus(): Promise<{ available: boolean }> {
  return request<{ available: boolean }>('/assistant/status', { method: 'GET' }, STATUS_TIMEOUT_MS)
}
