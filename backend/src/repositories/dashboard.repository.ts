import type { RowDataPacket } from 'mysql2'
import { getDatabasePool } from '../config/database.js'
import type { DashboardActivity } from '../types/dashboard.js'

interface CountRow extends RowDataPacket { total: number }
interface InvoiceAggregateRow extends RowDataPacket {
  total: number
  total_amount: string
  paid_amount: string
  pending_amount: string
  overdue_count: number
}
interface TaskAggregateRow extends RowDataPacket {
  total: number
  completed: number
  pending: number
}
interface ActivityRow extends RowDataPacket, DashboardActivity {}

export async function getDashboardAggregates() {
  const pool = getDatabasePool()
  const [customerRows, invoiceRows, taskRows, activityRows] = await Promise.all([
    pool.query<CountRow[]>('SELECT COUNT(*) AS total FROM customers'),
    pool.query<InvoiceAggregateRow[]>(`
      SELECT
        COUNT(*) AS total,
        CAST(COALESCE(SUM(amount), 0) AS CHAR) AS total_amount,
        CAST(COALESCE(SUM(CASE WHEN status = 'paid' THEN amount ELSE 0 END), 0) AS CHAR) AS paid_amount,
        CAST(COALESCE(SUM(CASE WHEN status = 'pending' AND paid_at IS NULL THEN amount ELSE 0 END), 0) AS CHAR) AS pending_amount,
        COUNT(CASE
          WHEN status IN ('draft', 'pending', 'overdue')
            AND paid_at IS NULL
            AND due_date < CURRENT_DATE()
          THEN 1
        END) AS overdue_count
      FROM invoices
    `),
    pool.query<TaskAggregateRow[]>(`
      SELECT
        COUNT(*) AS total,
        COUNT(CASE WHEN status = 'completed' THEN 1 END) AS completed,
        COUNT(CASE WHEN status IN ('todo', 'in_progress') THEN 1 END) AS pending
      FROM tasks
    `),
    pool.query<ActivityRow[]>(
      'SELECT id, actor_type, action, entity_type, entity_id, created_at FROM audit_logs ORDER BY created_at DESC, id DESC LIMIT ?',
      [10],
    ),
  ])

  return {
    customers: customerRows[0][0]?.total ?? 0,
    invoices: invoiceRows[0][0],
    tasks: taskRows[0][0],
    recentActivities: activityRows[0],
  }
}
