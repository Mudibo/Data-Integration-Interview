# Etaxfiler React frontend

The Vite/React frontend provides a public, read-only synthetic demo and a
protected administrator workspace. Admins can manage draft payroll uploads,
search run history, review audit details, create corrections, retry gateway
submissions, manage invited administrators, and download PDF reports. The
responsive interface supports keyboard navigation and phone-sized screens.

## Requirements and setup

- Node.js 22.12 or newer (or 20.19 or newer) and npm.
- A running FastAPI service for authenticated payroll workflows.
- The isolated demo database and seeded synthetic data for the public demo.

For backend, Supabase, Resend, secret generation, database migrations, and
superadmin bootstrap instructions, follow the [repository setup guide](../README.md).
The demo is served through the backend and reads only from `DEMO_DATABASE_URL`;
the browser never receives either database URL.

### Start locally (PowerShell)

1. Complete the API and database setup in the repository README. To use the
   local SQLite demo, create its schema and seed its synthetic records as
   described there. Configure and start the mock gateway if you want to test
   processing.
2. In separate repository-root terminals, run the API and (optionally) gateway:

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   .\.venv\Scripts\python.exe mock_gateway.py
   ```

3. In another terminal:

   ```powershell
   Set-Location frontend
   Copy-Item .env.example .env.local
   npm install
   npm run dev
   ```

4. Open the Vite URL (normally `http://localhost:5173`). The landing page
   offers **Explore demo** and **Admin sign in**. The demo is unauthenticated
   and read-only. Administrator access uses the configured bootstrap
   superadmin, email/password, and email OTP. On first sign-in, change the
   bootstrap password before continuing.

Vite proxies `/api` requests to `http://127.0.0.1:8000`. Change
`VITE_API_PROXY_TARGET` in `.env.local` for a different local API. In
production, set `VITE_API_BASE_URL` to the API base URL and allow the frontend
origin in the API CORS configuration. Never put database URLs, signing keys,
or other secrets in `VITE_*` variables; those values are included in the
browser bundle.

## Workflow walkthrough

1. Select **Explore demo** to inspect synthetic metrics, search/filter sample
   runs, open sanitized run details, and preview or download the sample report.
   The persistent banner identifies this view as read-only.
2. Select **Admin sign in**, enter administrator credentials, then verify the
   emailed OTP. Invited payroll admins accept their invitation and set a
   password; superadmins can invite, revoke, deactivate, or reactivate admins.
3. In the workspace, upload a CSV to create a draft. Open its details to review
   validation feedback, edit or remove rows, save, and use Undo/Redo to persist
   earlier versions. Explicitly process or discard the draft when ready.
4. Search run history and filter by status; search is sent to the API across
   the complete dataset. Processed runs remain audit records. Use the
   correction action to create a linked correction rather than changing the
   original run. Download the run PDF or retry outstanding gateway batches
   where available.
5. Press **Ctrl/Cmd+K** to open the command palette. Search commands and use
   the arrow keys and Enter to navigate without a mouse.

Do not use real payroll records in the demo or test database. The public demo
must contain synthetic records only.

## Design decisions

- All application source modules use TypeScript/TSX and strict type checking.
- The API client keeps access JWTs in module memory only; it uses the
  HttpOnly refresh cookie when a request receives `401` and clears the session
  if refresh fails. OTPs and access tokens are not written to browser storage.
- Admin API calls use bearer authentication. Explicit demo requests are
  unauthenticated and read-only; the backend enforces the database boundary.
- Drafts are editable, but processed runs are immutable. Corrections create a
  separately linked audit record.
- The frontend uses same-origin `/api` during local development and does not
  connect directly to PostgreSQL.

## Quality checks

Run from `frontend`:

```powershell
npm test
npm run lint
npm run typecheck
npm run build
```

Tests use Vitest, jsdom, and Testing Library. Keep additions focused on
observable user behavior and API lifecycle/error cases.

## AI-assisted development

AI coding assistance may be used to explore implementation options and draft
changes. Review generated code and dependency changes, verify API contracts
against the backend, run the quality checks above, and never paste secrets or
real payroll data into prompts. Tests—not generated explanations—are the
verification for behavior.

## Future improvements

- Add browser-level end-to-end coverage for invitation/OTP email delivery and
  the full draft-to-correction flow.
- Run measured usability and accessibility checks at desktop and mobile
  breakpoints.
- Validate search responsiveness against the hosted 5,000-record synthetic
  demo dataset as part of deployment smoke tests.
