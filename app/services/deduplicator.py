"""In-file and cross-run duplicate and salary-conflict detection functions."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.services.csv_cleaner import CleanedPayrollRow


@dataclass(frozen=True)
class DuplicateRecord:
    """Valid row skipped because an identical (kra_pin, period, gross_salary) exists."""

    row: CleanedPayrollRow
    reason: str


@dataclass(frozen=True)
class ConflictRecord:
    """Valid row withheld because (kra_pin, period) has conflicting gross salaries."""

    row: CleanedPayrollRow
    reason: str


@dataclass(frozen=True)
class DeduplicationResult:
    """Partitioned valid rows ready to load alongside duplicates and conflicts."""

    records_to_load: list[CleanedPayrollRow]
    duplicates: list[DuplicateRecord]
    conflicts: list[ConflictRecord]


def group_rows_by_key(
    rows: Sequence[CleanedPayrollRow],
) -> dict[tuple[str, str], list[CleanedPayrollRow]]:
    """Group cleaned payroll rows by (kra_pin, period) preserving file order."""
    grouped: dict[tuple[str, str], list[CleanedPayrollRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.kra_pin, row.period)].append(row)
    return dict(grouped)


def classify_key_group(
    rows: Sequence[CleanedPayrollRow],
) -> tuple[CleanedPayrollRow | None, list[DuplicateRecord], list[ConflictRecord]]:
    """Classify a single (kra_pin, period) group into unique/duplicate/conflict rows."""
    distinct_salaries = sorted({row.gross_salary for row in rows})
    first = rows[0]

    if len(distinct_salaries) == 1:
        duplicates = [
            DuplicateRecord(
                row=row,
                reason=(
                    f"Duplicate of line {first.line_number} for "
                    f"{row.kra_pin} in {row.period}"
                ),
            )
            for row in rows[1:]
        ]
        return first, duplicates, []

    salaries_text = ", ".join(str(amount) for amount in distinct_salaries)
    lines_text = ", ".join(str(row.line_number) for row in rows)
    conflicts = [
        ConflictRecord(
            row=row,
            reason=(
                f"Conflicting gross salaries ({salaries_text}) for "
                f"{row.kra_pin} in {row.period} across lines {lines_text}"
            ),
        )
        for row in rows
    ]
    return None, [], conflicts


def partition_in_file_rows(rows: Sequence[CleanedPayrollRow]) -> DeduplicationResult:
    """Detect in-file duplicates and salary conflicts across cleaned rows."""
    records_to_load: list[CleanedPayrollRow] = []
    duplicates: list[DuplicateRecord] = []
    conflicts: list[ConflictRecord] = []

    for group in group_rows_by_key(rows).values():
        kept, group_dups, group_conflicts = classify_key_group(group)
        if kept is not None:
            records_to_load.append(kept)
        duplicates.extend(group_dups)
        conflicts.extend(group_conflicts)

    return DeduplicationResult(
        records_to_load=records_to_load,
        duplicates=duplicates,
        conflicts=conflicts,
    )


def partition_against_existing(
    candidates: Sequence[CleanedPayrollRow],
    existing_salaries: Mapping[tuple[str, str], Decimal],
) -> DeduplicationResult:
    """Compare in-file unique candidates against previously stored (pin, period) salaries."""
    records_to_load: list[CleanedPayrollRow] = []
    duplicates: list[DuplicateRecord] = []
    conflicts: list[ConflictRecord] = []

    for row in candidates:
        key = (row.kra_pin, row.period)
        if key not in existing_salaries:
            records_to_load.append(row)
            continue

        stored_salary = existing_salaries[key]
        if stored_salary == row.gross_salary:
            duplicates.append(
                DuplicateRecord(
                    row=row,
                    reason=(
                        f"Already loaded in an earlier run for "
                        f"{row.kra_pin} in {row.period}"
                    ),
                )
            )
        else:
            conflicts.append(
                ConflictRecord(
                    row=row,
                    reason=(
                        f"Conflicts with existing stored salary {stored_salary} "
                        f"(incoming {row.gross_salary}) for {row.kra_pin} in {row.period}"
                    ),
                )
            )

    return DeduplicationResult(
        records_to_load=records_to_load,
        duplicates=duplicates,
        conflicts=conflicts,
    )


def deduplicate_rows(
    valid_rows: Sequence[CleanedPayrollRow],
    existing_salaries: Mapping[tuple[str, str], Decimal] | None = None,
) -> DeduplicationResult:
    """Run in-file deduplication followed by cross-run DB conflict detection."""
    in_file = partition_in_file_rows(valid_rows)
    if not existing_salaries:
        return in_file

    cross_run = partition_against_existing(in_file.records_to_load, existing_salaries)
    return DeduplicationResult(
        records_to_load=cross_run.records_to_load,
        duplicates=[*in_file.duplicates, *cross_run.duplicates],
        conflicts=[*in_file.conflicts, *cross_run.conflicts],
    )
