# Etaxfiler React frontend

The frontend is a responsive React dashboard powered by Vite. It connects to
the payroll API for run history, employee summaries, file uploads, exceptions,
and gateway retries. The mobile-first interface uses larger black text and
adapts its navigation, tables, and forms to phone-sized screens. Run reports are
generated as formatted PDFs in the browser.

## Requirements

- Node.js 22.12 or newer (or 20.19 or newer)
- npm
- The Python API and mock gateway for live payroll data

For the full backend setup and tax configuration, see the
[repository README](../README.md).

## Step-by-step local setup

### 1. Prepare a local database

Open PowerShell at the repository root. Set the local SQLite URL and create the
development tables:

```powershell
$env:DATABASE_URL = "sqlite:///./local-etaxfiler.sqlite"
.\.venv\Scripts\python.exe -c "from app.db.session import create_all_tables; create_all_tables()"
```

This uses the ignored local SQLite database. Do not use a production database
for development.

### 2. Start the mock gateway

Open a second PowerShell terminal at the repository root and run:

```powershell
.\.venv\Scripts\python.exe mock_gateway.py
```

Keep the terminal open. The mock gateway listens at `http://127.0.0.1:8099`.

### 3. Start the payroll API

Open a third PowerShell terminal at the repository root. Configure the same
SQLite URL in this terminal and start FastAPI:

```powershell
$env:DATABASE_URL = "sqlite:///./local-etaxfiler.sqlite"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Keep the terminal open. The API listens at `http://127.0.0.1:8000`; its
interactive documentation is at `http://127.0.0.1:8000/docs`.

### 4. Install and start the frontend

Open another PowerShell terminal at the repository root:

```powershell
Set-Location frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

Open the local URL printed by Vite (normally `http://localhost:5173`). The
development server proxies frontend `/api` requests to the backend at
`http://127.0.0.1:8000`, so no browser CORS configuration is needed locally.
To use a different backend, update `VITE_API_PROXY_TARGET` in `.env.local`.

### 5. Try the dashboard

Select **Upload payroll** and choose a payroll CSV. The dashboard displays
processing totals, rejected/conflicting rows, batch receipts, and any
submissions that can be retried. The **Reports** page or a run's detail panel
can download a professionally formatted PDF containing run totals, exception
reasons, and gateway batches. Raw payroll rows are not included in the PDF.

## Quality checks

From the `frontend` folder, run:

```powershell
npm test
npm run lint
npm run build
```

## Deployment configuration

Set `VITE_API_BASE_URL` to the deployed API base URL when building for
production. If the frontend and API are on different origins, configure the
API deployment to allow the frontend origin. Never put database credentials or
other secrets in Vite environment variables; `VITE_*` values are included in
the browser bundle.
