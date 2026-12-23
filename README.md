# Etaxfiler Payroll Data Integration

A Python service that ingests payroll CSV files, validates and deduplicates rows, calculates monthly PAYE, stores an audit trail, and submits newly loaded records to a tax-authority gateway.

## Features

- FastAPI draft and immediate-upload APIs, correction history, filtered run search, employee summaries, and an HTML dashboard.
- Public, read-only synthetic demo endpoints isolated from the main database by `DEMO_DATABASE_URL`.
- Invitation-only administrator accounts with password-plus-email-OTP login, rotating refresh cookies, and role-checked APIs.
- Configurable PAYE rules and `Decimal`-only calculations.
- In-file and cross-run duplicate/conflict detection.
- Configurable gateway batch sizes, stable idempotency keys, retry handling, and persisted receipts/rejections.
- Markdown and HTML data-quality reports.
- CLI commands for ingestion, reports, and safe gateway submission recovery.
- PostgreSQL on Cloud Supabase for deployment; SQLite fixtures for isolated automated tests.
- Reviewed processing and security policies in `config/processing.json` and `config/security.json`.

## Requirements

- Python 3.12
- Git
- Supabase CLI only if you plan to use Cloud Supabase

## Step-by-step setup (Windows PowerShell)

### 1. Clone the repository

```powershell
git clone https://github.com/Mudibo/Data-Integration-Interview.git
Set-Location Data-Integration-Interview
```

### 2. Create a virtual environment and install dependencies

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

All commands below use the virtual environment's Python directly, so PowerShell script activation policy does not need to be changed.

### 3. Configure the environment

The application loads settings from `.env` in the repository root. Do not commit this file or paste its contents into issues, pull requests, or chat.

#### Configure Supabase

1. In the Supabase dashboard, open your project and select **Connect**.
2. Choose the **Session pooler** connection method (port `5432`), then copy the connection details. Use the database password you set for the project, not the anon key or service-role key.
3. Set `DATABASE_URL` in `.env` using the `postgresql+psycopg` driver format:

   ```dotenv
   DATABASE_URL=postgresql+psycopg://postgres.<project_ref>:<url_encoded_database_password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
   ```

   Replace every placeholder with the values from Supabase. URL-encode special characters in the database password before inserting it in the URL. Keep `sslmode=require`.
4. Create a second Supabase project dedicated to the public demo's synthetic data. Set `DEMO_DATABASE_URL` to that project's connection string in the same format. `DATABASE_URL` is for the main admin/operational database; `DEMO_DATABASE_URL` is for the demo API only. The API rejects an identical database target and never falls back to `DATABASE_URL` when the demo URL is missing. Keep both URLs in the API host's environment, never in Vercel or browser configuration.
5. Apply all versioned migrations to both projects before starting the API. Link and push each project separately:

   ```powershell
   supabase login
   supabase link --project-ref <main-project-ref>
   supabase db push
   supabase link --project-ref <demo-project-ref>
   supabase db push
   ```

The demo project must contain only synthetic records. The API's public `/demo` endpoints filter for rows explicitly marked as demo data and return only aggregate counts, non-identifying examples, and mock receipts. Do not point `TEST_DATABASE_URL` or automated tests at either hosted project.

#### Configure Resend email

1. Create or sign in to a Resend account.
2. Add a sending domain in the Resend dashboard and publish the DNS records Resend provides. Wait until the domain is verified.
3. Create an API key in Resend and copy it into `RESEND_API_KEY`.
4. Set `RESEND_FROM` to a sender address on that verified domain, for example `"Etaxfiler <no-reply@example.com>"`. Replace the example with your own verified domain/address.

The API uses Resend to deliver login OTPs, invitations, and password-reset links. A made-up sender or an unverified domain will cause delivery to fail.

#### Generate authentication secrets

