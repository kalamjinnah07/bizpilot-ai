import { Router } from 'express'
import { createCustomer, deleteCustomer, getCustomer, listCustomers, updateCustomer } from '../controllers/customer.controller.js'

export const customerRouter = Router()
customerRouter.get('/', listCustomers)
customerRouter.get('/:id', getCustomer)
customerRouter.post('/', createCustomer)
customerRouter.put('/:id', updateCustomer)
customerRouter.delete('/:id', deleteCustomer)
