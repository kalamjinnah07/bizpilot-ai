export type CustomerStatus = 'active' | 'inactive'

export interface Customer {
  id: number
  name: string
  email: string
  company: string
  phone: string | null
  status: CustomerStatus
  created_at: Date
  updated_at: Date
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