Generate a different random secret for each setting. From the repository root in PowerShell, run:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print('JWT_SIGNING_KEY=' + secrets.token_urlsafe(48)); print('OTP_HMAC_PEPPER=' + secrets.token_urlsafe(48)); print('BOOTSTRAP_SUPERADMIN_PASSWORD=' + secrets.token_urlsafe(24))"
```

Copy each output line into the matching field in `.env`. The JWT key and OTP pepper each have more than the required 32 bytes of entropy; the bootstrap password is a separate, strong initial password. Keep them private, do not reuse values, and do not add them to the checked-in JSON configuration files.

#### Set the frontend origin and bootstrap account

For the local Vite frontend, use its normal development origin:

```dotenv
APP_BASE_URL=http://localhost:5173
ALLOWED_FRONTEND_ORIGINS=http://localhost:5173
```

For a deployed frontend, replace these with its actual HTTPS base URL and exact origin (scheme and host, with no path). `APP_BASE_URL` is used to build invitation and password-reset links. `ALLOWED_FRONTEND_ORIGINS` is the CORS allowlist for credentialed browser requests; list multiple exact origins separated by commas.

Set `BOOTSTRAP_SUPERADMIN_EMAIL` to the initial admin's email and `BOOTSTRAP_SUPERADMIN_PASSWORD` to a unique password of at least 12 characters. These values are intentionally blank in `.env.example`; never use a shared or sample password.

After applying the Supabase migrations, run the seed script explicitly once from the repository root:

```powershell
.\.venv\Scripts\python.exe -m scripts.seed_superadmin
```

The script fails clearly if either credential is missing, if the `users` table is absent, or if an account with the bootstrap email already has another role. It creates an active `superadmin` with an Argon2id password hash and `must_change_password=true`. Re-running it for that same superadmin is a no-op; it never resets an existing password or creates a second superadmin. It does not create tables, run on API startup, or seed credentials during deployment automatically. Remove or unset the bootstrap password after successful provisioning.

Keep the existing values for `GATEWAY_URL`, `GATEWAY_TIMEOUT_SECONDS`, `TAX_RULES_PATH`, `PROCESSING_CONFIG_PATH`, `SECURITY_CONFIG_PATH`, and `LOG_LEVEL` unless your local setup requires a change. The policy files contain non-secret behavior settings; secrets belong only in environment variables.

For a no-cloud local run, you can instead set SQLite as the database URL in each PowerShell terminal that runs the API or CLI:

```powershell
$env:DATABASE_URL = "sqlite:///./local-etaxfiler.sqlite"
$env:DEMO_DATABASE_URL = "sqlite:///./local-etaxfiler-demo.sqlite"
```

### 4. Initialize the database

For local SQLite development, create the tables once from the repository root. Set the SQLite environment variable in the same terminal first:

```powershell
.\.venv\Scripts\python.exe -c "from app.db.session import create_all_tables; create_all_tables()"
```

This creates `local-etaxfiler.sqlite` in the repository. It is ignored by Git. This helper is for local development and tests only; it is not the production migration mechanism.

For Cloud Supabase, install the [Supabase CLI](https://supabase.com/docs/guides/cli), then link the project and apply all checked-in migrations as described above:

```powershell
supabase login
supabase link --project-ref <your-project-ref>
supabase db push
```

The versioned migrations in `supabase/migrations/` are the authoritative production schema. Migration `0002_drafts_corrections_auth.sql` adds the draft rows, soft-delete state, correction linkage, auth/session tables, and per-run payroll-record versioning while retaining existing records. Migration `0003_demo_data_isolation.sql` adds the explicit `is_demo` marker used to keep demo reads separate from operational runs. The application does not create production tables at startup. Never use a production database for manual testing or automated tests.

For local SQLite development, initialize the separate demo database as well:

```powershell
$env:DEMO_DATABASE_URL = "sqlite:///./local-etaxfiler-demo.sqlite"
.\.venv\Scripts\python.exe -c "from app.db.session import build_engine, create_all_tables; engine = build_engine('sqlite:///./local-etaxfiler-demo.sqlite'); create_all_tables(engine); engine.dispose()"
.\.venv\Scripts\python.exe -m scripts.seed_demo_data --confirm-demo-target
```

Set the demo URL to the local SQLite file in the same terminal before running the seed command; for a hosted seed, leave it set to the demo project's URL. The command requires `DEMO_DATABASE_URL`, refuses a target that matches `DATABASE_URL`, requires the explicit `--confirm-demo-target` flag, and inserts 5,000 deterministic synthetic run summaries and mock gateway receipts. It is idempotent and does not create or alter tables. Run it only against the isolated demo project after applying migrations. A missing demo URL disables the public demo API rather than redirecting reads to the main database.

### 5. Start the mock gateway

Open a PowerShell terminal at the repository root:

```powershell
.\.venv\Scripts\python.exe mock_gateway.py
```

Keep this terminal open. The mock gateway listens at `http://127.0.0.1:8099`.
Its `GET /health` endpoint can be used for a service health check.

