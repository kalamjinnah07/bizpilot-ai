import { Router } from 'express'
import { createInvoice, deleteInvoice, getInvoice, listInvoices, updateInvoice } from '../controllers/invoice.controller.js'

export const invoiceRouter = Router()
invoiceRouter.get('/', listInvoices)
invoiceRouter.get('/:id', getInvoice)
invoiceRouter.post('/', createInvoice)
invoiceRouter.put('/:id', updateInvoice)
invoiceRouter.delete('/:id', deleteInvoice)
