export type InvoiceStatus = 'draft' | 'pending' | 'paid' | 'overdue' | 'cancelled'

export interface Invoice {
  id: number
  invoice_number: string
  customer_id: number
  customer_name: string
  amount: string
  currency: string
  status: InvoiceStatus
  due_date: string
  paid_at: string | null
  created_at: string
  updated_at: string
}

export interface InvoiceInput {
  invoice_number: string
  customer_id: number
  amount: number
  currency: string
  status: InvoiceStatus
  due_date: string
  paid_at: string | null
}

export interface InvoiceFilters {
  status?: InvoiceStatus
  customer_id?: number
  search?: string
}

export interface InvoicePagination {
  page: number
  limit: number
  total: number
  totalPages: number
}

export interface InvoiceListResult {
  items: Invoice[]
  pagination: InvoicePagination
}
