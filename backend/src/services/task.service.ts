import { ApiError } from '../errors/ApiError.js'
import * as taskRepository from '../repositories/task.repository.js'
import type { Task, TaskFilters, TaskInput, TaskPagination } from '../types/task.js'

interface TaskListResult { items: Task[]; pagination: TaskPagination }

export async function listTasks(page: number, limit: number, filters: TaskFilters): Promise<TaskListResult> {
  const offset = (page - 1) * limit
  const [items, total] = await Promise.all([
    taskRepository.findTasks(limit, offset, filters),
    taskRepository.countTasks(filters),
  ])
  return { items, pagination: { page, limit, total, totalPages: Math.ceil(total / limit) } }
}

export async function getTask(id: number): Promise<Task> {
  const task = await taskRepository.findTaskById(id)
  if (!task) throw new ApiError(404, 'Task not found.')
  return task
}

export async function addTask(input: TaskInput): Promise<Task> {
  await ensureCustomerExists(input.customer_id ?? null)
  try {
    return await taskRepository.createTask({
      title: input.title,
      description: input.description ?? null,
      status: input.status ?? 'todo',
      priority: input.priority ?? 'medium',
      customer_id: input.customer_id ?? null,
      due_date: input.due_date ?? null,
    })
  } catch (error) {
    handleForeignKeyError(error)
    throw error
  }
}

export async function replaceTask(id: number, input: TaskInput): Promise<Task> {
  const existing = await getTask(id)
  const customerId = input.customer_id === undefined ? existing.customer_id : input.customer_id
  await ensureCustomerExists(customerId)
  try {
    const updated = await taskRepository.updateTask(id, {
      title: input.title,
      description: input.description === undefined ? existing.description : input.description,
      status: input.status ?? existing.status,
      priority: input.priority ?? existing.priority,
      customer_id: customerId,
      due_date: input.due_date === undefined ? existing.due_date : input.due_date,
    })
    if (!updated) throw new ApiError(404, 'Task not found.')
    return updated
  } catch (error) {
    handleForeignKeyError(error)
    throw error
  }
}

export async function removeTask(id: number): Promise<void> {
  if (!await taskRepository.deleteTask(id)) throw new ApiError(404, 'Task not found.')
}

async function ensureCustomerExists(customerId: number | null): Promise<void> {
  if (customerId !== null && !await taskRepository.customerExists(customerId)) {
    throw new ApiError(404, 'Customer not found.')
  }
}

function handleForeignKeyError(error: unknown): void {
  if (hasErrorCode(error, 'ER_NO_REFERENCED_ROW_2') || hasErrorCode(error, 'ER_NO_REFERENCED_ROW')) {
    throw new ApiError(404, 'Customer not found.')
  }
}

function hasErrorCode(error: unknown, code: string): error is { code: string } {
  return typeof error === 'object' && error !== null && 'code' in error && error.code === code
}
