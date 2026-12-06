import type { ResultSetHeader, RowDataPacket } from 'mysql2'
import { getDatabasePool } from '../config/database.js'
import type { Customer, CustomerInput } from '../types/customer.js'

interface CountRow extends RowDataPacket { total: number }
interface CustomerRow extends RowDataPacket, Customer {}

const customerColumns = '`id`, `name`, `email`, `company`, `phone`, `status`, `created_at`, `updated_at`'

export async function findCustomers(limit: number, offset: number): Promise<Customer[]> {
  const [rows] = await getDatabasePool().query<CustomerRow[]>(`SELECT ${customerColumns} FROM customers ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?`, [limit, offset])
  return rows
}

export async function countCustomers(): Promise<number> {
  const [rows] = await getDatabasePool().query<CountRow[]>('SELECT COUNT(*) AS total FROM customers')
  return rows[0]?.total ?? 0
}

export async function findCustomerById(id: number): Promise<Customer | null> {
  const [rows] = await getDatabasePool().query<CustomerRow[]>(`SELECT ${customerColumns} FROM customers WHERE id = ? LIMIT 1`, [id])
  return rows[0] ?? null
}

export async function findCustomerByEmail(email: string, excludedId?: number): Promise<Customer | null> {
  const sql = excludedId === undefined
    ? `SELECT ${customerColumns} FROM customers WHERE email = ? LIMIT 1`
    : `SELECT ${customerColumns} FROM customers WHERE email = ? AND id <> ? LIMIT 1`
  const values = excludedId === undefined ? [email] : [email, excludedId]
  const [rows] = await getDatabasePool().query<CustomerRow[]>(sql, values)
  return rows[0] ?? null
}

export async function createCustomer(input: CustomerInput): Promise<Customer> {
  const [result] = await getDatabasePool().execute<ResultSetHeader>(
    'INSERT INTO customers (name, email, company, phone, status) VALUES (?, ?, ?, ?, ?)',
    [input.name, input.email, input.company, input.phone ?? null, input.status ?? 'active'],
  )
  const customer = await findCustomerById(result.insertId)
  if (!customer) throw new Error('Customer creation did not return a record.')
  return customer
}

export async function updateCustomer(id: number, input: Required<CustomerInput>): Promise<Customer | null> {
  const [result] = await getDatabasePool().execute<ResultSetHeader>(
    'UPDATE customers SET name = ?, email = ?, company = ?, phone = ?, status = ? WHERE id = ?',
    [input.name, input.email, input.company, input.phone, input.status, id],
  )
  if (result.affectedRows === 0) return null
  return findCustomerById(id)
}

export async function deleteCustomer(id: number): Promise<boolean> {
  const [result] = await getDatabasePool().execute<ResultSetHeader>('DELETE FROM customers WHERE id = ?', [id])
  return result.affectedRows > 0
}
