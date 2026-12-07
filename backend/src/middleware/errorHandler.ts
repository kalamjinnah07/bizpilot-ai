import type { ErrorRequestHandler, RequestHandler } from 'express'
import { ZodError } from 'zod'
import { env } from '../config/env.js'
import { ApiError } from '../errors/ApiError.js'

export const notFoundHandler: RequestHandler = (req, _res, next) => next(new ApiError(404, `Route ${req.method} ${req.originalUrl} was not found.`))

export const errorHandler: ErrorRequestHandler = (error, _req, res, next) => {
  void next
  const malformedJson = (error as { type?: string } | null)?.type === 'entity.parse.failed'
  const statusCode = error instanceof ApiError ? error.statusCode : error instanceof ZodError || malformedJson ? 400 : 500
  const message = malformedJson ? 'The request body is not valid JSON.' : error instanceof ApiError || error instanceof ZodError ? error.message : 'An unexpected server error occurred.'
  if (statusCode === 500) console.error(error)
  res.status(statusCode).json({ success: false, error: { message, ...(env.NODE_ENV !== 'production' && error instanceof ApiError && error.details ? { details: error.details } : {}) } })
}
