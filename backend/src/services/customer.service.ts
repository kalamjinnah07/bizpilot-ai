import { ApiError } from '../errors/ApiError.js'
import * as customerRepository from '../repositories/customer.repository.js'
import type { Customer, CustomerInput, CustomerPagination } from '../types/customer.js'

interface CustomerListResult { items: Customer[]; pagination: CustomerPagination }

export async function listCustomers(page: number, limit: number): Promise<CustomerListResult> {
  const offset = (page - 1) * limit
  const [items, total] = await Promise.all([customerRepository.findCustomers(limit, offset), customerRepository.countCustomers()])
  return { items, pagination: { page, limit, total, totalPages: Math.ceil(total / limit) } }
}

export async function getCustomer(id: number): Promise<Customer> {
  const customer = await customerRepository.findCustomerById(id)
  if (!customer) throw new ApiError(404, 'Customer not found.')
  return customer
}

export async function addCustomer(input: CustomerInput): Promise<Customer> {
  if (await customerRepository.findCustomerByEmail(input.email)) throw new ApiError(409, 'A customer with this email already exists.')
  try {
    return await customerRepository.createCustomer(input)
  } catch (error) {
    if (isDuplicateEntryError(error)) throw new ApiError(409, 'A customer with this email already exists.')
    throw error
  }
}

export async function replaceCustomer(id: number, input: CustomerInput): Promise<Customer> {
  const existing = await getCustomer(id)
  if (await customerRepository.findCustomerByEmail(input.email, id)) throw new ApiError(409, 'A customer with this email already exists.')
  try {
    const updated = await customerRepository.updateCustomer(id, {
      name: input.name,
      email: input.email,
      company: input.company,
      phone: input.phone === undefined ? existing.phone : input.phone,
      status: input.status ?? existing.status,
    })
    if (!updated) throw new ApiError(404, 'Customer not found.')
    return updated
  } catch (error) {
    if (isDuplicateEntryError(error)) throw new ApiError(409, 'A customer with this email already exists.')
    throw error
  }
}

export async function removeCustomer(id: number): Promise<void> {
  try {
    if (!await customerRepository.deleteCustomer(id)) throw new ApiError(404, 'Customer not found.')
  } catch (error) {
    if (isForeignKeyError(error)) throw new ApiError(409, 'Customer cannot be deleted because related records exist.')
    throw error
  }
}

function isDuplicateEntryError(error: unknown): error is { code: string } { return typeof error === 'object' && error !== null && 'code' in error && error.code === 'ER_DUP_ENTRY' }
function isForeignKeyError(error: unknown): error is { code: string } { return typeof error === 'object' && error !== null && 'code' in error && (error.code === 'ER_ROW_IS_REFERENCED_2' || error.code === 'ER_ROW_IS_REFERENCED') }
