# Etaxfiler Payroll Data Integration

A Python service that ingests payroll CSV files, validates and deduplicates rows, calculates monthly PAYE, stores an audit trail, and submits newly loaded records to a tax-authority gateway.

## Features

- FastAPI upload and run APIs, employee summaries, and an HTML dashboard.
- Configurable PAYE rules and `Decimal`-only calculations.
- In-file and cross-run duplicate/conflict detection.
- Gateway batches of 10 records, stable idempotency keys, retry handling, and persisted receipts/rejections.
- Markdown and HTML data-quality reports.
- CLI commands for ingestion, reports, and safe gateway submission recovery.
- PostgreSQL on Cloud Supabase for deployment; SQLite fixtures for isolated automated tests.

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

For a no-cloud local run, set SQLite as the database URL in each PowerShell terminal that runs the API or CLI:

```powershell
$env:DATABASE_URL = "sqlite:///./local-etaxfiler.sqlite"
```

The `.env` template shows the Cloud Supabase URL format. To use Supabase instead, replace the placeholder `DATABASE_URL` in `.env` with your project's Session Pooler URI (port `5432`, `sslmode=require`). Never commit `.env` or database credentials.

### 4. Initialize the database

For local SQLite development, create the tables once from the repository root. Set the SQLite environment variable in the same terminal first:

```powershell
.\.venv\Scripts\python.exe -c "from app.db.session import create_all_tables; create_all_tables()"
```

This creates `local-etaxfiler.sqlite` in the repository. It is ignored by Git. This helper is for local development and tests only; it is not the production migration mechanism.

