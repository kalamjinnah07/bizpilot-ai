import type { RequestHandler } from 'express'
import { z } from 'zod'
import * as taskService from '../services/task.service.js'

const taskIdSchema = z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER)
const taskStatusSchema = z.enum(['todo', 'in_progress', 'completed', 'cancelled'])
const taskPrioritySchema = z.enum(['low', 'medium', 'high'])
const paginationSchema = z.object({
  page: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER).default(1),
  limit: z.coerce.number().int().min(1).max(100).default(20),
  status: taskStatusSchema.optional(),
  priority: taskPrioritySchema.optional(),
  search: z.string().trim().max(255).optional(),
}).strict()

const dateSchema = z.string().regex(/^\d{4}-\d{2}-\d{2}$/).refine((value) => {
  const [year, month, day] = value.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, day))
  return year >= 1000 && date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day
}, 'Enter a valid date.')

const descriptionSchema = z.string()
  .trim()
  .refine((value) => Buffer.byteLength(value, 'utf8') <= 65535, 'Description is too long.')
  .transform((value) => value || null)
  .nullable()
  .optional()

const taskBodySchema = z.object({
  title: z.string().trim().min(1).max(255),
  description: descriptionSchema,
  status: taskStatusSchema.optional(),
  priority: taskPrioritySchema.optional(),
  customer_id: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER).nullable().optional(),
  due_date: dateSchema.nullable().optional(),
}).strict()

export const listTasks: RequestHandler = async (req, res, next) => {
  try {
    const { page, limit, ...filters } = paginationSchema.parse(req.query)
    const result = await taskService.listTasks(page, limit, filters)
    res.status(200).json({ success: true, data: result })
  } catch (error) { next(error) }
}

export const getTask: RequestHandler = async (req, res, next) => {
  try {
    const task = await taskService.getTask(taskIdSchema.parse(req.params.id))
    res.status(200).json({ success: true, data: task })
  } catch (error) { next(error) }
}

export const createTask: RequestHandler = async (req, res, next) => {
  try {
    const task = await taskService.addTask(taskBodySchema.parse(req.body))
    res.status(201).json({ success: true, data: task })
  } catch (error) { next(error) }
}

export const updateTask: RequestHandler = async (req, res, next) => {
  try {
    const id = taskIdSchema.parse(req.params.id)
    const task = await taskService.replaceTask(id, taskBodySchema.parse(req.body))
    res.status(200).json({ success: true, data: task })
  } catch (error) { next(error) }
}

export const deleteTask: RequestHandler = async (req, res, next) => {
  try {
    const id = taskIdSchema.parse(req.params.id)
    await taskService.removeTask(id)
    res.status(200).json({ success: true, data: { id } })
  } catch (error) { next(error) }
}
