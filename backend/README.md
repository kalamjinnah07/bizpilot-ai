# BizPilot API

## Setup

1. Copy `.env.example` to `.env` and replace only the local database values. `.env` is ignored by Git.
2. Create the empty database named by `DB_NAME`, for example: `CREATE DATABASE bizpilot_ai CHARACTER SET utf8mb4;`.
3. Install dependencies: `npm.cmd install`.
4. Create tables: `npm.cmd run db:setup`.
5. Add clearly labelled demo records: `npm.cmd run seed`.
6. Start the API: `npm.cmd run dev`.

The frontend origin defaults to `http://localhost:5173`; change `FRONTEND_URL` only when the frontend is served elsewhere.

## API

`GET /api/health` returns the service health and does not connect to MySQL, so it can be used for deployment checks.
