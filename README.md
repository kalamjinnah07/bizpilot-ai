# BizPilot AI

BizPilot AI is a Buildathon 1.0 project exploring a focused business command centre for small teams. It presents essential business information—customers, invoices, activities, automations, reports, and future AI workflows—in one clear workspace.

> **Project status:** Phase 1 frontend prototype. All dashboard figures and records are clearly labelled demo data. There is no live database, authentication flow, LLM integration, or AI-generated response in the running frontend.

## Problem statement

Small businesses often manage invoicing, customer updates, recurring work, and reporting across disconnected tools. BizPilot AI aims to provide a single, approachable control centre for viewing business operations now and, in later phases, safely automating approved workflows with AI assistance.

## Implemented features

### Frontend experience

- Responsive SaaS dashboard built with React, TypeScript, and Ant Design.
- Collapsible sidebar navigation for Dashboard, Invoices, Customers, AI Assistant, Automations, Reports, and Settings.
- Dashboard metrics, revenue visualisation, recent invoices, and business activity feed.
- Customer and invoice data tables with responsive horizontal scrolling and accessible empty states.
- Clearly labelled demo data throughout the interface.
- Accessible navigation landmarks, icon labels, status messaging, and disabled controls for unavailable actions.
- Functional client-side navigation using React Router.
- An AI Assistant screen that explicitly reports its unconnected state; it does **not** fabricate answers.

### Backend scaffold (not an integrated product feature)

The repository includes a separate `backend/` Express and TypeScript scaffold with a health route, CORS configuration, central error handling, and MySQL schema/seed scripts. It is not connected to the frontend, and MySQL functionality has not been tested against a running database. It should not be represented as a completed backend feature for this submission.

## Planned features

- Connect the React interface to authenticated Express API endpoints.
- Provision and test MySQL migrations, persistence, and seed data in a real database.
- Add user authentication, roles, and audit history.
- Implement document ingestion, retrieval-augmented generation (RAG), and a governed LLM integration.
- Add explicit user approval workflows before any automated external action.
- Replace all demo metrics, invoices, customers, reports, and automations with live data.
- Add automated tests, monitoring, deployment configuration, and role-aware settings.

## Technology stack

| Area | Technology |
| --- | --- |
| Frontend | React 19, TypeScript, Vite |
| UI and icons | Ant Design, Ant Design Icons |
| Navigation | React Router |
| Backend scaffold | Node.js, Express, TypeScript |
| Database preparation | MySQL via `mysql2` |
| Planned AI layer | Python, RAG, LLM provider integration |

## Project structure

```text
bizpilot-ai/
├── src/                 # React pages, components, demo data, and types
├── public/              # Static Vite assets
├── backend/             # Unintegrated Express/MySQL preparation scaffold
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
