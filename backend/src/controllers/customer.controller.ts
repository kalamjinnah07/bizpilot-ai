import type { RequestHandler } from 'express'
import { z } from 'zod'
import * as customerService from '../services/customer.service.js'

const customerIdSchema = z.coerce.number().int().positive()
const paginationSchema = z.object({ page: z.coerce.number().int().positive().default(1), limit: z.coerce.number().int().min(1).max(100).default(20) })
const customerBodySchema = z.object({
  name: z.string().trim().min(1).max(120),
  email: z.string().trim().email().max(190).transform((value) => value.toLowerCase()),
  company: z.string().trim().min(1).max(160),
  phone: z.string().trim().min(1).max(30).nullable().optional(),
  status: z.enum(['active', 'inactive']).optional(),
}).strict()

export const listCustomers: RequestHandler = async (req, res, next) => {
  try {
    const { page, limit } = paginationSchema.parse(req.query)
    const result = await customerService.listCustomers(page, limit)
    res.status(200).json({ success: true, data: result })
  } catch (error) { next(error) }
}

export const getCustomer: RequestHandler = async (req, res, next) => {
  try {
    const customer = await customerService.getCustomer(customerIdSchema.parse(req.params.id))
    res.status(200).json({ success: true, data: customer })
  } catch (error) { next(error) }
}

export const createCustomer: RequestHandler = async (req, res, next) => {
  try {
    const customer = await customerService.addCustomer(customerBodySchema.parse(req.body))
    res.status(201).json({ success: true, data: customer })
  } catch (error) { next(error) }
}

export const updateCustomer: RequestHandler = async (req, res, next) => {
  try {
    const id = customerIdSchema.parse(req.params.id)
    const customer = await customerService.replaceCustomer(id, customerBodySchema.parse(req.body))
    res.status(200).json({ success: true, data: customer })
  } catch (error) { next(error) }
}

export const deleteCustomer: RequestHandler = async (req, res, next) => {
  try {
    const id = customerIdSchema.parse(req.params.id)
    await customerService.removeCustomer(id)
    res.status(200).json({ success: true, data: { id } })
  } catch (error) { next(error) }
}