For deployment, run `mock_gateway.py` as a **Render Private Service** in the
same region as the API. Use build command `pip install -r requirements.txt`
and start command `python mock_gateway.py`. Set `HOST=0.0.0.0` and configure
the service port (for example `PORT=10000`). Set the API's `GATEWAY_URL` to
the gateway's internal Render service address, for example
`http://<private-service-host>:10000`. Configure `/health` as the service
health-check path. The gateway is a synthetic mock, not a production tax
authority integration, and its in-memory receipts are lost on restart.

### 6. Start the API

Open a second PowerShell terminal at the repository root. If using SQLite, set the same database URL in this terminal:

```powershell
$env:DATABASE_URL = "sqlite:///./local-etaxfiler.sqlite"
$env:DEMO_DATABASE_URL = "sqlite:///./local-etaxfiler-demo.sqlite"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

If using Supabase, leave `DATABASE_URL` set in `.env` instead. Keep the API terminal open. The API listens at `http://127.0.0.1:8000`.

### 7. Check the app

Open <http://127.0.0.1:8000/docs> for interactive Swagger API documentation. Operational endpoints, including the dashboard, require a bearer access token. Authentication endpoints and the explicitly read-only `/demo` GET endpoints are public. Demo endpoints return `503` until `DEMO_DATABASE_URL` is configured.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/auth/login` | Verify password and send an email OTP |
| `POST` | `/auth/login/otp/verify` | Consume the OTP and issue an access token/refresh cookie |
| `POST` | `/auth/login/otp/resend` | Replace the pending OTP subject to cooldown/rate limits |
| `POST` | `/auth/refresh`, `/auth/logout`, `GET /auth/me` | Rotate/revoke a session and read the current account |
| `POST` | `/auth/invitations`, `GET /auth/invitations`, `DELETE /auth/invitations/{id}` | Superadmin invitation management |
| `POST` | `/auth/register` | Accept a single-use payroll-admin invitation |
| `GET` | `/auth/admins`, `PATCH /auth/admins/{id}` | Superadmin admin-account management |
| `POST` | `/auth/password-reset/request`, `/auth/password-reset/confirm`, `/auth/password/change` | Reset or change an account password |
| `POST` | `/runs` | Upload a CSV and process/submit immediately |
| `POST` | `/runs/drafts` | Parse a CSV into an editable, persisted draft |
| `GET` | `/runs?limit=20&offset=0&search=...&status=...` | Search the full run dataset and return a filtered page |
| `GET` | `/runs/{run_id}` | Read run counts/receipts and draft rows when applicable |
| `PATCH` | `/runs/{run_id}` | Replace and revalidate editable draft rows |
| `POST` | `/runs/{run_id}/process` | Process a draft; gateway batches use stable idempotency keys |
| `DELETE` | `/runs/{run_id}` | Soft-delete an unprocessed draft |
| `POST` | `/runs/{run_id}/corrections` | Calculate a separate linked correction for review (no gateway submission) |
| `GET` | `/runs/{run_id}/exceptions` | Read row-level exceptions; use `include_duplicates=false` to omit duplicate rows |
| `POST` | `/runs/{run_id}/retry-submission` | Retry pending/failed batches with stored payloads and idempotency keys |
| `GET` | `/runs/{run_id}/report?format=markdown` | Return a Markdown report (`html` is also supported) |
| `GET` | `/employees/{pin}/summary` | Return monthly deductions and totals for a valid KRA PIN |
| `GET` | `/` | Render the recent-run dashboard |
| `GET` | `/demo/overview` | Public aggregate metrics and daily processing volume from demo-marked rows only |
| `GET` | `/demo/runs?limit=20&offset=0&search=...&status=...` | Public, paginated synthetic run search and status filtering |
| `GET` | `/demo/runs/{run_id}` | Public sanitized counts, generic validation examples, and mock receipts |
| `GET` | `/demo/reports/sample?format=markdown` | Public sample report (`html` is also supported and can be printed to PDF) containing no employee-level data |

