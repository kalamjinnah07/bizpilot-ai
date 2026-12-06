import type { RequestHandler } from 'express'
import { z } from 'zod'
import * as invoiceService from '../services/invoice.service.js'

const invoiceIdSchema = z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER)
const invoiceStatusSchema = z.enum(['draft', 'pending', 'paid', 'overdue', 'cancelled'])
const paginationSchema = z.object({
  page: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER).default(1),
  limit: z.coerce.number().int().min(1).max(100).default(20),
  status: invoiceStatusSchema.optional(),
  customer_id: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER).optional(),
  search: z.string().trim().max(40).optional(),
}).strict()

const dateSchema = z.string().regex(/^\d{4}-\d{2}-\d{2}$/).refine((value) => {
  const [year, month, day] = value.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, day))
  return year >= 1000 && date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day
}, 'Enter a valid date.')

const paidAtSchema = z.string().regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?$/).refine((value) => {
  const [date, time] = value.split('T')
  const [year, month, day] = date.split('-').map(Number)
  const [hour, minute, second = 0] = time.split(':').map(Number)
  const parsedDate = new Date(Date.UTC(year, month - 1, day))
  return year >= 1000 &&
    parsedDate.getUTCFullYear() === year && parsedDate.getUTCMonth() === month - 1 && parsedDate.getUTCDate() === day &&
    hour <= 23 && minute <= 59 && second <= 59
}, 'Enter a valid payment date and time.')

const amountSchema = z.coerce.number().finite().min(0.01).max(9999999999.99).refine(
  (value) => Math.abs(value * 100 - Math.round(value * 100)) < 0.0000001,
  'Amount must have no more than two decimal places.',
)

const invoiceBodySchema = z.object({
  invoice_number: z.string().trim().min(1).max(40),
  customer_id: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER),
  amount: amountSchema,
  currency: z.string().trim().regex(/^[A-Za-z]{3}$/).transform((value) => value.toUpperCase()).optional(),
  status: invoiceStatusSchema.optional(),
  due_date: dateSchema,
  paid_at: paidAtSchema.nullable().optional(),
}).strict()

export const listInvoices: RequestHandler = async (req, res, next) => {
  try {
    const { page, limit, ...filters } = paginationSchema.parse(req.query)
    const result = await invoiceService.listInvoices(page, limit, filters)
    res.status(200).json({ success: true, data: result })
  } catch (error) { next(error) }
}

export const getInvoice: RequestHandler = async (req, res, next) => {
  try {
    const invoice = await invoiceService.getInvoice(invoiceIdSchema.parse(req.params.id))
    res.status(200).json({ success: true, data: invoice })
  } catch (error) { next(error) }
}

export const createInvoice: RequestHandler = async (req, res, next) => {
  try {
    const invoice = await invoiceService.addInvoice(invoiceBodySchema.parse(req.body))
    res.status(201).json({ success: true, data: invoice })
  } catch (error) { next(error) }
}

export const updateInvoice: RequestHandler = async (req, res, next) => {
  try {
    const id = invoiceIdSchema.parse(req.params.id)
    const invoice = await invoiceService.replaceInvoice(id, invoiceBodySchema.parse(req.body))
    res.status(200).json({ success: true, data: invoice })
  } catch (error) { next(error) }
}

export const deleteInvoice: RequestHandler = async (req, res, next) => {
  try {
    const id = invoiceIdSchema.parse(req.params.id)
    await invoiceService.removeInvoice(id)
    res.status(200).json({ success: true, data: { id } })
  } catch (error) { next(error) }
}
