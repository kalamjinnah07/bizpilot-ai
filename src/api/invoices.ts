import type { Invoice, InvoiceFilters, InvoiceInput, InvoiceListResult } from '../types/invoice'

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:4000/api'

interface ApiSuccess<T> { success: true; data: T }
interface ApiFailure { success: false; error?: { message?: string } }

export class InvoiceApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'InvoiceApiError'
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } })
  const body = await response.json().catch(() => null) as ApiSuccess<T> | ApiFailure | null
  if (!response.ok || !body || !body.success) {
    const message = body && 'error' in body ? body.error?.message : 'Unable to reach the invoice service.'
    throw new InvoiceApiError(message ?? 'Unable to reach the invoice service.', response.status)
  }
  return body.data
}

export async function getInvoices(page = 1, limit = 20, filters: InvoiceFilters = {}): Promise<InvoiceListResult> {
  const query = new URLSearchParams({ page: String(page), limit: String(limit) })
  if (filters.status) query.set('status', filters.status)
  if (filters.customer_id !== undefined) query.set('customer_id', String(filters.customer_id))
  if (filters.search) query.set('search', filters.search)
  return request<InvoiceListResult>(`/invoices?${query.toString()}`)
}

export function createInvoice(input: InvoiceInput): Promise<Invoice> {
  return request<Invoice>('/invoices', { method: 'POST', body: JSON.stringify(input) })
}

export function updateInvoice(id: number, input: InvoiceInput): Promise<Invoice> {
  return request<Invoice>(`/invoices/${id}`, { method: 'PUT', body: JSON.stringify(input) })
}

export async function deleteInvoice(id: number): Promise<void> {
  await request<{ id: number }>(`/invoices/${id}`, { method: 'DELETE' })
}
