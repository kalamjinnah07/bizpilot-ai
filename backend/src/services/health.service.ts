import { env } from '../config/env.js'
import type { RowDataPacket } from 'mysql2'
import { getDatabasePool } from '../config/database.js'

const requiredTables = ['customers', 'invoices', 'tasks', 'audit_logs'] as const

interface TableNameRow extends RowDataPacket { TABLE_NAME: string }

export function getHealthStatus() { return { status: 'ok', service: 'bizpilot-api', environment: env.NODE_ENV, timestamp: new Date().toISOString() } }

export async function getDatabaseHealthStatus() {
  const pool = getDatabasePool()
  await pool.query('SELECT 1')
  const placeholders = requiredTables.map(() => '?').join(', ')
  const [rows] = await pool.query<TableNameRow[]>(`SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN (${placeholders})`, [...requiredTables])
  const availableTables = new Set(rows.map((row) => row.TABLE_NAME))
  const missingTables = requiredTables.filter((table) => !availableTables.has(table))
  return { connected: true, requiredTables, missingTables, schemaReady: missingTables.length === 0 }
}
