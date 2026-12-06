export type TaskStatus = 'todo' | 'in_progress' | 'completed' | 'cancelled'
export type TaskPriority = 'low' | 'medium' | 'high'

export interface Task {
  id: number
  title: string
  description: string | null
  status: TaskStatus
  priority: TaskPriority
  customer_id: number | null
  customer_name: string | null
  due_date: string | null
  created_at: Date
  updated_at: Date
}

export interface TaskInput {
  title: string
  description?: string | null
  status?: TaskStatus
  priority?: TaskPriority
  customer_id?: number | null
  due_date?: string | null
}

export interface TaskFilters {
  status?: TaskStatus
  priority?: TaskPriority
  search?: string
}

export interface TaskPagination {
  page: number
  limit: number
  total: number
  totalPages: number
}
