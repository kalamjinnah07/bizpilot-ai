import { ApiError } from '../errors/ApiError.js'
import * as invoiceRepository from '../repositories/invoice.repository.js'
import type { Invoice, InvoiceFilters, InvoiceInput, InvoicePagination } from '../types/invoice.js'

interface InvoiceListResult { items: Invoice[]; pagination: InvoicePagination }

export async function listInvoices(page: number, limit: number, filters: InvoiceFilters): Promise<InvoiceListResult> {
  const offset = (page - 1) * limit
  const [items, total] = await Promise.all([
    invoiceRepository.findInvoices(limit, offset, filters),
    invoiceRepository.countInvoices(filters),
  ])
  return { items, pagination: { page, limit, total, totalPages: Math.ceil(total / limit) } }
}

export async function getInvoice(id: number): Promise<Invoice> {
  const invoice = await invoiceRepository.findInvoiceById(id)
  if (!invoice) throw new ApiError(404, 'Invoice not found.')
  return invoice
}

export async function addInvoice(input: InvoiceInput): Promise<Invoice> {
  await ensureCustomerExists(input.customer_id)
  if (await invoiceRepository.findInvoiceByNumber(input.invoice_number)) {
    throw new ApiError(409, 'An invoice with this number already exists.')
  }
  try {
    return await invoiceRepository.createInvoice({
      ...input,
      currency: input.currency ?? 'INR',
      status: input.status ?? 'draft',
      paid_at: toDatabaseDateTime(input.paid_at ?? null),
    })
  } catch (error) {
    handleConstraintError(error)
    throw error
  }
}

export async function replaceInvoice(id: number, input: InvoiceInput): Promise<Invoice> {
  const existing = await getInvoice(id)
  await ensureCustomerExists(input.customer_id)
  if (await invoiceRepository.findInvoiceByNumber(input.invoice_number, id)) {
    throw new ApiError(409, 'An invoice with this number already exists.')
  }
  try {
    const updated = await invoiceRepository.updateInvoice(id, {
      ...input,
      currency: input.currency ?? existing.currency,
      status: input.status ?? existing.status,
      paid_at: toDatabaseDateTime(input.paid_at === undefined ? existing.paid_at : input.paid_at),
    })
    if (!updated) throw new ApiError(404, 'Invoice not found.')
    return updated
  } catch (error) {
    handleConstraintError(error)
    throw error
  }
}

export async function removeInvoice(id: number): Promise<void> {
  if (!await invoiceRepository.deleteInvoice(id)) throw new ApiError(404, 'Invoice not found.')
}

async function ensureCustomerExists(customerId: number): Promise<void> {
  if (!await invoiceRepository.customerExists(customerId)) throw new ApiError(404, 'Customer not found.')
}

function toDatabaseDateTime(value: string | null): string | null {
  if (!value) return null
  return value.length === 16 ? `${value.replace('T', ' ')}:00` : value.replace('T', ' ')
}

function handleConstraintError(error: unknown): void {
  if (hasErrorCode(error, 'ER_DUP_ENTRY')) throw new ApiError(409, 'An invoice with this number already exists.')
  if (hasErrorCode(error, 'ER_NO_REFERENCED_ROW_2') || hasErrorCode(error, 'ER_NO_REFERENCED_ROW')) {
    throw new ApiError(404, 'Customer not found.')
  }
}

function hasErrorCode(error: unknown, code: string): error is { code: string } {
  return typeof error === 'object' && error !== null && 'code' in error && error.code === code
}