The run-history endpoint defaults to 20 items per page, accepts a maximum `limit` of 100, and returns `items`, `total`, `limit`, and `offset`. Search matches run IDs, filenames, statuses, and employee identifiers/names across the stored dataset, not only the current page. Use the Swagger **Authorize** button with an access token to test protected routes.

The public demo has a separate data path: `/demo` reads only from `DEMO_DATABASE_URL` and only returns rows marked `is_demo`; `/runs`, `/employees`, and the admin workspace use the main `DATABASE_URL` and remain authenticated. Demo routes have no write operations. The two URLs must point to separate database targets; the demo project must never contain real payroll data.

Draft rows retain stable IDs and validation feedback across edits. Processing a draft uses the same payroll pipeline and idempotent gateway batches as immediate uploads. Corrections are complete replacement files saved as separate `correction_pending` runs, linked to the original with a reason and actor; calculated replacement rows are returned for review and are not submitted to the gateway.

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/runs?limit=20&offset=0" -Headers $headers | ConvertTo-Json -Depth 5
```

## Manually test the endpoints

The following examples use the sample CSV and Windows PowerShell. Run them from the repository root while the mock gateway and API are running. The API must have the authentication secrets and an existing account configured. Log in first; the OTP is delivered to the account email.

```powershell
$baseUrl = "http://127.0.0.1:8000"
$email = Read-Host "Admin email"
$password = Read-Host "Admin password"
$loginBody = @{ email = $email; password = $password } | ConvertTo-Json
$challenge = Invoke-RestMethod -Method Post -Uri "$baseUrl/auth/login" -ContentType "application/json" -Body $loginBody
$otp = Read-Host "OTP sent to the registered email"
$webSession = New-Object Microsoft.PowerShell.Commands.WebRequestSession
$verified = Invoke-WebRequest -Method Post -Uri "$baseUrl/auth/login/otp/verify" -ContentType "application/json" -Body (@{ challenge_id = $challenge.challenge_id; otp = $otp } | ConvertTo-Json) -WebSession $webSession
$auth = $verified.Content | ConvertFrom-Json
$headers = @{ Authorization = "Bearer $($auth.access_token)" }
```

The refresh cookie is `Secure` and `HttpOnly`; cookie refresh requires HTTPS and a trusted `Origin`. The browser client should keep the access token in memory only.

### 1. Upload a payroll CSV (`POST /runs`)

```powershell
$run = curl.exe -sS -H "Authorization: Bearer $($auth.access_token)" -F "file=@payroll_sample.csv" "$baseUrl/runs" | ConvertFrom-Json
$run | Format-List id, filename, status, rows_read, rows_loaded, rows_rejected, duplicates_dropped, conflicts
$runId = $run.id
```

Expected sample counts are `64` read, `47` loaded, `11` rejected, `2` duplicates, and `4` conflicts. On successful gateway submission, status is `completed` and `gateway_batches` contains five batches. Keep the value of `$runId` for the following commands.

The mock gateway intentionally returns a transient `503` for every third new idempotency key and a `429` with `Retry-After` for every fifth new key. The client retries these responses with the same key.

### 2. Read run details and gateway receipts (`GET /runs/{run_id}`)

```powershell
Invoke-RestMethod -Method Get -Uri "$baseUrl/runs/$runId" -Headers $headers | ConvertTo-Json -Depth 8
```

Review each batch's `status`, `attempts`, `receipt`, `accepted_count`, and `rejected_count`.

### 3. Read row exceptions (`GET /runs/{run_id}/exceptions`)

By default, the endpoint includes rejected rows, duplicate rows, and conflicts:

```powershell
Invoke-RestMethod -Method Get -Uri "$baseUrl/runs/$runId/exceptions" -Headers $headers | ConvertTo-Json -Depth 8
```

To omit duplicate entries and return only rejected rows and conflicts:

```powershell
Invoke-RestMethod -Method Get -Uri "$baseUrl/runs/$runId/exceptions?include_duplicates=false" -Headers $headers | ConvertTo-Json -Depth 8
```

### 4. Read an employee summary (`GET /employees/{pin}/summary`)

This valid PIN appears in the sample CSV. The endpoint accepts lowercase PINs and normalizes them:

```powershell
Invoke-RestMethod -Method Get -Uri "$baseUrl/employees/a347712782a/summary" -Headers $headers | ConvertTo-Json -Depth 8
```

The response contains the employee's monthly payroll records and totals for gross pay and statutory deductions. An invalid PIN returns `422`; a syntactically valid PIN with no stored records returns `404`.

### 5. Download reports (`GET /runs/{run_id}/report`)

Save and inspect a Markdown report:

```powershell
Invoke-WebRequest -Uri "$baseUrl/runs/$runId/report?format=markdown" -Headers $headers -OutFile ".\outputs\manual-run-report.md"
Get-Content .\outputs\manual-run-report.md
```

Save and open the HTML version:

```powershell
Invoke-WebRequest -Uri "$baseUrl/runs/$runId/report?format=html" -Headers $headers -OutFile ".\outputs\manual-run-report.html"
Start-Process .\outputs\manual-run-report.html
```

### 6. Retry outstanding submissions (`POST /runs/{run_id}/retry-submission`)

For a completed run, this endpoint is a safe no-op because it has no outstanding batches:

```powershell
Invoke-RestMethod -Method Post -Uri "$baseUrl/runs/$runId/retry-submission" -Headers $headers | ConvertTo-Json -Depth 8
```

To exercise recovery, use a fresh local SQLite database. Stop the API with `Ctrl+C`, then restart it in its terminal against a separate database:

```powershell
$env:DATABASE_URL = "sqlite:///./manual-retry.sqlite"
.\.venv\Scripts\python.exe -c "from app.db.session import create_all_tables; create_all_tables()"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Stop the mock gateway before the upload below. The API will retry the failed gateway connection and return a `partial_submission` run. Restart the mock gateway, then retry the stored batch:

