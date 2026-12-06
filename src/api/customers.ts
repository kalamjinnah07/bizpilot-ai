import type { Customer, CustomerInput, CustomerListResult } from '../types/customer'

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:4000/api'

interface ApiSuccess<T> { success: true; data: T }
interface ApiFailure { success: false; error?: { message?: string } }

export class CustomerApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'CustomerApiError'
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } })
  const body = await response.json().catch(() => null) as ApiSuccess<T> | ApiFailure | null
  if (!response.ok || !body || !body.success) {
    const message = body && 'error' in body ? body.error?.message : 'Unable to reach the customer service.'
    throw new CustomerApiError(message ?? 'Unable to reach the customer service.', response.status)
  }
  return body.data
}

export async function getCustomers(page = 1, limit = 20): Promise<CustomerListResult> {
  const query = new URLSearchParams({ page: String(page), limit: String(limit) })
  return request<CustomerListResult>(`/customers?${query.toString()}`)
}

export function createCustomer(input: CustomerInput): Promise<Customer> {
  return request<Customer>('/customers', { method: 'POST', body: JSON.stringify(input) })
}

export function updateCustomer(id: number, input: CustomerInput): Promise<Customer> {
  return request<Customer>(`/customers/${id}`, { method: 'PUT', body: JSON.stringify(input) })
}

export async function deleteCustomer(id: number): Promise<void> {
  await request<{ id: number }>(`/customers/${id}`, { method: 'DELETE' })
}
