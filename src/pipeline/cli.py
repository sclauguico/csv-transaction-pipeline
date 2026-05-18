import argparse
import sys
from pathlib import Path
from typing import Optional

from .errors import ConfigError, DuplicateKeyError, PipelineError, SchemaError
from .pipeline import PipelineQualityError, run


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="txn-pipeline",
        description="Validate a CSV of transactions; emit clean rows and a quarantine file.",
    )
    p.add_argument("source", type=Path, help="input CSV path")
    p.add_argument("--clean-out", type=Path, default=Path("out/clean.csv"))
    p.add_argument("--quarantine-out", type=Path, default=Path("out/quarantine.csv"))
    p.add_argument("--max-reject-ratio", type=float, default=0.1)
    return p


# Distinct exit codes so schedulers can route alerts by failure mode.
_EXIT_CODES = {
    FileNotFoundError: 2,
    SchemaError: 3,
    DuplicateKeyError: 4,
    ConfigError: 5,
    PipelineQualityError: 6,
}


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        report = run(
            source=args.source,
            clean_out=args.clean_out,
            quarantine_out=args.quarantine_out,
            max_reject_ratio=args.max_reject_ratio,
        )
    except tuple(_EXIT_CODES) as exc:
        print(f"error: {exc}", file=sys.stderr)
        if isinstance(exc, PipelineQualityError):
            r = exc.report
            print(f"  read={r.rows_read} written={r.rows_written} rejected={r.rows_rejected}",
                  file=sys.stderr)
        return _EXIT_CODES[type(exc)]
    except PipelineError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(
        f"read={report.rows_read} written={report.rows_written} "
        f"rejected={report.rows_rejected} reject_ratio={report.reject_ratio:.2%}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
