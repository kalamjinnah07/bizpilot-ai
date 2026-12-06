# BizPilot AI

BizPilot AI is a Buildathon 1.0 project exploring a focused business command centre for small teams. It presents essential business information—customers, invoices, activities, automations, reports, and future AI workflows—in one clear workspace.

> **Project status:** Customer, invoice, and task management plus the dashboard summary are connected to the Express API and MariaDB database. The historical revenue chart and other prototype areas may still use demo data. There is no authentication flow or LLM integration.

## Problem statement

Small businesses often manage invoicing, customer updates, recurring work, and reporting across disconnected tools. BizPilot AI aims to provide a single, approachable control centre for viewing business operations now and, in later phases, safely automating approved workflows with AI assistance.

## Implemented features

### Frontend experience

- Responsive SaaS dashboard built with React, TypeScript, and Ant Design.
- Collapsible sidebar navigation for Dashboard, Invoices, Customers, Tasks, AI Assistant, Automations, Reports, and Settings.
- Live dashboard summary cards, audit-log activity feed, and operational counts; the historical revenue chart remains labelled demo data.
- Customer, invoice, and task management tables with responsive horizontal scrolling, pagination, filtering, and accessible loading/error/empty states.
- Customer, invoice, task, and dashboard data are loaded from the backend; other prototype areas may still use demo data.
- Accessible navigation landmarks, icon labels, status messaging, and disabled controls for unavailable actions.
- Functional client-side navigation using React Router.
- An AI Assistant screen that explicitly reports its unconnected state; it does **not** fabricate answers.

### Backend APIs

- Express and TypeScript API with health, customer, invoice, task, and dashboard summary routes, centralized error handling, and parameterized MariaDB queries.
- Customer, invoice, and task CRUD operations with Zod validation and pagination; task and invoice lists support filtering.
- `GET /api/dashboard/summary` returns independent customer, invoice, and task aggregates plus recent audit-log records.
- Invoice and task requests use the existing tables and respect their customer foreign keys; the application does not modify the database schema.

## Planned features

- Add authentication and roles to the existing API.
- Expand database-backed features beyond customer, invoice, and task management.
- Add user authentication, roles, and audit history.
- Implement document ingestion, retrieval-augmented generation (RAG), and a governed LLM integration.
- Add explicit user approval workflows before any automated external action.
- Replace remaining demo metrics, reports, and automations with live data.
- Add automated tests, monitoring, deployment configuration, and role-aware settings.

## Technology stack

| Area | Technology |
| --- | --- |
| Frontend | React 19, TypeScript, Vite |
| UI and icons | Ant Design, Ant Design Icons |
| Navigation | React Router |
| Backend | Node.js, Express, TypeScript |
| Database preparation | MySQL via `mysql2` |
| Planned AI layer | Python, RAG, LLM provider integration |

## Project structure

```text
bizpilot-ai/
├── src/                 # React pages, components, demo data, and types
├── public/              # Static Vite assets
├── backend/             # Express API and MariaDB integration
├── package.json         # Frontend scripts and dependencies
└── README.md
```

## Run the frontend

### Prerequisites

- Node.js 20 or newer
- npm

### Setup

```bash
npm install
npm run dev
```

Open the local URL printed by Vite, normally `http://localhost:5173`.

### Quality checks

```bash
npm run lint
npm run build
```

If PowerShell blocks `npm.ps1` on Windows, use `npm.cmd` in place of `npm`.

## Backend scaffold setup (optional; not required to run the frontend)

1. Enter `backend/` and copy `.env.example` to `.env`.
2. Set your own local MySQL credentials in `.env`. Never commit this file.
3. Create the configured empty database.
4. Install and build:

```bash
cd backend
npm install
npm run build
```

The intended development commands are `npm run db:setup`, `npm run seed`, and `npm run dev`. Database commands require a configured, running MySQL instance and have not been validated as part of the frontend prototype.

## Security notes

- `.env` and `.env.*` are ignored by Git; `.env.example` is safe to commit as a template.
- Do not add API keys, database passwords, private keys, or production exports to the repository.
- The current UI contains demonstration-only data and no real customer data.

## Buildathon submission notes

For a fair demo, present the responsive dashboard and navigation as the completed Phase 1 work. Describe AI automation, RAG, database persistence, and live integrations as planned next steps unless they have been separately implemented and tested.
