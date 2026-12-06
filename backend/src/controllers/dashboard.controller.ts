import type { RequestHandler } from 'express'
import * as dashboardService from '../services/dashboard.service.js'

export const getDashboardSummary: RequestHandler = async (_req, res, next) => {
  try {
    const summary = await dashboardService.getDashboardSummary()
    res.status(200).json({ success: true, data: summary })
  } catch (error) { next(error) }
}
