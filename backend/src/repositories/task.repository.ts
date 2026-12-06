import type { ResultSetHeader, RowDataPacket } from 'mysql2'
import { getDatabasePool } from '../config/database.js'
import type { Task, TaskFilters, TaskInput } from '../types/task.js'

interface CountRow extends RowDataPacket { total: number }
interface TaskRow extends RowDataPacket, Task {}
interface ExistsRow extends RowDataPacket { id: number }

const taskColumns = `t.id, t.title, t.description, t.status, t.priority, t.customer_id, c.name AS customer_name,
  DATE_FORMAT(t.due_date, '%Y-%m-%d') AS due_date, t.created_at, t.updated_at`

function filterConditions(filters: TaskFilters): { where: string; values: (string | number)[] } {
  const clauses: string[] = []
  const values: (string | number)[] = []
  if (filters.status) {
    clauses.push('t.status = ?')
    values.push(filters.status)
  }
  if (filters.priority) {
    clauses.push('t.priority = ?')
    values.push(filters.priority)
  }
  if (filters.search) {
    clauses.push('t.title LIKE ?')
    values.push(`%${filters.search}%`)
  }
  return { where: clauses.length ? `WHERE ${clauses.join(' AND ')}` : '', values }
}

export async function findTasks(limit: number, offset: number, filters: TaskFilters): Promise<Task[]> {
  const { where, values } = filterConditions(filters)
  const [rows] = await getDatabasePool().query<TaskRow[]>(
    `SELECT ${taskColumns} FROM tasks t LEFT JOIN customers c ON c.id = t.customer_id ${where} ORDER BY t.created_at DESC, t.id DESC LIMIT ? OFFSET ?`,
    [...values, limit, offset],
  )
  return rows
}

export async function countTasks(filters: TaskFilters): Promise<number> {
  const { where, values } = filterConditions(filters)
  const [rows] = await getDatabasePool().query<CountRow[]>(`SELECT COUNT(*) AS total FROM tasks t ${where}`, values)
  return rows[0]?.total ?? 0
}

export async function findTaskById(id: number): Promise<Task | null> {
  const [rows] = await getDatabasePool().query<TaskRow[]>(
    `SELECT ${taskColumns} FROM tasks t LEFT JOIN customers c ON c.id = t.customer_id WHERE t.id = ? LIMIT 1`,
    [id],
  )
  return rows[0] ?? null
}

export async function customerExists(customerId: number): Promise<boolean> {
  const [rows] = await getDatabasePool().query<ExistsRow[]>('SELECT id FROM customers WHERE id = ? LIMIT 1', [customerId])
  return rows.length > 0
}

export async function createTask(input: Required<TaskInput>): Promise<Task> {
  const [result] = await getDatabasePool().execute<ResultSetHeader>(
    'INSERT INTO tasks (title, description, status, priority, customer_id, due_date) VALUES (?, ?, ?, ?, ?, ?)',
    [input.title, input.description, input.status, input.priority, input.customer_id, input.due_date],
  )
  const task = await findTaskById(result.insertId)
  if (!task) throw new Error('Task creation did not return a record.')
  return task
}

export async function updateTask(id: number, input: Required<TaskInput>): Promise<Task | null> {
  await getDatabasePool().execute<ResultSetHeader>(
    'UPDATE tasks SET title = ?, description = ?, status = ?, priority = ?, customer_id = ?, due_date = ? WHERE id = ?',
    [input.title, input.description, input.status, input.priority, input.customer_id, input.due_date, id],
  )
  return findTaskById(id)
}

export async function deleteTask(id: number): Promise<boolean> {
  const [result] = await getDatabasePool().execute<ResultSetHeader>('DELETE FROM tasks WHERE id = ?', [id])
  return result.affectedRows > 0
}
