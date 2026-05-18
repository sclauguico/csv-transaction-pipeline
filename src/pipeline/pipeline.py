import csv
from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigError, DuplicateKeyError, PipelineError
from .loader import read_transactions
from .models import Transaction

CLEAN_HEADER = [
    "transaction_id", "occurred_on", "account_id", "amount",
    "currency", "category", "merchant_id",
]
QUARANTINE_HEADER = ["source_line", "reason"]


@dataclass
class RunReport:
    rows_read: int
    rows_written: int
    rows_rejected: int

    @property
    def reject_ratio(self) -> float:
        return self.rows_rejected / self.rows_read if self.rows_read else 0.0


class PipelineQualityError(PipelineError):
    def __init__(self, report: RunReport, threshold: float):
        self.report = report
        self.threshold = threshold
        super().__init__(
            f"rejected {report.rows_rejected}/{report.rows_read} rows "
            f"({report.reject_ratio:.1%}) exceeds threshold {threshold:.1%}"
        )


def run(
    source: Path,
    clean_out: Path,
    quarantine_out: Path,
    max_reject_ratio: float = 0.1,
) -> RunReport:
    if not 0.0 <= max_reject_ratio <= 1.0:
        raise ConfigError(f"max_reject_ratio must be between 0 and 1, got {max_reject_ratio}")

    clean_out.parent.mkdir(parents=True, exist_ok=True)
    quarantine_out.parent.mkdir(parents=True, exist_ok=True)

    seen: dict[str, int] = {}
    rows_read = rows_written = rows_rejected = 0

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
                    raise DuplicateKeyError(item.transaction_id, prior, line)
                seen[item.transaction_id] = line
                clean_writer.writerow([
                    item.transaction_id,
                    item.occurred_on.isoformat(),
                    item.account_id,
                    format(item.amount, "f"),
                    item.currency,
                    item.category,
                    item.merchant_id,
                ])
                rows_written += 1
            else:
                q_writer.writerow([line, str(item)])
                rows_rejected += 1

    report = RunReport(rows_read, rows_written, rows_rejected)
    if rows_read and report.reject_ratio > max_reject_ratio:
        raise PipelineQualityError(report, max_reject_ratio)
    return report
