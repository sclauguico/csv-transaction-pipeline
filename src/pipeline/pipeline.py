"""Pipeline orchestration: read → validate → write clean + quarantine.

Decisions made deliberately here:

- Duplicate transaction_ids across the file are fatal. Picking a
  winner silently would corrupt aggregates downstream.

- A row that fails per-field validation is written to the quarantine
  file with its line number and reason. The clean output continues.

- An I/O failure on the output files aborts the run; we do not try to
  keep going with partial state.

- The reject ratio is checked at the end. If too many rows failed the
  source is probably wrong (bad export, schema drift) and continuing
  would be worse than failing.
"""

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .errors import ConfigError, DuplicateKeyError
from .loader import read_transactions
from .models import Transaction


CLEAN_HEADER = [
    "transaction_id",
    "occurred_on",
    "account_id",
    "amount",
    "currency",
    "category",
    "merchant_id",
]

QUARANTINE_HEADER = ["source_line", "reason"]


@dataclass
class RunReport:
    rows_read: int
    rows_written: int
    rows_rejected: int

    @property
    def reject_ratio(self) -> float:
        if self.rows_read == 0:
            return 0.0
        return self.rows_rejected / self.rows_read


def run(
    source: Path,
    clean_out: Path,
    quarantine_out: Path,
    max_reject_ratio: float = 0.1,
) -> RunReport:
    if not 0.0 <= max_reject_ratio <= 1.0:
        raise ConfigError(
            f"max_reject_ratio must be between 0 and 1, got {max_reject_ratio}"
        )

    seen: dict[str, int] = {}
    rows_read = 0
    rows_written = 0
    rows_rejected = 0

    clean_out.parent.mkdir(parents=True, exist_ok=True)
    quarantine_out.parent.mkdir(parents=True, exist_ok=True)

    # Open both output files up front. If either one cannot be created
    # we want to know now, not after processing 200k rows.
    with clean_out.open("w", newline="", encoding="utf-8") as clean_fh, \
            quarantine_out.open("w", newline="", encoding="utf-8") as q_fh:
        clean_writer = csv.writer(clean_fh)
        q_writer = csv.writer(q_fh)
        clean_writer.writerow(CLEAN_HEADER)
        q_writer.writerow(QUARANTINE_HEADER)

        for line, item in read_transactions(source):
            rows_read += 1
            if isinstance(item, Transaction):
                prior = seen.get(item.transaction_id)
                if prior is not None:
                    # Fatal: caller needs to know which two lines
                    # collided so they can fix the source.
                    raise DuplicateKeyError(
                        item.transaction_id, prior, line
                    )
                seen[item.transaction_id] = line
                clean_writer.writerow(_to_row(item))
                rows_written += 1
            else:
                q_writer.writerow([line, str(item)])
                rows_rejected += 1

    report = RunReport(rows_read, rows_written, rows_rejected)

    if report.rows_read > 0 and report.reject_ratio > max_reject_ratio:
        # We've already written the partial outputs. Raise so the
        # caller exits non-zero and an operator looks at it; the
        # quarantine file is on disk for inspection.
        raise PipelineQualityError(report, max_reject_ratio)

    return report


def _to_row(t: Transaction) -> list:
    return [
        t.transaction_id,
        t.occurred_on.isoformat(),
        t.account_id,
        format(t.amount, "f"),
        t.currency,
        t.category,
        t.merchant_id,
    ]


class PipelineQualityError(Exception):
    """Raised when the share of rejected rows crosses the configured
    threshold. The report is attached so the CLI can print useful
    numbers before exiting."""

    def __init__(self, report: RunReport, threshold: float):
        self.report = report
        self.threshold = threshold
        super().__init__(
            f"rejected {report.rows_rejected}/{report.rows_read} rows "
            f"({report.reject_ratio:.1%}) exceeds threshold "
            f"{threshold:.1%}"
        )


def _entry(argv: Optional[list] = None) -> int:  # pragma: no cover
    # Kept as a thin shim so pipeline.py is importable without
    # pulling argparse into library callers.
    from .cli import main

    return main(argv)
