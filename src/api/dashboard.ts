import type { DashboardSummary } from '../types/dashboard'

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:4000/api'

interface ApiSuccess<T> { success: true; data: T }
interface ApiFailure { success: false; error?: { message?: string } }

export class DashboardApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'DashboardApiError'
    this.status = status
  }
}

export async function getDashboardSummary(): Promise<DashboardSummary> {
  let response: Response
  try {
    response = await fetch(`${apiBaseUrl}/dashboard/summary`, { headers: { Accept: 'application/json' } })
  } catch {
    throw new DashboardApiError('Unable to reach the dashboard service.', 0)
  }
  const body = await response.json().catch(() => null) as ApiSuccess<DashboardSummary> | ApiFailure | null
  if (!response.ok || !body || !body.success) {
    const errorMessage = body && 'error' in body ? body.error?.message : 'Unable to reach the dashboard service.'
    throw new DashboardApiError(errorMessage ?? 'Unable to reach the dashboard service.', response.status)
  }
  return body.data
}
