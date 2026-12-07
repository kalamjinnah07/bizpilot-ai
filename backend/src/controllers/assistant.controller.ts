import type { RequestHandler } from 'express'
import multer from 'multer'
import { env } from '../config/env.js'
import { ApiError } from '../errors/ApiError.js'
import { answerQuestion, answerRequestSchema, getAssistantStatus, uploadAndIndexDocument } from '../services/assistant.service.js'

const MAX_FILENAME = 255
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: env.AI_UPLOAD_MAX_BYTES, files: 1, fields: 0, parts: 1 },
  fileFilter: (_req, file, callback) => {
    const isPdfName = /\.pdf$/i.test(file.originalname)
    const isPdfType = file.mimetype === 'application/pdf'
    if (!isPdfName || !isPdfType) return callback(new ApiError(415, 'Only PDF files (.pdf, application/pdf) are accepted.'))
    callback(null, true)
  },
}).single('file')

/** Runs multer and converts its errors into the API's standard error shape. */
export const parseUpload: RequestHandler = (req, res, next) => {
  upload(req, res, (error: unknown) => {
    if (!error) return next()
    if (error instanceof ApiError) return next(error)
    if (error instanceof multer.MulterError) {
      return next(error.code === 'LIMIT_FILE_SIZE'
        ? new ApiError(413, `The PDF is too large. The maximum size is ${Math.floor(env.AI_UPLOAD_MAX_BYTES / (1024 * 1024))} MB.`)
        : new ApiError(400, 'Upload exactly one PDF file in the "file" field.'))
    }
    next(new ApiError(400, 'The upload could not be read.'))
  })
}

export const uploadDocument: RequestHandler = async (req, res, next) => {
  try {
    const file = req.file
    if (!file || file.size === 0) throw new ApiError(400, 'Choose a PDF file to upload.')
    if (file.originalname.length > MAX_FILENAME) throw new ApiError(400, 'The file name is too long.')
    if (file.buffer.subarray(0, 5).toString('latin1') !== '%PDF-') throw new ApiError(400, 'The file is not a valid PDF.')
    res.status(201).json({ success: true, data: await uploadAndIndexDocument(file) })
  } catch (error) {
    next(error)
  }
}

export const askQuestion: RequestHandler = async (req, res, next) => {
  try {
    const parsed = answerRequestSchema.safeParse(req.body)
    if (!parsed.success) throw new ApiError(400, parsed.error.issues[0]?.message ?? 'The request is invalid.')
    res.status(200).json({ success: true, data: await answerQuestion(parsed.data) })
  } catch (error) {
    next(error)
  }
}

export const assistantStatus: RequestHandler = async (_req, res, next) => {
  try {
    res.status(200).json({ success: true, data: await getAssistantStatus() })
  } catch (error) {
    next(error)
  }
}
