export type CustomerStatus = 'active' | 'inactive'

export interface Customer {
  id: number
  name: string
  email: string
  company: string
  phone: string | null
  status: CustomerStatus
  created_at: string
  updated_at: string
}

export interface CustomerInput {
  name: string
  email: string
  company: string
  phone?: string | null
  status?: CustomerStatus
}

export interface CustomerPagination {
  page: number
  limit: number
  total: number
  totalPages: number
}

export interface CustomerListResult {
  items: Customer[]
  pagination: CustomerPagination
}
