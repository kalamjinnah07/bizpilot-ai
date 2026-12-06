import type { Task, TaskFilters, TaskInput, TaskListResult } from '../types/task'

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:4000/api'

interface ApiSuccess<T> { success: true; data: T }
interface ApiFailure { success: false; error?: { message?: string } }

export class TaskApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'TaskApiError'
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } })
  const body = await response.json().catch(() => null) as ApiSuccess<T> | ApiFailure | null
  if (!response.ok || !body || !body.success) {
    const errorMessage = body && 'error' in body ? body.error?.message : 'Unable to reach the task service.'
    throw new TaskApiError(errorMessage ?? 'Unable to reach the task service.', response.status)
  }
  return body.data
}

export async function getTasks(page = 1, limit = 20, filters: TaskFilters = {}): Promise<TaskListResult> {
  const query = new URLSearchParams({ page: String(page), limit: String(limit) })
  if (filters.status) query.set('status', filters.status)
  if (filters.priority) query.set('priority', filters.priority)
  if (filters.search) query.set('search', filters.search)
  return request<TaskListResult>(`/tasks?${query.toString()}`)
}

export function createTask(input: TaskInput): Promise<Task> {
  return request<Task>('/tasks', { method: 'POST', body: JSON.stringify(input) })
}

export function updateTask(id: number, input: TaskInput): Promise<Task> {
  return request<Task>(`/tasks/${id}`, { method: 'PUT', body: JSON.stringify(input) })
}

export async function deleteTask(id: number): Promise<void> {
  await request<{ id: number }>(`/tasks/${id}`, { method: 'DELETE' })
}
