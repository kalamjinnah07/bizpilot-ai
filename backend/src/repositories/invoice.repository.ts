import type { ResultSetHeader, RowDataPacket } from 'mysql2'
import { getDatabasePool } from '../config/database.js'
import type { Invoice, InvoiceFilters, InvoiceInput } from '../types/invoice.js'

interface CountRow extends RowDataPacket { total: number }
interface InvoiceRow extends RowDataPacket, Invoice {}
interface ExistsRow extends RowDataPacket { id: number }

const invoiceColumns = `i.id, i.invoice_number, i.customer_id, c.name AS customer_name, i.amount, i.currency, i.status,
  DATE_FORMAT(i.due_date, '%Y-%m-%d') AS due_date,
  DATE_FORMAT(i.paid_at, '%Y-%m-%dT%H:%i:%s') AS paid_at,
  i.created_at, i.updated_at`

function filterConditions(filters: InvoiceFilters): { where: string; values: (string | number)[] } {
  const clauses: string[] = []
  const values: (string | number)[] = []
  if (filters.status) {
    clauses.push('i.status = ?')
    values.push(filters.status)
  }
  if (filters.customer_id !== undefined) {
    clauses.push('i.customer_id = ?')
    values.push(filters.customer_id)
  }
  if (filters.search) {
    clauses.push('i.invoice_number LIKE ?')
    values.push(`%${filters.search}%`)
  }
  return { where: clauses.length ? `WHERE ${clauses.join(' AND ')}` : '', values }
}

export async function findInvoices(limit: number, offset: number, filters: InvoiceFilters): Promise<Invoice[]> {
  const { where, values } = filterConditions(filters)
  const [rows] = await getDatabasePool().query<InvoiceRow[]>(
    `SELECT ${invoiceColumns} FROM invoices i JOIN customers c ON c.id = i.customer_id ${where} ORDER BY i.created_at DESC, i.id DESC LIMIT ? OFFSET ?`,
    [...values, limit, offset],
  )
  return rows
}

export async function countInvoices(filters: InvoiceFilters): Promise<number> {
  const { where, values } = filterConditions(filters)
  const [rows] = await getDatabasePool().query<CountRow[]>(
    `SELECT COUNT(*) AS total FROM invoices i ${where}`,
    values,
  )
  return rows[0]?.total ?? 0
}

export async function findInvoiceById(id: number): Promise<Invoice | null> {
  const [rows] = await getDatabasePool().query<InvoiceRow[]>(
    `SELECT ${invoiceColumns} FROM invoices i JOIN customers c ON c.id = i.customer_id WHERE i.id = ? LIMIT 1`,
    [id],
  )
  return rows[0] ?? null
}

export async function findInvoiceByNumber(invoiceNumber: string, excludedId?: number): Promise<Invoice | null> {
  const sql = excludedId === undefined
    ? `SELECT ${invoiceColumns} FROM invoices i JOIN customers c ON c.id = i.customer_id WHERE i.invoice_number = ? LIMIT 1`
    : `SELECT ${invoiceColumns} FROM invoices i JOIN customers c ON c.id = i.customer_id WHERE i.invoice_number = ? AND i.id <> ? LIMIT 1`
  const values = excludedId === undefined ? [invoiceNumber] : [invoiceNumber, excludedId]
  const [rows] = await getDatabasePool().query<InvoiceRow[]>(sql, values)
  return rows[0] ?? null
}

export async function customerExists(customerId: number): Promise<boolean> {
  const [rows] = await getDatabasePool().query<ExistsRow[]>('SELECT id FROM customers WHERE id = ? LIMIT 1', [customerId])
  return rows.length > 0
}

export async function createInvoice(input: Required<InvoiceInput>): Promise<Invoice> {
  const [result] = await getDatabasePool().execute<ResultSetHeader>(
    'INSERT INTO invoices (invoice_number, customer_id, amount, currency, status, due_date, paid_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
    [input.invoice_number, input.customer_id, input.amount, input.currency, input.status, input.due_date, input.paid_at],
  )
  const invoice = await findInvoiceById(result.insertId)
  if (!invoice) throw new Error('Invoice creation did not return a record.')
  return invoice
}

export async function updateInvoice(id: number, input: Required<InvoiceInput>): Promise<Invoice | null> {
  await getDatabasePool().execute<ResultSetHeader>(
    'UPDATE invoices SET invoice_number = ?, customer_id = ?, amount = ?, currency = ?, status = ?, due_date = ?, paid_at = ? WHERE id = ?',
    [input.invoice_number, input.customer_id, input.amount, input.currency, input.status, input.due_date, input.paid_at, id],
  )
  return findInvoiceById(id)
}

export async function deleteInvoice(id: number): Promise<boolean> {
  const [result] = await getDatabasePool().execute<ResultSetHeader>('DELETE FROM invoices WHERE id = ?', [id])
  return result.affectedRows > 0
}
