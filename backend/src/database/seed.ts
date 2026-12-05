import { closeDatabasePool, getDatabasePool } from '../config/database.js'
import type { RowDataPacket } from 'mysql2'

interface CustomerIdRow extends RowDataPacket { id: number; email: string }

async function seed() {
  const pool = getDatabasePool()
  await pool.query(`INSERT INTO customers (name, email, company, phone) VALUES ('Ananya Mehta', 'ananya@novalabs.in', 'Nova Labs Pvt. Ltd.', '+91-9876543210'), ('Rohan Shah', 'rohan@asterco.in', 'Aster & Co.', '+91-9876543211'), ('Maya Singh', 'maya@pixelcraft.io', 'Pixelcraft Studio', '+91-9876543212') ON DUPLICATE KEY UPDATE name=VALUES(name), company=VALUES(company), phone=VALUES(phone)`)
  const [rows] = await pool.query<CustomerIdRow[]>(`SELECT id, email FROM customers WHERE email IN ('ananya@novalabs.in', 'rohan@asterco.in', 'maya@pixelcraft.io')`)
  const customerIds = Object.fromEntries(rows.map((row) => [row.email, row.id]))
  await pool.query(`INSERT INTO invoices (invoice_number, customer_id, amount, status, due_date) VALUES (?, ?, ?, 'pending', '2026-12-12'), (?, ?, ?, 'paid', '2026-12-08'), (?, ?, ?, 'overdue', '2026-12-04') ON DUPLICATE KEY UPDATE amount=VALUES(amount), status=VALUES(status), due_date=VALUES(due_date)`, ['INV-2048', customerIds['ananya@novalabs.in'], 128000, 'INV-2047', customerIds['rohan@asterco.in'], 76400, 'INV-2046', customerIds['maya@pixelcraft.io'], 45800])
  await pool.query(`INSERT INTO tasks (title, description, status, priority, customer_id, due_date) VALUES (?, ?, 'todo', 'high', ?, '2026-12-10'), (?, ?, 'in_progress', 'medium', ?, '2026-12-15')`, ['Review INV-2048 payment', 'Follow up with Nova Labs regarding the pending invoice.', customerIds['ananya@novalabs.in'], 'Prepare Aster account review', 'Compile the monthly account summary.', customerIds['rohan@asterco.in']])
  await pool.query(`INSERT INTO audit_logs (actor_type, action, entity_type, entity_id, metadata) VALUES ('seed', 'seeded', 'database', 'initial', JSON_OBJECT('source', 'backend seed script'))`)
  console.log('Sample demo data seeded.')
}
seed().catch((error) => { console.error('Seed failed:', error.message); process.exitCode = 1 }).finally(closeDatabasePool)
