import 'dotenv/config'
import { z } from 'zod'

const envSchema = z.object({
  PORT: z.coerce.number().int().min(1).max(65535).default(4000),
  NODE_ENV: z.enum(['development', 'test', 'production']).default('development'),
  FRONTEND_URL: z.string().url().default('http://localhost:5173'),
  DB_HOST: z.string().min(1).optional(),
  DB_PORT: z.coerce.number().int().min(1).max(65535).default(3306),
  DB_NAME: z.string().min(1).optional(),
  DB_USER: z.string().min(1).optional(),
  DB_PASSWORD: z.string().optional(),
  // Python AI service (reached only from this server, never from the browser). Its default port is 8001.
  AI_SERVICE_URL: z.string().url().refine((value) => /^https?:\/\//.test(value), 'AI_SERVICE_URL must be http(s).').default('http://127.0.0.1:8001'),
  AI_SERVICE_TIMEOUT_MS: z.coerce.number().int().min(1000).max(120000).default(30000),
  AI_UPLOAD_MAX_BYTES: z.coerce.number().int().min(1024).max(10 * 1024 * 1024).default(10 * 1024 * 1024),
})

export const env = envSchema.parse(process.env)

export function getDatabaseEnv() {
  if (!env.DB_HOST || !env.DB_NAME || !env.DB_USER || env.DB_PASSWORD === undefined) {
    throw new Error('Database configuration is incomplete. Set DB_HOST, DB_NAME, DB_USER, and DB_PASSWORD in backend/.env.')
  }
  return { host: env.DB_HOST, port: env.DB_PORT, database: env.DB_NAME, user: env.DB_USER, password: env.DB_PASSWORD }
}