For Cloud Supabase, install the [Supabase CLI](https://supabase.com/docs/guides/cli), then link the project and apply the checked-in migration:

```powershell
supabase login
supabase link --project-ref <your-project-ref>
supabase db push
```

The migration in `supabase/migrations/` is the authoritative production schema. The application does not create production tables at startup. Never use a production database for manual testing or automated tests.

### 5. Start the mock gateway

Open a PowerShell terminal at the repository root:

```powershell
.\.venv\Scripts\python.exe mock_gateway.py
```

Keep this terminal open. The mock gateway listens at `http://127.0.0.1:8099`.

### 6. Start the API

Open a second PowerShell terminal at the repository root. If using SQLite, set the same database URL in this terminal:

```powershell
$env:DATABASE_URL = "sqlite:///./local-etaxfiler.sqlite"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

If using Supabase, leave `DATABASE_URL` set in `.env` instead. Keep the API terminal open. The API listens at `http://127.0.0.1:8000`.

### 7. Check the app

Open <http://127.0.0.1:8000/> for the dashboard or <http://127.0.0.1:8000/docs> for interactive Swagger API documentation. The manual endpoint walkthrough below can be run from a third PowerShell terminal.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/runs` | Upload a CSV and run ingestion/submission |
| `GET` | `/runs?limit=20&offset=0` | Return a page of recent run summaries |
| `GET` | `/runs/{run_id}` | Read run counts and batch receipts |
| `GET` | `/runs/{run_id}/exceptions` | Read row-level exceptions; use `include_duplicates=false` to omit duplicate rows |
| `POST` | `/runs/{run_id}/retry-submission` | Retry pending/failed batches with stored payloads and idempotency keys |
| `GET` | `/runs/{run_id}/report?format=markdown` | Return a Markdown report (`html` is also supported) |
| `GET` | `/employees/{pin}/summary` | Return monthly deductions and totals for a valid KRA PIN |
| `GET` | `/` | Render the recent-run dashboard |

The run-history endpoint defaults to 20 items per page, accepts a maximum `limit` of 100, and returns `items`, `total`, `limit`, and `offset`. Runs are ordered newest first. For example:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/runs?limit=20&offset=0" | ConvertTo-Json -Depth 5
```

## Manually test the endpoints

The following examples use the sample CSV and Windows PowerShell. Run them from the repository root in a third terminal while the mock gateway and API are running. The upload returns a generated run ID; save it in `$runId` for later requests.

### 1. Upload a payroll CSV (`POST /runs`)

```powershell
$baseUrl = "http://127.0.0.1:8000"
$run = curl.exe -sS -F "file=@payroll_sample.csv" "$baseUrl/runs" | ConvertFrom-Json
$run | Format-List id, filename, status, rows_read, rows_loaded, rows_rejected, duplicates_dropped, conflicts
$runId = $run.id
```

Expected sample counts are `64` read, `47` loaded, `11` rejected, `2` duplicates, and `4` conflicts. On successful gateway submission, status is `completed` and `gateway_batches` contains five batches. Keep the value of `$runId` for the following commands.

The mock gateway intentionally returns a transient `503` for every third new idempotency key and a `429` with `Retry-After` for every fifth new key. The client retries these responses with the same key.

### 2. Read run details and gateway receipts (`GET /runs/{run_id}`)

```powershell
Invoke-RestMethod -Method Get -Uri "$baseUrl/runs/$runId" | ConvertTo-Json -Depth 8
```

Review each batch's `status`, `attempts`, `receipt`, `accepted_count`, and `rejected_count`.

### 3. Read row exceptions (`GET /runs/{run_id}/exceptions`)

By default, the endpoint includes rejected rows, duplicate rows, and conflicts:

```powershell
Invoke-RestMethod -Method Get -Uri "$baseUrl/runs/$runId/exceptions" | ConvertTo-Json -Depth 8
```

To omit duplicate entries and return only rejected rows and conflicts:

```powershell
Invoke-RestMethod -Method Get -Uri "$baseUrl/runs/$runId/exceptions?include_duplicates=false" | ConvertTo-Json -Depth 8
```

### 4. Read an employee summary (`GET /employees/{pin}/summary`)

This valid PIN appears in the sample CSV. The endpoint accepts lowercase PINs and normalizes them:

```powershell
Invoke-RestMethod -Method Get -Uri "$baseUrl/employees/a347712782a/summary" | ConvertTo-Json -Depth 8
```

The response contains the employee's monthly payroll records and totals for gross pay and statutory deductions. An invalid PIN returns `422`; a syntactically valid PIN with no stored records returns `404`.

### 5. Download reports (`GET /runs/{run_id}/report`)

Save and inspect a Markdown report:

```powershell
Invoke-WebRequest -Uri "$baseUrl/runs/$runId/report?format=markdown" -OutFile ".\outputs\manual-run-report.md"
Get-Content .\outputs\manual-run-report.md
```

Save and open the HTML version:

```powershell
Invoke-WebRequest -Uri "$baseUrl/runs/$runId/report?format=html" -OutFile ".\outputs\manual-run-report.html"
Start-Process .\outputs\manual-run-report.html
```

### 6. Retry outstanding submissions (`POST /runs/{run_id}/retry-submission`)

For a completed run, this endpoint is a safe no-op because it has no outstanding batches:

```powershell
Invoke-RestMethod -Method Post -Uri "$baseUrl/runs/$runId/retry-submission" | ConvertTo-Json -Depth 8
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

$retryRun = curl.exe -sS -F "file=@manual-retry.csv" "$baseUrl/runs" | ConvertFrom-Json
$retryRun.status
$retryRunId = $retryRun.id

# Restart mock_gateway.py before retrying:
Invoke-RestMethod -Method Post -Uri "$baseUrl/runs/$retryRunId/retry-submission" | ConvertTo-Json -Depth 8
Remove-Item .\manual-retry.csv
```

The retry should complete the run using the batch's persisted payload and idempotency key.

### 7. Check error responses and interactive docs

```powershell
# Unknown run returns 404:
Invoke-WebRequest -Uri "$baseUrl/runs/no-such-run"

# Unsupported report format returns 422:
Invoke-WebRequest -Uri "$baseUrl/runs/$runId/report?format=pdf"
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
