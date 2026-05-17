import argparse
import sys
from pathlib import Path
from typing import Optional

from .errors import ConfigError, DuplicateKeyError, PipelineError, SchemaError
from .pipeline import PipelineQualityError, run


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="txn-pipeline",
        description=(
            "Validate a CSV of transactions, write clean rows and a "
            "quarantine file of rejects."
        ),
    )
    p.add_argument("source", type=Path, help="input CSV path")
    p.add_argument(
        "--clean-out",
        type=Path,
        default=Path("out/clean.csv"),
        help="path for validated rows (default: out/clean.csv)",
    )
    p.add_argument(
        "--quarantine-out",
        type=Path,
        default=Path("out/quarantine.csv"),
        help="path for rejected rows (default: out/quarantine.csv)",
    )
    p.add_argument(
        "--max-reject-ratio",
        type=float,
        default=0.1,
        help=(
            "fail if more than this fraction of rows are rejected "
            "(default: 0.1)"
        ),
    )
    return p


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        report = run(
            source=args.source,
            clean_out=args.clean_out,
            quarantine_out=args.quarantine_out,
            max_reject_ratio=args.max_reject_ratio,
        )
    except FileNotFoundError as exc:
        # The source file is missing. This is operator error, not a
        # data quality issue; print and exit with a distinct code so
        # schedulers can alert differently.
        print(f"error: input file not found: {exc}", file=sys.stderr)
        return 2
    except SchemaError as exc:
        print(f"error: schema problem: {exc}", file=sys.stderr)
        return 3
    except DuplicateKeyError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except ConfigError as exc:
        print(f"error: bad configuration: {exc}", file=sys.stderr)
        return 5
    except PipelineQualityError as exc:
        # Partial outputs were written. Print the numbers so the
        # operator does not have to count lines themselves.
        print(f"error: {exc}", file=sys.stderr)
        print(
            f"  read={exc.report.rows_read} "
            f"written={exc.report.rows_written} "
            f"rejected={exc.report.rows_rejected}",
            file=sys.stderr,
        )
        return 6
    except PipelineError as exc:
        # Catch-all for our own exception base, so a new subclass
        # added later still gets a clean message. We do not catch
        # bare Exception — letting unexpected errors crash with a
        # traceback is the right behaviour for a batch job.
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(
        f"read={report.rows_read} "
        f"written={report.rows_written} "
        f"rejected={report.rows_rejected} "
        f"reject_ratio={report.reject_ratio:.2%}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
