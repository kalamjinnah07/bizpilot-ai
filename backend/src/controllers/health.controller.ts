import type { RequestHandler } from 'express'
import { ApiError } from '../errors/ApiError.js'
import { getDatabaseHealthStatus, getHealthStatus } from '../services/health.service.js'
export const getHealth: RequestHandler = (_req, res) => { res.status(200).json({ success: true, data: getHealthStatus() }) }
export const getDatabaseHealth: RequestHandler = async (_req, res, next) => {
  try {
    const status = await getDatabaseHealthStatus()
    res.status(status.schemaReady ? 200 : 503).json({ success: status.schemaReady, data: status })
  } catch {
    next(new ApiError(503, 'Database connectivity check failed.'))
  }
}
