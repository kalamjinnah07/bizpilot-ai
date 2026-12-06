import { Router } from 'express'
import { customerRouter } from './customer.routes.js'
import { dashboardRouter } from './dashboard.routes.js'
import { healthRouter } from './health.routes.js'
import { invoiceRouter } from './invoice.routes.js'
import { taskRouter } from './task.routes.js'
export const apiRouter = Router()
apiRouter.use(healthRouter)
apiRouter.use('/dashboard', dashboardRouter)
apiRouter.use('/customers', customerRouter)
apiRouter.use('/invoices', invoiceRouter)
apiRouter.use('/tasks', taskRouter)