```powershell
@'
employee_id,full_name,kra_pin,period,gross_salary
E900,Manual Retry Test,A999999999Z,2026-11,50000
'@ | Set-Content -Encoding utf8 .\manual-retry.csv

$retryRun = curl.exe -sS -H "Authorization: Bearer $($auth.access_token)" -F "file=@manual-retry.csv" "$baseUrl/runs" | ConvertFrom-Json
$retryRun.status
$retryRunId = $retryRun.id

# Restart mock_gateway.py before retrying:
Invoke-RestMethod -Method Post -Uri "$baseUrl/runs/$retryRunId/retry-submission" -Headers $headers | ConvertTo-Json -Depth 8
Remove-Item .\manual-retry.csv
```

The retry should complete the run using the batch's persisted payload and idempotency key.

### 7. Check error responses and interactive docs

```powershell
# Unknown run returns 404:
Invoke-WebRequest -Uri "$baseUrl/runs/no-such-run" -Headers $headers

# Unsupported report format returns 422:
Invoke-WebRequest -Uri "$baseUrl/runs/$runId/report?format=pdf" -Headers $headers
```

PowerShell may display non-2xx responses as terminating errors; inspect the response status and JSON `detail`. Swagger UI at <http://127.0.0.1:8000/docs> also supports **Try it out**. Choose a CSV file for the multipart `file` field on `POST /runs` and provide run IDs or PINs in path parameters for the other routes.

