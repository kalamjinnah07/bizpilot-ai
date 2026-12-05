import { app } from './app.js'
import { env } from './config/env.js'
import { closeDatabasePool } from './config/database.js'

const server = app.listen(env.PORT, () => console.log(`BizPilot API listening on http://localhost:${env.PORT}`))
const shutdown = () => server.close(() => { closeDatabasePool().finally(() => process.exit(0)) })
process.on('SIGINT', shutdown)
process.on('SIGTERM', shutdown)
