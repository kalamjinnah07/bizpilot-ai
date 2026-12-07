import { Router } from 'express'
import { askQuestion, assistantStatus, parseUpload, uploadDocument } from '../controllers/assistant.controller.js'

export const assistantRouter = Router()
assistantRouter.get('/status', assistantStatus)
assistantRouter.post('/documents', parseUpload, uploadDocument)
assistantRouter.post('/answer', askQuestion)