## CLI

Run an ingestion and automatic gateway submission from a terminal configured with the desired `DATABASE_URL`:

```powershell
.\.venv\Scripts\python.exe -m app.cli run payroll_sample.csv
```

Render a report or recover failed gateway batches using the run ID returned by `run`:

```powershell
.\.venv\Scripts\python.exe -m app.cli report <run-id> --format markdown --output outputs\run-report.md
.\.venv\Scripts\python.exe -m app.cli report <run-id> --format html --output outputs\run-report.html
.\.venv\Scripts\python.exe -m app.cli retry-submission <run-id>
```

For SQLite, set `$env:DATABASE_URL = "sqlite:///./local-etaxfiler.sqlite"` in the CLI terminal before running a command, as described in the setup steps.

## Data rules and operational behavior

- CSV rows are normalized and checked against the configured KRA PIN pattern, valid year, and positive salary requirements.
- Identical `(kra_pin, period, gross_salary)` rows are kept once. Conflicting salaries for a key are withheld rather than guessed.
- Previously stored identical rows are skipped; a different stored salary is preserved and the incoming row is recorded as a conflict.
- PAYE and statutory deductions use `Decimal` with configured rounding; rates and tax bands live in `config/tax_rules.json`.
- Run counts satisfy `rows_read = rows_loaded + rows_rejected + duplicates_dropped + conflicts`.
- Only newly loaded rows are submitted. Each batch is persisted before its request, and retries reuse the same `Idempotency-Key`.
- Exhausted gateway retries leave payroll records intact and mark the run `partial_submission`; `retry-submission` resumes only outstanding batches.

## Verification

Run the complete test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Tests use isolated SQLite by default and mock gateway responses, so they require neither Supabase credentials nor a running gateway. `TEST_DATABASE_URL` can point tests at a dedicated PostgreSQL database when required; the test fixture drops its test tables afterward, so never point it at a production database.

The sample fixture audit result is:

| Rows read | Loaded | Rejected | Duplicates dropped | Conflicts |
| ---: | ---: | ---: | ---: | ---: |
| 64 | 47 | 11 | 2 | 4 |

The generated local end-to-end artifacts are [outputs/sample_run_summary.json](outputs/sample_run_summary.json), [outputs/sample_run_exceptions.json](outputs/sample_run_exceptions.json), and [outputs/sample_run_report.md](outputs/sample_run_report.md). They were generated using SQLite and the local mock gateway. The exception output contains raw sample row data; do not publish reports generated from real payroll uploads.

A live Supabase/PostgreSQL check requires an explicitly configured, isolated project and is not part of the credential-free test suite.

## Design decisions and assumptions

### Design decisions

- Keep routes thin: validation and orchestration belong to services, and SQL belongs to repositories.
- Persist accepted payroll and exception data before gateway calls so network failures do not discard ingestion results.
- Store each batch's exact payload before submission and use a deterministic idempotency key to make recovery safe.
- Prefer a visible `partial_submission` state over silently dropping gateway failures.
- Keep cloud credentials out of source control; use `.env` locally and `.env.example` as the template.

### Assumptions

- The input CSV contains a header row and the required payroll columns; malformed headers reject the upload.
- Payroll periods must normalize to the tax year configured in `config/tax_rules.json` (2026 in the supplied configuration).
- `(kra_pin, period)` identifies a unique payroll record. Identical salaries are duplicates; differing salaries are conflicts and are not guessed.
- Only newly inserted records are submitted to the gateway. Re-running the same file does not submit previously stored records again.
- The mock gateway is a local stand-in for the tax authority and does not provide production credentials or validate a live Supabase integration.

## What I would do with more time

- Add authenticated access and role-based authorization before exposing payroll endpoints.
- Add concurrency tests around simultaneous runs that contain the same `(kra_pin, period)`.

## How I worked

I used GitHub Copilot and Antigravity to set up the boilerplate and explore design choices. I reviewed the generated changes, ran the test suite and local end-to-end check, and kept business rules in a configuration file.
