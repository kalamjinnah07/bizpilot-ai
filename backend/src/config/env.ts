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
})

export const env = envSchema.parse(process.env)

export function getDatabaseEnv() {
  if (!env.DB_HOST || !env.DB_NAME || !env.DB_USER || env.DB_PASSWORD === undefined) {
    throw new Error('Database configuration is incomplete. Set DB_HOST, DB_NAME, DB_USER, and DB_PASSWORD in backend/.env.')
  }
  return { host: env.DB_HOST, port: env.DB_PORT, database: env.DB_NAME, user: env.DB_USER, password: env.DB_PASSWORD }
}
