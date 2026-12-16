# Payroll data-quality report

- **File:** payroll_sample.csv
- **Run ID:** `f63143b9-d5b2-462f-a7f9-e1bd418c645a`
- **Status:** completed
- **Created:** 2026-12-16T21:32:54.623984

## Audit summary

| Metric | Count / amount |
| --- | ---: |
| Rows read | 64 |
| Rows loaded | 47 |
| Rows rejected | 11 |
| Duplicates dropped | 2 |
| Conflicts | 4 |
| Gross salary total | 4211000.00 |
| PAYE total | 813089.06 |

## Row exceptions (17)

| Line | Type | KRA PIN | Period | Reason |
| ---: | --- | --- | --- | --- |
| 4 | rejected | A12345678 | 2026-10 | Invalid KRA PIN 'A12345678' (expected A or P, 9 digits, capital letter) |
| 7 | rejected | P698935572H | 2026-10 | Gross salary must be greater than 0 (got -45000) |
| 10 | rejected | A881836553Q | 2026-13 | Invalid month in period '2026-13' |
| 24 | rejected | B1234567890C | 2026-09 | Invalid KRA PIN 'B1234567890C' (expected A or P, 9 digits, capital letter) |
| 27 | rejected | A132931336J | 2026-09 | Missing gross salary |
| 32 | rejected | A237384804Y | 2027-01 | Period '2027-01' is not in valid year 2026 |
| 37 | rejected | 12345678901 | 2026-10 | Invalid KRA PIN '12345678901' (expected A or P, 9 digits, capital letter) |
| 40 | rejected | A450047120N | 2026-10 | Non-numeric gross salary 'abc' |
| 42 | conflict | P126478448V | 2026-09 | Conflicting gross salaries (85000, 93500) for P126478448V in 2026-09 across lines 42, 64 |
| 46 | rejected |  | 2026-10 | Missing KRA PIN |
| 49 | rejected | P624488420K |  | Missing period |
| 52 | conflict | A104615284S | 2026-10 | Conflicting gross salaries (35000, 38500) for A104615284S in 2026-10 across lines 52, 65 |
| 54 | rejected | P063996269Z | 2026-09 | Gross salary must be greater than 0 (got 0) |
| 62 | duplicate | A258409929U | 2026-10 | Duplicate of line 22 for A258409929U in 2026-10 |
| 63 | duplicate | P921773490F | 2026-08 | Duplicate of line 35 for P921773490F in 2026-08 |
| 64 | conflict | P126478448V | 2026-09 | Conflicting gross salaries (85000, 93500) for P126478448V in 2026-09 across lines 42, 64 |
| 65 | conflict | A104615284S | 2026-10 | Conflicting gross salaries (35000, 38500) for A104615284S in 2026-10 across lines 52, 65 |


## Gateway batches (5)

| Batch | Status | Attempts | Accepted | Rejected | Receipt |
| ---: | --- | ---: | ---: | ---: | --- |
| 0 | submitted | 1 | 10 | 0 | RCPT-00001 |
| 1 | submitted | 1 | 10 | 0 | RCPT-00002 |
| 2 | submitted | 2 | 10 | 0 | RCPT-00003 |
| 3 | submitted | 1 | 10 | 0 | RCPT-00004 |
| 4 | submitted | 2 | 7 | 0 | RCPT-00005 |


## Gateway record rejections (0)

| Batch ID | Record index | KRA PIN | Period | Reason |
| ---: | ---: | --- | --- | --- |
| - | - | - | - | No gateway record rejections. |
