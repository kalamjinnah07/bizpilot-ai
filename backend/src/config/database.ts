import mysql, { type Pool } from 'mysql2/promise'
import { getDatabaseEnv } from './env.js'

let pool: Pool | undefined

export function getDatabasePool(): Pool {
  if (!pool) {
    pool = mysql.createPool({ ...getDatabaseEnv(), waitForConnections: true, connectionLimit: 10, queueLimit: 0, timezone: 'Z' })
  }
  return pool
}

export async function closeDatabasePool() { await pool?.end() }
